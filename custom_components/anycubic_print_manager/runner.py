"""Physical checks. Keep print submission separate from upload and monitoring."""

from __future__ import annotations

import asyncio
import hashlib
import time

from .adapter import value
from .gcode import profile


def checked_bytes(archive, ident):
    item = archive.get(ident)
    data = archive.path(ident).read_bytes()
    if hashlib.sha256(data).hexdigest() != ident:
        raise ValueError("File changed since booking.")
    return item["name"], data


class Energy:
    """Integrate power samples only if coverage is continuous and in watts."""

    def __init__(self):
        self.previous = None
        self.kwh = 0.0
        self.valid = True

    def add(self, seconds, watts):
        if watts is None or not 0 <= watts <= 10000:
            self.valid = False
            return
        if self.previous:
            stamp, last = self.previous
            elapsed = seconds - stamp
            if not 0 <= elapsed <= 60:
                self.valid = False
            self.kwh += (watts + last) * elapsed / 7200000
        self.previous = (seconds, watts)


class Runner:
    def __init__(self, manager):
        self.m = manager
        self.c = manager.cloud
        self.hass = manager.hass
        self.job = dict(manager.job)
        self.heat_started = 0
        self.power_stamp = None
        self.count = None
        self.job_stamp = None
        self.submitted = False
        self.energy = Energy()

    def sample(self):
        try:
            target = self.c.control("meter")
            state = self.hass.states.get(target) if target else None
            if (
                not state
                or state.attributes.get("unit_of_measurement") != "W"
                or not -2 <= time.time() - state.last_reported.timestamp() <= 300
            ):
                self.energy.valid = False
                return
            self.energy.add(time.monotonic(), value(state))
        except Exception:
            # A meter fault must not interrupt a print.
            self.energy.valid = False

    async def meter(self):
        while self.energy.valid:
            await asyncio.sleep(15)
            self.sample()

    async def until(self, predicate, timeout, interval=3):
        deadline = time.monotonic() + timeout
        while not predicate():
            if self.m.stopping or time.monotonic() >= deadline:
                raise TimeoutError("Timed out waiting for printer telemetry.")
            await asyncio.sleep(min(interval, max(0, deadline - time.monotonic())))

    def fresh(self, key, age=120):
        obj = self.c.state(key)
        return bool(obj and -2 <= time.time() - obj.last_reported.timestamp() <= age)

    def idle(self):
        c = self.c
        return (
            c.status("printer_online") == "on"
            and c.status("is_available") == "on"
            and c.status("is_busy") == "off"
            and c.status("job_in_progress") == "off"
            and c.status("job_is_paused") == "off"
            and c.status("current_status") == "available"
            and value(c.state("target_hotbed_temp")) == 0
            and value(c.state("target_nozzle_temp")) == 0
            and self.fresh("printer_online")
            and self.fresh("is_busy")
        )

    def count_now(self):
        return value(self.c.state("print_count"))

    def job_now(self):
        obj = self.c.state("job_name")
        return obj.attributes.get("created_timestamp") if obj else None

    def protected(self):
        for key in ("overload", "auto_off"):
            if self.c.settings.get(key):
                entity = self.c.control(key)
                if not entity or not self.hass.states.is_state(entity, "off"):
                    raise ValueError("Power protection is active or unavailable.")

    def power_ok(self):
        self.protected()
        if self.c.settings.get("power"):
            target = self.c.control("power")
            if not target or not self.hass.states.is_state(target, "on"):
                raise ValueError("Power switch is off or unavailable.")
            if self.power_stamp and self.hass.states.get(target).last_changed != self.power_stamp:
                raise ValueError("Power was changed outside this job.")

    async def power(self):
        self.protected()
        if not self.c.settings.get("power"):
            return
        target = self.c.control("power")
        if not target or not target.startswith("switch."):
            raise ValueError("Configured power switch is missing.")
        if self.hass.states.is_state(target, "off"):
            await self.hass.services.async_call(
                "switch", "turn_on", {"entity_id": target}, blocking=True
            )
            await self.until(lambda: self.hass.states.is_state(target, "on"), 15)
            self.power_stamp = self.hass.states.get(target).last_changed
            await self.m.phase("powering", owned_power=True)
            await asyncio.sleep(5)
        self.power_ok()

    async def link(self):
        self.c.bind()
        self.power_ok()
        await self.until(
            lambda: self.c.status("printer_online") == "on" and self.fresh("printer_online"), 300
        )
        if self.job["slot"]:
            try:
                await self.c.press("request_ace_info")
            except Exception:
                # The first wake-up can fail while MQTT is still connecting.
                # A second, mandatory request must produce fresh telemetry.
                pass
            await asyncio.sleep(5)
        if self.c.status("mqtt_connection_active") != "on":
            await self.c.press("refresh_mqtt_connection")
            await self.until(lambda: self.c.status("mqtt_connection_active") == "on", 150)
        if self.job["slot"]:
            stamp = time.time()
            await self.c.press("request_ace_info")
            await asyncio.sleep(5)
            await self.until(lambda: self.fresh("ace_spools", time.time() - stamp), 40)

    def free_and_matched(self):
        self.power_ok()
        c = self.c
        if not self.idle() or c.status("mqtt_connection_active") != "on":
            raise ValueError("Printer not idle or MQTT unavailable.")
        if (
            self.count is None
            or self.count_now() != self.count
            or self.job_now() != self.job_stamp
        ):
            raise ValueError("Job history changed or counter unavailable.")
        c.verify_transport(self.job)
        nozzle = value(c.state("nozzle_diameter"))
        if nozzle is not None and abs(nozzle - self.job["nozzle"]) > 0.001:
            raise ValueError("Installed nozzle differs from slicer profile.")
        if not self.job["slot"]:
            return
        rows = [s for s in c.snapshot()["slots"] if s["slot"] == self.job["slot"]]
        if len(rows) != 1 or not rows[0]["spool_loaded"] or not self.fresh("ace_spools"):
            raise ValueError("Check ACE slot and spool telemetry.")
        row = rows[0]
        remaining = row["consumables_percent"]
        if profile(row["material_type"]) != profile(self.job["material"]) or (
            remaining is not None and not 0 < float(remaining) <= 100
        ):
            raise ValueError("Spool is empty or the material does not match.")
        if c.status("multi_color_box_runout_refill") != "off":
            raise ValueError("Disable automatic refill before printing.")
        if not self.heat_started and c.status("dry_status_is_drying") != "off":
            raise ValueError("ACE is already drying or unavailable.")

    def owns_heat(self):
        if not self.heat_started:
            return False
        p = self.job["preset"]
        last = self.c.state(p["key"])
        left = value(self.c.state("dry_status_remaining_time"), -1)
        return (
            last is not None
            and -2 <= last.last_changed.timestamp() - self.heat_started < 90
            and self.c.status("dry_status_is_drying") == "on"
            and value(self.c.state("dry_status_target_temperature")) == p["temperature"]
            and value(self.c.state("dry_status_total_duration")) == p["minutes"]
            and left > 0
            and abs(left + (time.time() - self.heat_started) / 60 - p["minutes"]) < 15
        )

    async def prepare(self):
        await self.power()
        await self.m.phase("preparing")
        await self.link()
        self.count = self.count_now()
        self.job_stamp = self.job_now()
        self.free_and_matched()
        start = time.time()
        if p := self.job["preset"]:
            if p not in self.c.presets(live=True):
                raise ValueError("The chosen ACE preset changed.")
            self.heat_started = time.time()
            await self.c.press(p["key"])
            await self.until(self.owns_heat, 90)
            start = time.time()
        end = max(start + self.job["heat"], self.job.get("not_before") or 0)
        await self.m.phase("preparing", ready_at=end)
        while time.time() < end:
            self.power_ok()
            if self.c.status("is_busy") == "on" or self.c.status("job_in_progress") == "on":
                raise ValueError("Another job started during preparation.")
            if self.heat_started and self.c.status("dry_status_is_drying") == "off":
                raise ValueError("Drying was interrupted.")
            await asyncio.sleep(min(10, max(0, end - time.time())))
        if self.heat_started:
            await self.until(
                lambda: (
                    value(self.c.state("ace_current_temperature"), -100) >= p["temperature"] - 5
                ),
                300,
            )
        await self.link()
        self.ready()

    def ready(self):
        self.free_and_matched()
        deadline = (self.job.get("not_before") or self.job["start"] + self.job["heat"]) + 1200
        if time.time() > deadline:
            raise ValueError("Preparation overran the 20-minute start window.")
        if self.m.stopping:
            raise ValueError("Shutdown in progress.")
        if self.heat_started:
            temp = value(self.c.state("ace_current_temperature"), -100)
            if (
                not self.owns_heat()
                or not self.fresh("ace_current_temperature")
                or not -5 <= temp - self.job["preset"]["temperature"] <= 9
                or value(self.c.state("dry_status_remaining_time"), 0) < self.job["minutes"] + 30
            ):
                raise ValueError("Check ACE temperature or remaining time.")

    async def stop_dryer(self):
        if self.heat_started and self.idle() and self.owns_heat():
            self.power_ok()
            await self.c.press("drying_stop")
            await self.until(lambda: self.c.status("dry_status_is_drying") == "off", 45)

    def active(self):
        return self.c.status("printer_online") == "on" and (
            self.c.status("job_in_progress") == "on"
            or self.c.status("is_busy") == "on"
            and any(
                value(self.c.state(k), 0) > 0
                for k in ("target_nozzle_temp", "target_hotbed_temp")
            )
        )

    def completed(self):
        return (
            self.idle()
            and self.count_now() == self.count + 1
            and self.c.status("job_failed") != "on"
            and self.c.status("job_complete") == "on"
            and self.job_now() != self.job_stamp
            and self.job_now() is not None
        )

    def cold(self):
        return self.completed() and all(
            self.fresh(k, 90) and 0 <= value(self.c.state(k), -1) < limit
            for k, limit in (("curr_hotbed_temp", 40), ("curr_nozzle_temp", 45))
        )

    async def monitor(self):
        await self.until(lambda: self.active() or self.completed(), 1200, 5)
        if self.active():
            await self.m.phase("monitoring", printing_at=time.time())
            await self.m.notify("Printer activity detected after submission.", "started")
        limit = time.monotonic() + self.job["minutes"] * 90 + 7200
        warned = False
        idle_since = None
        while not self.completed():
            self.power_ok()
            if time.monotonic() >= limit:
                raise TimeoutError("Print status uncertain. Check the printer.")
            if (
                self.heat_started
                and not warned
                and (
                    not self.owns_heat()
                    or value(self.c.state("dry_status_remaining_time"), 0) <= 15
                )
            ):
                await self.m.notify("Check the ACE timer. No automatic extension.")
                warned = True
            if self.idle():
                idle_since = idle_since or time.monotonic()
                if time.monotonic() - idle_since > 180:
                    await self.stop_dryer()
                    raise ValueError("Printer returned to idle without a confirmed completion.")
            else:
                idle_since = None
            await asyncio.sleep(10)
        await asyncio.sleep(35)
        if not self.completed():
            raise ValueError("Printer did not remain idle.")
        await self.stop_dryer()
        if self.job["power_off"] and self.power_stamp:
            await self.m.phase("cooling")
            await self.until(self.cold, 3600, 15)
            await asyncio.sleep(60)
            self.c.bind()
            self.c.verify_transport(self.job)
            self.power_ok()
            if (
                not self.cold()
                or self.count_now() != self.count + 1
                or self.c.status("job_name").casefold()
                not in {self.job["name"].casefold(), self.job["name"][:-6].casefold()}
                or self.c.status("secondary_dry_status_is_drying") == "on"
                or (
                    self.job["slot"] is not None
                    and self.c.status("dry_status_is_drying") != "off"
                )
            ):
                raise ValueError("Shutdown checks failed. Leave power on.")
            await self.hass.services.async_call(
                "switch", "turn_off", {"entity_id": self.c.control("power")}, blocking=True
            )
            await self.until(
                lambda: self.hass.states.is_state(self.c.control("power"), "off"), 30
            )

    async def execute(self):
        monitor = None
        try:
            self.c.bind()
            if not self.c.capabilities()["compatible"]:
                raise ValueError("Incompatible Anycubic Cloud version.")
            if self.c.settings.get("meter"):
                self.sample()
                monitor = asyncio.create_task(self.meter())
            await self.prepare()
            await self.m.phase("uploading")
            name, content = await self.m.io(checked_bytes, self.m.archive, self.job["file_id"])
            order = await self.c.upload(self.job, name, content)
            del content
            if self.job["slot"] and not self.fresh("ace_spools", 60):
                await self.link()
            self.ready()
            await self.m.phase("sending")
            self.ready()
            self.submitted = True
            try:
                ack = await self.c.send(order)
            except Exception:
                ack = None
            await self.m.phase("monitoring")
            if not ack:
                await self.m.notify(
                    "Missing acknowledgement. Watching the printer without resending."
                )
            await self.monitor()
            self.sample()
            await self.m.phase(
                "completed",
                meter_kwh=round(self.energy.kwh, 5) if monitor and self.energy.valid else None,
            )
        except Exception:
            if not self.submitted and not self.m.stopping:
                await self.stop_dryer()
            raise
        finally:
            if monitor:
                monitor.cancel()
                await asyncio.gather(monitor, return_exceptions=True)
