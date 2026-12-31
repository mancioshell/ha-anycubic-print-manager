"""Expose one status sensor per printer, without exposing credentials."""

from datetime import timedelta

from homeassistant.components.sensor import SensorEntity
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from .const import UPSTREAM

SCAN_INTERVAL = timedelta(seconds=15)


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([Status(entry)])


class Status(SensorEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "manager"
    _attr_icon = "mdi:printer-3d"
    _unrecorded_attributes = frozenset({"caps", "job", "live"})

    def __init__(self, entry):
        self.manager = entry.runtime_data
        self._attr_unique_id = entry.entry_id
        self._attr_device_info = DeviceInfo(identifiers={(UPSTREAM, entry.unique_id)})

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(self.hass, self.manager.signal, self.async_write_ha_state)
        )

    async def async_update(self):
        try:
            self.manager.cloud.bind()
        except ValueError, LookupError:
            self._attr_available = False
        else:
            self._attr_available = True

    @property
    def native_value(self):
        return (self.manager.job or {}).get("phase", "idle")

    @property
    def extra_state_attributes(self):
        return self.manager.snapshot()
