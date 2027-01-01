"""Pick an existing Cloud device, never collect credentials."""

import probatio as p
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import selector as s

from .adapter import lookup
from .const import ACTIVE, DOMAIN, PROFILES, UPSTREAM

CONTROLS = {
    "power": "switch",
    "meter": "sensor",
    "overload": "binary_sensor",
    "auto_off": "switch",
    "camera": "camera",
    "notify": "notify",
}


def form(hass, options, initial=False):
    fields = {}
    if initial:
        fields[p.Required("printer")] = s.DeviceSelector({"filter": {"integration": UPSTREAM}})
    fields[p.Required("feed", default=options.get("feed", "auto"))] = s.SelectSelector(
        {"options": ["auto", "ace", "external"], "translation_key": "feed"}
    )
    fields[p.Required("nozzle", default=str(options.get("nozzle", "0.4")))] = s.SelectSelector(
        {"options": ["0.2", "0.4", "0.6", "0.8"]}
    )
    for key, domain in CONTROLS.items():
        row = er.async_get(hass).async_get(options[key]) if options.get(key) else None
        hint = {"suggested_value": row.entity_id} if row else {}
        fields[p.Optional(key, description=hint)] = s.EntitySelector(
            {"filter": {"domain": domain}}
        )
    for material in PROFILES:
        key = material.lower() + "_temp"
        fields[p.Required(key, default=options.get(key, 45 if material == "PLA" else 0))] = (
            s.NumberSelector(
                {"min": 0, "max": 65, "step": 1, "mode": "box", "unit_of_measurement": "°C"}
            )
        )
        key = material.lower() + "_minutes"
        fields[p.Required(key, default=options.get(key, 0))] = s.NumberSelector(
            {"min": 0, "max": 1440, "step": 1, "mode": "box", "unit_of_measurement": "min"}
        )
    for key, limit, step in (
        ("price_kg", 10000, 0.01),
        ("price_kwh", 1000, "any"),
        ("average_watts", 10000, 1),
    ):
        fields[p.Required(key, default=options.get(key, 0))] = s.NumberSelector(
            {"min": 0, "max": limit, "step": step, "mode": "box"}
        )
    return p.Schema(fields)


def selections(hass, data, entry_id=None):
    out = {k: v for k, v in data.items() if k not in ("printer", *CONTROLS)}
    for key, domain in CONTROLS.items():
        if target := data.get(key):
            row = er.async_get(hass).async_get(target)
            if not row or row.disabled_by or row.domain != domain or row.id in out.values():
                raise ValueError("invalid_control")
            out[key] = row.id
    if "power" in out:
        for entry in hass.config_entries.async_entries(DOMAIN):
            if entry.entry_id != entry_id and entry.options.get("power") == out["power"]:
                raise ValueError("shared_power")
    for mat in PROFILES:
        key = mat.lower() + "_temp"
        if out.get(key) and (not 35 <= out[key] <= 65 or int(out[key]) != out[key]):
            raise ValueError("invalid_temperature")
    return out


class Flow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return Options()

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            try:
                device, key, *_ = lookup(self.hass, user_input["printer"])
                await self.async_set_unique_id(key)
                self._abort_if_unique_id_configured()
                options = selections(self.hass, user_input)
            except LookupError:
                errors["base"] = "not_ready"
            except ValueError as exc:
                errors["base"] = (
                    str(exc)
                    if str(exc) in ("invalid_control", "shared_power", "invalid_temperature")
                    else "unsupported"
                )
            else:
                return self.async_create_entry(
                    title=device.name_by_user or device.name or "Kobra S1",
                    data={"printer": device.id},
                    options=options,
                )
        return self.async_show_form(
            step_id="user", data_schema=form(self.hass, {}, True), errors=errors
        )


class Options(config_entries.OptionsFlowWithReload):
    async def async_step_init(self, user_input=None):
        entry = self.config_entry
        manager = getattr(entry, "runtime_data", None)
        if not manager or manager.lock.locked() or (manager.job or {}).get("phase") in ACTIVE:
            return self.async_abort(reason="in_use")
        errors = {}
        if user_input is not None:
            try:
                options = selections(self.hass, user_input, entry.entry_id)
            except ValueError as exc:
                errors["base"] = str(exc)
            else:
                return self.async_create_entry(data=options)
        return self.async_show_form(
            step_id="init", data_schema=form(self.hass, entry.options), errors=errors
        )
