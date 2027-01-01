"""The ONLY module coupled to ljschmitt's Python API and registry keys."""

from __future__ import annotations

import asyncio
import math

from .const import FLAGS, UPSTREAM
from .gcode import model_id

SUPPORTED = {"0.5.7-beta.2", "0.5.7-beta.5"}


def lookup(hass, device_id):
    from homeassistant.helpers import device_registry as dr
    from homeassistant.loader import async_get_loaded_integration

    device = dr.async_get(hass).async_get(device_id)
    if not device or device.disabled_by:
        raise ValueError("Select an enabled Anycubic printer.")
    key = next((v for d, v in device.identifiers if d == UPSTREAM), None)
    if not key:
        raise ValueError("This device is not registered by Anycubic Cloud.")
    model = model_id(device.model)
    candidates = []
    primary = getattr(device, "config_entry_id", None)
    for eid in (primary,) if primary else device.config_entries:
        entry = hass.config_entries.async_get_entry(eid)
        if not entry or entry.domain != UPSTREAM:
            continue
        coordinator = hass.data.get(UPSTREAM, {}).get(eid, {}).get("coordinator")
        if coordinator and hasattr(coordinator, "get_printer_for_device_id"):
            printer = coordinator.get_printer_for_device_id(device_id)
            if printer:
                candidates.append((coordinator, printer))
    if len(candidates) != 1:
        raise LookupError("Load a single Anycubic Cloud account for this device.")
    coordinator, printer = candidates[0]
    version = str(async_get_loaded_integration(hass, UPSTREAM).version).lstrip("v")
    return (
        device,
        key,
        model,
        version,
        coordinator.anycubic_api,
        printer,
        coordinator.entry.options,
        coordinator.entry.entry_id,
    )


def registered(hass, device_id):
    from homeassistant.helpers import entity_registry as er

    rows = er.async_entries_for_device(er.async_get(hass), device_id)
    return {
        entry.translation_key: entry.entity_id
        for entry in rows
        if entry.platform == UPSTREAM and not entry.disabled_by and entry.translation_key
    }


def value(state, default=None):
    if state is None:
        return default
    try:
        v = float(state.state)
        return v if math.isfinite(v) else default
    except ValueError, TypeError:
        return default


class Cloud:
    def __init__(self, hass, entry):
        self.hass = hass
        self.entry = entry
        self.device_id = entry.data["printer"]
        self.settings = {**entry.data, **entry.options}
        self.bind()

    def bind(self):
        (
            device,
            key,
            self.model,
            self.version,
            self.api,
            self.printer,
            self.upstream_options,
            self.cloud_entry_id,
        ) = lookup(self.hass, self.device_id)
        if key != self.entry.unique_id:
            raise ValueError("The printer identity changed.")
        self.entities = registered(self.hass, self.device_id)
        self.name = device.name_by_user or device.name or self.entry.title

    def camera_info(self):
        """Only return the upstream routing pair to the requesting administrator."""
        self.bind()
        if self.version not in SUPPORTED or not callable(
            getattr(self.printer, "get_camera_session", None)
        ):
            raise ValueError("This version of Anycubic Cloud has no supported viewer.")
        return {"config_entry": self.cloud_entry_id, "printer_id": self.printer.id}

    def control(self, key):
        """Resolve optional entities by registry ID so renames do not redirect power."""
        from homeassistant.helpers import entity_registry as er

        ref = self.settings.get(key)
        if not ref:
            return None
        row = er.async_get(self.hass).async_get(ref)
        return row.entity_id if row and not row.disabled_by else None

    def state(self, key):
        entity_id = self.entities.get(key)
        return self.hass.states.get(entity_id) if entity_id else None

    def status(self, key):
        obj = self.state(key)
        return obj.state if obj else "unavailable"

    def presets(self, *, live=False):
        result = []
        for n in range(1, 5):
            key = f"drying_start_preset_{n}"
            obj = self.state(key)
            try:
                if obj and obj.state != "unavailable":
                    temp = int(obj.attributes["temperature"])
                    duration = int(obj.attributes["duration"])
                elif not live:
                    # Permit planning while the printer is powered down.
                    temp = int(self.upstream_options[f"drying_preset_temperature_{n}"])
                    duration = int(self.upstream_options[f"drying_preset_duration_{n}"])
                else:
                    continue
            except KeyError, ValueError, TypeError:
                continue
            if temp > 0 and duration > 0:
                result.append(dict(key=key, temperature=temp, minutes=duration))
        return result

    def capabilities(self):
        mode = self.settings.get("feed", "auto")
        ace = mode == "ace" or (
            mode == "auto"
            and bool(
                getattr(self.printer, "primary_multi_color_box", None)
                or self.status("ace_spools") == "active"
            )
        )
        return dict(
            model=self.model,
            cloud_version=self.version,
            compatible=self.version in SUPPORTED,
            ace=ace,
            plug=bool(self.settings.get("power")),
            nozzle=float(self.settings.get("nozzle", 0.4)),
            profiles={
                k: self.settings.get(k.lower() + "_temp", 45 if k == "PLA" else 0)
                for k in ("PLA", "PETG", "ASA", "ABS")
            },
            presets=self.presets() if ace else [],
            planning=2,
            drying_minutes={
                k: int(self.settings.get(k.lower() + "_minutes", 0))
                for k in ("PLA", "PETG", "ASA", "ABS")
            },
            currency=self.hass.config.currency or "",
            rates={
                key: self.settings.get(key, 0)
                for key in ("price_kg", "price_kwh", "average_watts")
            },
            cloud_camera=self.version in SUPPORTED
            and callable(getattr(self.printer, "get_camera_session", None)),
            camera=self.control("camera"),
            power_meter=self.control("meter"),
        )

    def snapshot(self):
        power = self.control("power")
        meter = self.control("meter")
        plug = self.hass.states.get(power) if power else None
        spools = self.state("ace_spools")
        slots = (spools.attributes.get("spool_info") or []) if spools else []
        return dict(
            online=self.status("printer_online") == "on",
            busy=self.status("is_busy") == "on",
            plug_state=plug.state if plug else None,
            watts=value(self.hass.states.get(meter)) if meter else None,
            nozzle_temp=value(self.state("curr_nozzle_temp")),
            bed_temp=value(self.state("curr_hotbed_temp")),
            ace_temp=value(self.state("ace_current_temperature")),
            humidity=value(self.state("ace_humidity")),
            progress=value(self.state("job_progress")),
            remaining=value(self.state("job_time_remaining")),
            drying=self.status("dry_status_is_drying") == "on",
            slots=[
                {
                    k: s.get(k)
                    for k in (
                        "slot",
                        "material_type",
                        "spool_loaded",
                        "consumables_percent",
                        "color",
                    )
                }
                for s in slots
                if isinstance(s, dict)
            ],
        )

    async def press(self, key):
        target = self.entities.get(key)
        if not target or not target.startswith("button."):
            raise ValueError("Required Anycubic control is unavailable: " + key)
        await self.hass.services.async_call(
            "button", "press", {"entity_id": target}, blocking=True
        )

    def verify_transport(self, job):
        if self.version not in SUPPORTED:
            raise ValueError("Anycubic Cloud version has not been verified.")
        if self.printer.secondary_multi_color_box is not None:
            raise ValueError("Multiple feeders are unsupported in this beta.")
        if job["slot"] is None and self.printer.has_print_material_sources:
            raise ValueError("External spool requested but an ACE is connected.")
        if job["slot"] is not None and not self.printer.primary_multi_color_box:
            raise ValueError("Primary ACE not detected.")

    async def upload(self, job, name, content):
        from custom_components.anycubic_ha_integration.anycubic_cloud_api.data_models.orders import (
            AnycubicStartPrintRequestCloud,
        )

        self.verify_transport(job)
        return await prepare_upload(
            self.api, self.printer, job, name, content, AnycubicStartPrintRequestCloud
        )

    async def send(self, order):
        return await submit_once(self.api, self.printer, order)


async def prepare_upload(api, printer, job, name, content, request_type):
    """Match the upstream temporary-upload path, with local material parsing."""
    if not printer.is_available or printer.is_busy:
        raise ValueError("Printer unavailable.")
    parsed = await api.read_gcode_file(file_name=name, file_bytes=content)
    materials = parsed.material_list
    if not materials or len(materials) != 1:
        raise ValueError("Expected one filament in Anycubic metadata.")
    mapping = None
    if job["slot"] is not None:
        indices = printer.print_slot_numbers_to_indices([job["slot"]])
        mapping = printer.build_mapping_for_material_list(
            slot_index_list=indices, material_list=materials
        )
        if not mapping or len(mapping) != 1:
            raise ValueError("Invalid ACE mapping.")
    elif printer.has_print_material_sources:
        raise ValueError("Unexpected attached feeder.")
    remote_id = await asyncio.wait_for(
        api.upload_file_to_cloud(file_name=name, file_bytes=content, temp_file=True), 240
    )
    if type(remote_id) is not int or remote_id <= 0:
        raise ValueError("Upload not acknowledged.")
    request = request_type(
        file_id=remote_id, is_delete_file=True, task_options={k: job["options"][k] for k in FLAGS}
    )
    return request, mapping


async def submit_once(api, printer, order):
    if not printer.is_available or printer.is_busy:
        raise ValueError("Printer no longer available.")
    request, mapping = order
    # Deliberately skip print_with_cloud_file_id's retry loop on missing msgid.
    return await asyncio.wait_for(
        api._send_order_start_print(
            printer=printer, print_request=request, ams_box_mapping=mapping
        ),
        60,
    )
