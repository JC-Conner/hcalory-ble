"""Switch platform for the Hcalory BLE integration.

The switch is a thin wrapper around the heater's start/stop command. It maps to
the same wire command as ``HVACMode.HEAT``/``HVACMode.OFF`` on the climate
entity, but is more convenient for automations.
"""

from __future__ import annotations

import asyncio
from typing import Any

import bleak
from homeassistant.components.switch import (
    SwitchDeviceClass,
    SwitchEntity,
    SwitchEntityDescription,
)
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
    entity_description = SwitchEntityDescription(
        key="heater_power", device_class=SwitchDeviceClass.SWITCH, name="Heater Power"
    )
    async_add_entities([HcalorySwitch(coordinator, config, entity_description)])
    return True


class HcalorySwitch(HcaloryHeaterEntity, SwitchEntity):
    @property
    def is_on(self) -> bool | None:
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.running

    async def _async_send(self, turn_on: bool) -> None:
        """Send start/stop and refresh the state afterwards.

        No ``get_data()`` before the command: ``send_command()`` already ensures
        the connection, and a failed poll must not block switching the heater.
        """
        LOGGER.debug(
            "(%s) turning %s. Is connected: %s",
            self.address,
            "on" if turn_on else "off",
            self.heater.is_connected,
        )
        try:
            if turn_on:
                await self.heater.start_heat()
            else:
                await self.heater.stop_heat()
        except (TimeoutError, bleak.BleakError, AttributeError) as err:
            raise HomeAssistantError(
                f"Could not turn {'on' if turn_on else 'off'} heater {self.address}: {err}"
            ) from err

        # The heater reacts within a second; give it a moment before polling so
        # the new state is already reported.
        await asyncio.sleep(1.5)
        await self.coordinator.async_request_refresh()

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._async_send(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._async_send(False)
