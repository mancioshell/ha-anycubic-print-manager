"""Queued plans must never become commands without a fresh, explicit release."""

import asyncio
import json
import tempfile
import time
import unittest
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock, patch

from test_manager import CAPS, PARAMS, PKG, SAMPLE, book

from custom_components.anycubic_print_manager.adapter import Cloud
from custom_components.anycubic_print_manager.manager import Manager
from custom_components.anycubic_print_manager.planner import wall_time
from custom_components.anycubic_print_manager.runner import Energy
from custom_components.anycubic_print_manager.storage import atomic


class Planning(unittest.TestCase):
    def test_finish_and_material(self):
        caps = {**CAPS, "drying_minutes": {"PLA": 30}, "currency": "EUR"}
        p = book(
            caps,
            mode="finish",
            at="2032-01-02T18:00",
            dry_by_material=True,
            price_kg=20,
            price_kwh=0.35,
            average_watts=150,
        )
        target = wall_time("2032-01-02T18:00", "Europe/Rome")
        self.assertEqual(p["estimated_end"], target)
        self.assertEqual(p["not_before"], target - 66 * 60)
        self.assertEqual(p["start"], target - 101 * 60)
        self.assertEqual(p["heat"], 1800)
        self.assertEqual(
            p["cost"], dict(currency="EUR", filament=0.91, energy=0.08, total=0.99, kwh=0.24)
        )
        self.assertIsNone(book()["cost"]["total"])
        for bad in (dict(dry_by_material=True), dict(price_kg=float("nan")), dict(price_kwh=-1)):
            with self.assertRaises(ValueError):
                book(**bad)

    def test_energy(self):
        e = Energy()
        e.add(0, 100)
        e.add(36, 300)
        self.assertAlmostEqual(e.kwh, 0.002)
        self.assertTrue(e.valid)
        e.add(101, 50)
        self.assertFalse(e.valid)

    def test_camera_is_only_a_route(self):
        c = object.__new__(Cloud)
        c.bind = Mock()
        c.printer = NS(id=42, get_camera_session=AsyncMock())
        c.cloud_entry_id = "account"
        c.version = "0.5.7-beta.2"
        self.assertEqual(c.camera_info(), dict(config_entry="account", printer_id=42))
        c.printer.get_camera_session.assert_not_called()
        c.version = "other"
        with self.assertRaises(ValueError):
            c.camera_info()


class Queue(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.hass = Mock()
        self.hass.config.path = lambda *args: Path(folder).joinpath(*args)
        self.hass.config.time_zone = "UTC"
        self.hass.async_add_executor_job = asyncio.to_thread
        self.entry = NS(entry_id="test")
        c = self.enterContext(patch(PKG + "manager.Cloud")).return_value
        c.capabilities.return_value = CAPS
        c.settings = {}
        self.enterContext(patch(PKG + "manager.async_dispatcher_send"))
        self.timer = self.enterContext(patch(PKG + "manager.async_track_point_in_utc_time"))
        self.m = Manager(self.hass, self.entry)
        await self.m.restore()
        src = Path(folder) / "one.gcode"
        src.write_bytes(SAMPLE)
        ident = self.m.archive.import_file(src)["id"]
        self.args = {
            **PARAMS,
            "file_id": ident,
            "mode": "print",
            "at": datetime.fromtimestamp(time.time() + 7200, UTC).isoformat(),
        }

    async def do(self, action, **kw):
        return await self.m.dispatch(action, {**self.args, **kw}, "operator")

    async def test_preview_queue_restore_release(self):
        result = await self.do("preview", confirmed=False)
        self.assertNotIn("user", result["plan"])
        self.assertFalse(self.m.archive.booking.exists())
        q = (await self.do("schedule", enqueue=True))["queued"]
        self.assertNotIn("user", q)
        with self.assertRaises(ValueError):
            await self.do("schedule", enqueue=True)
        with self.assertRaises(ValueError):
            await self.do("remove")
        self.m = Manager(self.hass, self.entry)
        await self.m.restore()
        self.assertEqual((await self.do("status"))["queue"], [q])
        self.timer.assert_not_called()
        self.assertIsNone(self.m.job)
        with self.assertRaises(ValueError):
            await self.do("schedule", queued_id=q["id"], confirmed=False)
        j = (await self.do("schedule", queued_id=q["id"]))["job"]
        self.assertEqual(self.m.queue, [])
        self.timer.assert_called_once()
        with self.assertRaises(ValueError):
            await self.do("schedule", queued_id=q["id"])
        await self.do("cancel", job_id=j["id"])
        self.assertEqual(self.m.history[0]["phase"], "cancelled")
        self.assertNotIn("user", self.m.history[0])
        self.assertNotIn("configuration", self.m.history[0])
        self.m.cloud.send.assert_not_called()

    async def test_no_chaining_or_lost_concurrent_write(self):
        j = await self.do("schedule")
        await asyncio.gather(
            self.m.phase("monitoring"), self.do("schedule", enqueue=True, mode="now", at=None)
        )
        job, queue, history = self.m.archive.read_state()
        self.assertEqual(job["phase"], "monitoring")
        self.assertEqual(job["id"], j["job"]["id"])
        self.assertEqual(len(queue), 1)
        await self.m.phase("completed")
        await self.do("cancel", job_id=queue[0]["id"])
        self.assertEqual([x["phase"] for x in self.m.history], ["cancelled", "completed"])
        self.assertEqual(self.m.job["phase"], "completed")
        self.timer.assert_called_once()
        self.m.cloud.send.assert_not_called()

    async def test_old_journal_and_no_replay(self):
        atomic(self.m.archive.booking, {"schema": 1, "job": {**book(), "phase": "sending"}})
        self.m.notify = AsyncMock()
        await self.m.restore()
        self.assertEqual(self.m.job["phase"], "interrupted")
        self.assertEqual(self.m.history[0]["phase"], "interrupted")
        self.assertFalse(self.m.queue)
        self.assertEqual(json.loads(self.m.archive.booking.read_text())["schema"], 2)
        self.timer.assert_not_called()
        self.m.cloud.send.assert_not_called()
