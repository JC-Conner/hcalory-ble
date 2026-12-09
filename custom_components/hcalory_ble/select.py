import asyncio

import bleak
from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, LOGGER
from .coordinator import HcaloryCoordinator
from .entity import HcaloryHeaterEntity
from .hcalory_client import heater


async def async_setup_entry(
    hass: HomeAssistant,
    config: ConfigEntry[heater.HCaloryHeater],
    async_add_entities: AddEntitiesCallback,
) -> bool:
    coordinator: HcaloryCoordinator = hass.data[DOMAIN][config.entry_id]

    # Both models report their mode in status byte 21 and accept the same
    # gear/thermostat command values.
    entity_description = SelectEntityDescription(
        key="heater_mode",
        name="Heater Mode",
        options=["thermostat", "gear"],
    )
    async_add_entities(
        [HcaloryModeSelectEntity(coordinator, config, entity_description)]
    )
    return True


class HcaloryModeSelectEntity(HcaloryHeaterEntity, SelectEntity):
    @property
    def current_option(self) -> str | None:
        if self.coordinator.data is None:
            return None
        current_mode = self.coordinator.data.heater_mode
        if not isinstance(current_mode, heater.HeaterMode):
            return None
        # Unknown/derived modes (e.g. ``unknown_7``) are not selectable options.
        if current_mode.name not in self.options:
            return None
        return current_mode.name

    async def async_select_option(self, option: str) -> None:
        if option not in self.options:
            raise HomeAssistantError(
                f"Unsupported heater mode {option!r} for {self.address}"
            )
        LOGGER.debug("(%s) selecting option %s", self.address, option)
        try:
            if option == "gear":
                await self.heater.set_gear_mode()
            else:
                await self.heater.set_thermostat_mode()
        except (bleak.BleakError, TimeoutError, NotImplementedError) as err:
            raise HomeAssistantError(
                f"Could not switch heater {self.address} to mode {option}: {err}"
            ) from err
        # The heater needs a moment before it reports the new mode.
        await asyncio.sleep(1)
        await self.coordinator.async_request_refresh()
