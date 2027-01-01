"""Anycubic Print Manager. All control actions require an authenticated admin."""

import probatio as p
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import EVENT_HOMEASSISTANT_STOP, Platform
from homeassistant.core import SupportsResponse
from homeassistant.exceptions import ConfigEntryNotReady, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN, FLAGS
from .manager import Manager, admin

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = [Platform.SENSOR]
FILE = {p.Required("file_id"): p.Match(r"^[0-9a-f]{64}$")}
SCHEMAS = {
    "status": {},
    "camera_info": {},
    "archive": {p.Required("upload_id"): p.Match(r"^[0-9a-f]{32}$")},
    "remove": FILE,
    "cancel": {p.Required("job_id"): p.Match(r"^[0-9a-f]{32}$")},
    "schedule": {
        **FILE,
        p.Required("confirmed"): bool,
        p.Optional("mode"): p.In(["now", "power", "print", "finish"]),
        p.Optional("enqueue"): bool,
        p.Optional("queued_id"): p.Match(r"^[0-9a-f]{32}$"),
        p.Optional("dry_by_material"): bool,
        **{
            p.Optional(key): p.All(p.Coerce(float), p.Range(min=0, max=n))
            for key, n in (("price_kg", 10000), ("price_kwh", 1000), ("average_watts", 10000))
        },
        p.Optional("at"): str,
        **{
            p.Optional(key): p.All(p.Coerce(int), p.Range(min=0, max=n))
            for key, n in (("slot", 4), ("minutes", 10080), ("heat_seconds", 86400))
        },
        **{p.Optional(key): bool for key in (*FLAGS, "power_off")},
    },
}
SCHEMAS["preview"] = {
    key: value for key, value in SCHEMAS["schedule"].items() if str(key) != "confirmed"
}


async def async_setup(hass, config):
    async def handle(call):
        uid = call.context.user_id
        await admin(hass, uid)
        row = er.async_get(hass).async_get(call.data["printer"])
        entry = (
            hass.config_entries.async_get_entry(row.config_entry_id)
            if row and row.config_entry_id
            else None
        )
        if (
            not entry
            or row.platform != DOMAIN
            or row.disabled_by
            or entry.domain != DOMAIN
            or entry.state != ConfigEntryState.LOADED
        ):
            raise ServiceValidationError("Choose a loaded Print Manager sensor.")
        try:
            result = await entry.runtime_data.dispatch(call.service, call.data, uid)
        except (ValueError, LookupError, OSError) as exc:
            raise ServiceValidationError(str(exc)) from exc
        return result if call.return_response else None

    for name, fields in SCHEMAS.items():
        hass.services.async_register(
            DOMAIN,
            name,
            handle,
            schema=p.Schema({p.Required("printer"): cv.entity_id, **fields}),
            supports_response=SupportsResponse.OPTIONAL,
        )
    return True


async def async_setup_entry(hass, entry):
    try:
        manager = Manager(hass, entry)
    except (ValueError, LookupError) as exc:
        raise ConfigEntryNotReady(str(exc)) from exc
    entry.runtime_data = manager
    await manager.restore()
    try:
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except BaseException:
        await manager.close()
        raise
    entry.async_on_unload(hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, manager.close))
    return True


async def async_unload_entry(hass, entry):
    if await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        await entry.runtime_data.close()
        return True
    return False
