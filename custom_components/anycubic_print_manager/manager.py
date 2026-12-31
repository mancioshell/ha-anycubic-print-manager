"""One durable journal, one timer and one runner per printer."""

import asyncio
import logging
import time
from datetime import UTC, datetime

from homeassistant.components import persistent_notification
from homeassistant.components.file_upload import process_uploaded_file
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_point_in_utc_time

from .adapter import Cloud
from .const import ACTIVE, API_VERSION, DOMAIN
from .planner import plan, recovery
from .runner import Runner
from .storage import Archive

_LOGGER = logging.getLogger(__name__)


async def admin(hass, uid):
    user = await hass.auth.async_get_user(uid) if uid else None
    if not user or not user.is_active or not user.is_admin:
        raise HomeAssistantError("An active Home Assistant administrator is required.")


class Manager:
    def __init__(self, hass, entry):
        self.hass = hass
        self.entry = entry
        self.archive = Archive(hass.config.path(DOMAIN, entry.entry_id))
        self.cloud = Cloud(hass, entry)
        self.job = None
        self.lock = asyncio.Lock()
        self.io = hass.async_add_executor_job
        self.signal = f"{DOMAIN}_{entry.entry_id}"
        self.stopping = False
        self.timer = self.task = None

    def snapshot(self):
        job = (
            {k: v for k, v in self.job.items() if k not in ("user", "configuration")}
            if self.job
            else None
        )
        return dict(
            apm_api=API_VERSION,
            printer_name=self.cloud.name,
            zone=self.hass.config.time_zone,
            caps=self.cloud.capabilities(),
            live=self.cloud.snapshot(),
            job=job,
        )

    async def notify(self, message):
        try:
            persistent_notification.async_create(
                self.hass,
                message,
                title=f"Anycubic · {self.cloud.name}",
                notification_id=self.signal,
            )
            if target := self.cloud.control("notify"):
                await asyncio.wait_for(
                    self.hass.services.async_call(
                        "notify",
                        "send_message",
                        {"entity_id": target, "message": f"{self.cloud.name} · {message}"},
                        blocking=True,
                    ),
                    15,
                )
        except Exception:
            _LOGGER.warning("Notification unavailable for this printer")

    async def save(self, job):
        await self.io(self.archive.save, job)
        self.job = job
        async_dispatcher_send(self.hass, self.signal)

    async def phase(self, phase, **changes):
        await self.save({**self.job, "phase": phase, "changed": time.time(), **changes})

    def disarm(self):
        if self.timer:
            self.timer()
            self.timer = None

    def arm(self):
        self.disarm()
        when = max(time.time() + 1, self.job["start"])
        self.timer = async_track_point_in_utc_time(
            self.hass, self.fire, datetime.fromtimestamp(when, UTC)
        )

    @callback
    def fire(self, now):
        self.timer = None
        if not self.stopping and not self.task:
            self.task = self.hass.async_create_background_task(self.run(), self.signal)

    async def restore(self):
        self.job = await self.io(self.archive.initialize)
        action = recovery(self.job, time.time())
        if action in ("wait", "prepare"):
            self.arm()
        elif action != "idle":
            await self.phase(
                action,
                reason="Check the printer. No automatic replay after a missed or interrupted start.",
            )
            await self.notify(self.job["reason"])

    async def run(self):
        try:
            async with self.lock:
                action = recovery(self.job, time.time())
                if self.stopping or action == "idle":
                    return
                if action == "wait":
                    self.arm()
                    return
                if action != "prepare":
                    await self.phase("expired", reason="Start window missed.")
                    await self.notify(self.job["reason"])
                    return
                await self.phase("powering")
            await admin(self.hass, self.job["user"])
            if self.cloud.settings != self.job["configuration"]:
                raise ValueError("Printer settings changed.")
            await self.io(self.archive.check, self.job["file_id"])
            await Runner(self).execute()
            await self.notify("Print cycle finished. Inspect the printer.")
        except Exception as exc:
            reason = (
                str(exc)
                if type(exc) in (ValueError, TimeoutError) and str(exc)
                else "Check printer and Cloud status."
            )
            state = (
                "uncertain"
                if self.job["phase"] in ("sending", "monitoring", "cooling")
                else "failed"
            )
            if state == "uncertain":
                reason = "Check the printer before retrying. No command will be resent. " + reason
            await self.phase(state, reason=reason)
            await self.notify(reason)
        finally:
            self.task = None

    def consume(self, upload):
        with process_uploaded_file(self.hass, upload) as path:
            return self.archive.import_file(path)

    async def dispatch(self, action, params, user):
        async with self.lock:
            if self.stopping:
                raise ValueError("Printer manager unloading.")
            active = (self.job or {}).get("phase") in ACTIVE
            if action == "archive":
                return {"file": await self.io(self.consume, params["upload_id"])}
            if action == "remove":
                if active and self.job["file_id"] == params["file_id"]:
                    raise ValueError("File reserved by an active job.")
                await self.io(self.archive.remove, params["file_id"])
                return {"removed": True}
            if action == "status":
                return {**self.snapshot(), "files": await self.io(self.archive.list)}
            if action == "schedule":
                if active or self.task:
                    raise ValueError("There is already an active job.")
                self.cloud.bind()
                item = await self.io(self.archive.check, params["file_id"])
                planned = plan(
                    item,
                    params,
                    user,
                    time.time(),
                    self.hass.config.time_zone,
                    self.cloud.capabilities(),
                )
                planned["configuration"] = dict(self.cloud.settings)
                await self.save(planned)
                self.arm()
            elif action == "cancel":
                if (
                    not self.job
                    or self.job["phase"] != "scheduled"
                    or params["job_id"] != self.job["id"]
                ):
                    raise ValueError("Only the current pending reservation can be cancelled.")
                await self.phase("cancelled")
                self.disarm()
            else:
                raise ValueError("Unknown action.")
            return {"job": self.snapshot()["job"]}

    async def close(self, *_):
        self.stopping = True
        self.disarm()
        if self.task:
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
