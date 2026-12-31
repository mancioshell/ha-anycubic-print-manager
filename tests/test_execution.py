"""Exercise the state machine with fake telemetry and zero external I/O."""

import asyncio
import tempfile
import time
import unittest
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock, patch

import yaml
from homeassistant.core import HomeAssistant
from homeassistant.helpers.service import _SERVICES_SCHEMA
from test_manager import CAPS, SAMPLE

from custom_components.anycubic_print_manager import SCHEMAS, async_setup
from custom_components.anycubic_print_manager.adapter import Cloud
from custom_components.anycubic_print_manager.planner import plan
from custom_components.anycubic_print_manager.runner import Runner
from custom_components.anycubic_print_manager.storage import Archive


class Execution(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.hass = Mock()
        self.archive = Archive(root / "archive")
        self.archive.initialize()
        p = root / "sample.gcode"
        p.write_bytes(SAMPLE)
        item = self.archive.import_file(p)
        job = plan(
            item,
            {"confirmed": True},
            "admin",
            time.time(),
            "UTC",
            {**CAPS, "ace": False, "plug": False},
        )
        self.values = {
            "printer_online": "on",
            "is_available": "on",
            "is_busy": "off",
            "job_in_progress": "off",
            "job_is_paused": "off",
            "current_status": "available",
            "target_hotbed_temp": "0",
            "target_nozzle_temp": "0",
            "mqtt_connection_active": "on",
            "print_count": "4",
            "nozzle_diameter": "0.4",
        }
        cloud = Mock(settings={})
        cloud.status = lambda key: self.values.get(key, "unavailable")
        cloud.state = lambda key: NS(
            state=cloud.status(key), attributes={}, last_reported=datetime.now(UTC)
        )
        cloud.capabilities.return_value = CAPS
        cloud.upload = AsyncMock(return_value="ticket")
        cloud.send = AsyncMock(side_effect=TimeoutError())
        self.m = NS(
            hass=self.hass,
            archive=self.archive,
            job=job,
            io=asyncio.to_thread,
            stopping=False,
            cloud=cloud,
            phase=AsyncMock(),
            notify=AsyncMock(),
        )
        self.r = Runner(self.m)

    async def test_real_registration(self):
        schema_path = (
            Path(__file__).parents[1]
            / "custom_components"
            / "anycubic_print_manager"
            / "services.yaml"
        )
        actions = _SERVICES_SCHEMA(yaml.safe_load(schema_path.read_text(encoding="utf-8")))
        self.assertEqual(set(actions), set(SCHEMAS))
        ha = HomeAssistant(str(self.archive.root))
        await async_setup(ha, {})
        for name in actions:
            self.assertTrue(ha.services.has_service("anycubic_print_manager", name))

    async def test_ambiguous_reply_no_resubmit(self):
        self.r.monitor = AsyncMock()
        await self.r.execute()
        self.m.cloud.send.assert_awaited_once_with("ticket")
        self.m.cloud.upload.assert_awaited_once()
        self.m.notify.assert_awaited_once()
        self.r.monitor.assert_awaited_once()
        self.hass.services.async_call.assert_not_called()
        self.assertEqual(
            [x.args[0] for x in self.m.phase.await_args_list],
            ["preparing", "preparing", "uploading", "sending", "monitoring", "completed"],
        )

    async def test_printer_became_busy(self):
        async def change(*_):
            self.values["is_busy"] = "on"

        self.m.cloud.upload.side_effect = change
        with self.assertRaises(ValueError):
            await self.r.execute()
        self.m.cloud.send.assert_not_called()

    async def test_hot_target(self):
        self.values["target_nozzle_temp"] = "215"
        with self.assertRaises(ValueError):
            await self.r.execute()
        self.m.cloud.upload.assert_not_called()

    async def test_dryer_preset_offline(self):
        c = Cloud.__new__(Cloud)
        c.upstream_options = {"drying_preset_temperature_1": 45, "drying_preset_duration_1": 360}
        c.entities = {}
        self.assertEqual(c.presets()[0]["minutes"], 360)
        self.assertEqual(c.presets(live=True), [])

    async def test_no_shutdown_if_power_unowned(self):
        self.r.job["power_off"] = True
        self.r.completed = lambda: True
        with patch("asyncio.sleep", new=AsyncMock()):
            await self.r.monitor()
        self.hass.services.async_call.assert_not_called()

    async def test_stale_start(self):
        self.r.job["start"] -= 2400
        with self.assertRaisesRegex(ValueError, "start window"):
            await self.r.execute()
        self.m.cloud.send.assert_not_called()

    async def test_empty_ace(self):
        self.r.job["slot"] = 1
        self.values.update(
            {"multi_color_box_runout_refill": "off", "dry_status_is_drying": "off"}
        )
        spool = {
            "slot": 1,
            "spool_loaded": True,
            "material_type": "PLA",
            "consumables_percent": 0,
        }
        self.m.cloud.snapshot.return_value = {"slots": [spool]}
        self.r.count = 4
        with self.assertRaisesRegex(ValueError, "empty"):
            self.r.free_and_matched()
        spool["consumables_percent"] = None
        self.r.free_and_matched()
