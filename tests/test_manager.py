"""Offline checks. No cloud account, service connection or device needed."""

import asyncio
import importlib
import json
import tempfile
import time
import unittest
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock, patch

from homeassistant.exceptions import HomeAssistantError

from custom_components.anycubic_print_manager import SCHEMAS, async_setup, config_flow, sensor
from custom_components.anycubic_print_manager.adapter import prepare_upload, submit_once
from custom_components.anycubic_print_manager.const import ACTIVE, DOMAIN, FLAGS
from custom_components.anycubic_print_manager.gcode import metadata, parse_time
from custom_components.anycubic_print_manager.manager import Manager, admin
from custom_components.anycubic_print_manager.planner import plan, recovery, wall_time
from custom_components.anycubic_print_manager.runner import Runner
from custom_components.anycubic_print_manager.storage import Archive

SAMPLE = b"""; printer_model = Anycubic Kobra S1
; nozzle_diameter = 0.4
; total estimated time: 1h 5m 10s
; paint_info = [{"material_type":"PLA","paint_index":0}]
; filament_type = PLA
; total filament used [g] = 45.6
EXCLUDE_OBJECT_DEFINE NAME=demo POLYGON=[[0,0],[0,20],[20,20]]
G1 X1 Y2 E1
"""
ITEM = {**metadata(SAMPLE, b""), "id": "f" * 64, "name": "part.gcode"}
CAPS = {
    "compatible": True,
    "plug": True,
    "ace": True,
    "model": "kobra_s1",
    "nozzle": 0.4,
    "profiles": {"PLA": 45},
    "presets": [{"key": "dry", "temperature": 45, "minutes": 240}],
}
PARAMS = {"confirmed": True, "slot": 2, "heat_seconds": 3600}
PKG = "custom_components.anycubic_print_manager."


def book(caps=CAPS, **extra):
    return plan(ITEM, {**PARAMS, **extra}, "user", 1000, "Europe/Rome", caps)


class Plans(unittest.TestCase):
    def test_metadata(self):
        self.assertEqual((ITEM["seconds"], ITEM["minutes"], ITEM["grams"]), (3910, 66, 45.6))
        self.assertEqual(len(ITEM["footprints"]), 1)
        self.assertEqual(parse_time("1d 4h 1s"), 100801)
        self.assertEqual(parse_time("02:00:02"), 7202)
        self.assertEqual(parse_time("2:72:00"), 0)

    def test_invalid_profiles(self):
        for bad in (
            SAMPLE.replace(b"S1", b"3"),
            SAMPLE.replace(b"PLA", b"UNKNOWN"),
            SAMPLE + b"\x00",
            SAMPLE.replace(b"G1", b"M1"),
            SAMPLE.replace(b"0.4", b"nan"),
        ):
            with self.assertRaises(ValueError):
                metadata(bad, b"")

    def test_times(self):
        at = "2032-01-02T08:00"
        target = wall_time(at, "Europe/Rome")
        self.assertEqual(book(mode="print", at=at)["start"], target - 3900)
        self.assertEqual(book(mode="power", at=at)["start"], target)
        self.assertEqual(datetime.fromtimestamp(target, UTC).hour, 7)
        for t in ("2026-03-29T02:25", "2026-10-25T02:25"):
            with self.assertRaises(ValueError):
                wall_time(t, "Europe/Rome")

    def test_default_flags(self):
        self.assertEqual(book()["options"], dict.fromkeys(FLAGS, True))
        self.assertFalse(book(ai_detect=False)["options"]["ai_detect"])
        self.assertFalse(book()["power_off"])

    def test_external(self):
        caps = {**CAPS, "plug": False, "ace": False}
        self.assertIsNone(book(caps, slot=None, heat_seconds=0)["preset"])
        with self.assertRaises(ValueError):
            book(caps)

    def test_reject(self):
        for args in (
            {"slot": 0},
            {"slot": 5},
            {"confirmed": False},
            {"minutes": 300},
            {"heat_seconds": 10},
            {"mode": "power"},
            {"ai_detect": 1},
        ):
            with self.assertRaises(ValueError):
                book(**args)
        for change in ({"nozzle": 0.6}, {"presets": []}, {"compatible": False}):
            with self.assertRaises(ValueError):
                book({**CAPS, **change})

    def test_recovery(self):
        self.assertEqual(recovery(book(), 995), "wait")
        self.assertEqual(recovery(book(), 1030), "prepare")
        self.assertEqual(recovery(book(), 1060), "expired")
        for stage in ACTIVE - {"scheduled"}:
            self.assertEqual(recovery({**book(), "phase": stage}, 1030), "interrupted")

    def test_archive(self):
        with tempfile.TemporaryDirectory() as name:
            path = Path(name) / "part.gcode"
            path.write_bytes(SAMPLE)
            a = Archive(Path(name) / "a")
            b = Archive(Path(name) / "b")
            a.initialize()
            b.initialize()
            item = a.import_file(path)
            a.import_file(path)
            self.assertEqual(a.list(), [item])
            self.assertFalse(b.list())
            a.save(book())
            self.assertEqual(Archive(a.root).initialize()["slot"], 2)
            with self.assertRaises(ValueError):
                a.get("../other")
            a.path(item["id"]).write_bytes(SAMPLE.replace(b"X1", b"X9"))
            with self.assertRaises(ValueError):
                a.check(item["id"])
            a.remove(item["id"])
            self.assertFalse(a.list())

    def test_real_ha_forms(self):
        data = config_flow.form(None, {}, True)({"printer": "a" * 32})
        self.assertEqual(data["feed"], "auto")
        self.assertEqual(data["pla_temp"], 45)
        self.assertTrue(sensor.Status)
        self.assertEqual(
            set(SCHEMAS),
            set(
                json.loads(
                    (
                        Path(importlib.import_module(PKG + "sensor").__file__).parent
                        / "strings.json"
                    ).read_text(encoding="utf-8")
                )["services"]
            ),
        )

    def test_dedicated_switch(self):
        hass = Mock()
        hass.config_entries.async_entries.return_value = [
            NS(entry_id="old", options={"power": "registry"})
        ]
        with patch.object(config_flow.er, "async_get") as reg:
            reg.return_value.async_get.return_value = NS(
                id="registry", domain="switch", disabled_by=None
            )
            with self.assertRaisesRegex(ValueError, "shared_power"):
                config_flow.selections(hass, {"power": "switch.test"})


class AsyncChecks(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.api = NS(
            read_gcode_file=AsyncMock(return_value=NS(material_list=[{}])),
            upload_file_to_cloud=AsyncMock(return_value=12),
            _send_order_start_print=AsyncMock(return_value=None),
        )
        self.printer = NS(
            is_available=True,
            is_busy=False,
            has_print_material_sources=True,
            print_slot_numbers_to_indices=Mock(return_value=[1]),
            build_mapping_for_material_list=Mock(return_value=["mapped"]),
        )

    async def test_order(self):
        order = await prepare_upload(self.api, self.printer, book(), "part.gcode", SAMPLE, NS)
        self.assertEqual(order[0].task_options, dict.fromkeys(FLAGS, True))
        self.api._send_order_start_print.assert_not_called()
        self.api.upload_file_to_cloud.assert_awaited_once()
        self.assertIsNone(await submit_once(self.api, self.printer, order))
        self.api._send_order_start_print.assert_awaited_once()

    async def test_no_upload_without_material(self):
        self.api.read_gcode_file.return_value = NS(material_list=[])
        with self.assertRaises(ValueError):
            await prepare_upload(self.api, self.printer, book(), "part.gcode", SAMPLE, NS)
        self.api.upload_file_to_cloud.assert_not_called()

    async def test_no_send_after_bad_upload(self):
        self.api.upload_file_to_cloud.return_value = None
        with self.assertRaises(ValueError):
            await prepare_upload(self.api, self.printer, book(), "part.gcode", SAMPLE, NS)
        self.api._send_order_start_print.assert_not_called()

    async def test_busy_before_send(self):
        self.printer.is_busy = True
        with self.assertRaises(ValueError):
            await submit_once(self.api, self.printer, (None, None))
        self.api._send_order_start_print.assert_not_called()

    async def test_link_order(self):
        c = Mock()
        c.settings = {}
        c.press = AsyncMock()
        c.status = lambda key: "off" if key == "mqtt_connection_active" else "on"
        r = Runner(NS(job=book(), cloud=c, hass=Mock()))
        r.until = AsyncMock()
        with patch("asyncio.sleep", new=AsyncMock()):
            await r.link()
        self.assertEqual(
            [x.args[0] for x in c.press.await_args_list],
            ["request_ace_info", "refresh_mqtt_connection", "request_ace_info"],
        )
        self.assertEqual(r.until.await_args_list[0].args[1], 300)

    async def test_auth_and_services(self):
        hass = Mock()
        hass.auth.async_get_user = AsyncMock(return_value=NS(is_active=True, is_admin=False))
        for uid in (None, "guest"):
            with self.assertRaises(HomeAssistantError):
                await admin(hass, uid)
        await async_setup(hass, {})
        self.assertEqual(hass.services.async_register.call_count, len(SCHEMAS))
        for call in hass.services.async_register.call_args_list:
            self.assertEqual(call.args[0], DOMAIN)
            if call.args[1] == "schedule":
                call.kwargs["schema"](
                    {"printer": "sensor.example", "file_id": "1" * 64, **PARAMS}
                )

    async def test_scheduler(self):
        with (
            tempfile.TemporaryDirectory() as name,
            patch(PKG + "manager.Cloud") as cloud,
            patch(PKG + "manager.async_dispatcher_send"),
            patch(PKG + "manager.async_track_point_in_utc_time") as timer,
        ):
            hass = Mock()
            hass.config.path = lambda *args: Path(name).joinpath(*args)
            hass.config.time_zone = "UTC"
            hass.async_add_executor_job = asyncio.to_thread
            m = Manager(hass, NS(entry_id="test"))
            cloud.return_value.settings = {}
            cloud.return_value.capabilities.return_value = CAPS
            await m.restore()
            path = Path(name) / "model.gcode"
            path.write_bytes(SAMPLE)
            file_id = m.archive.import_file(path)["id"]
            args = {
                **PARAMS,
                "file_id": file_id,
                "mode": "power",
                "at": datetime.fromtimestamp(time.time() + 600, UTC).isoformat(),
            }
            result = await m.dispatch("schedule", args, "user")
            self.assertNotIn("user", result["job"])
            self.assertNotIn("configuration", result["job"])
            with self.assertRaises(ValueError):
                await m.dispatch("schedule", args, "user")
            with self.assertRaises(ValueError):
                await m.dispatch("remove", args, "user")
            await m.close()
            restored = Manager(hass, NS(entry_id="test"))
            await restored.restore()
            self.assertEqual(timer.call_count, 2)
            with self.assertRaises(ValueError):
                await restored.dispatch("cancel", {"job_id": "wrong"}, "user")
            await restored.dispatch("cancel", {"job_id": result["job"]["id"]}, "user")
            self.assertEqual(restored.archive.initialize()["phase"], "cancelled")
            cloud.return_value.send.assert_not_called()
