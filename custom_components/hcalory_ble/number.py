from __future__ import annotations

import asyncio

import bleak
from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntity,
    NumberEntityDescription,
    NumberMode,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, LOGGER, MODEL_HBH3
from .coordinator import HcaloryCoordinator
from .entity import HcaloryHeaterEntity
from .hcalory_client import heater

# The heater's "setting" field holds the target temperature (degC) in
# thermostat mode and the gear level (1-10) in gear mode.
HBH3_MAX_SETTING = 35


async def async_setup_entry(
    hass: HomeAssistant,
    config: ConfigEntry[heater.HCaloryHeater],
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: HcaloryCoordinator = hass.data[DOMAIN][config.entry_id]
    heater_model = coordinator.heater.model

    if heater_model == MODEL_HBH3:
        # The key stays "heater_power_level" on purpose: the entity already
        # exists in the registry and keeps its identity. Neither a unit nor a
        # device class is declared, because the field is a temperature in
        # thermostat mode and a bare level in gear mode.
        entity_description = NumberEntityDescription(
            key="heater_power_level",
            mode=NumberMode.BOX,
            name="Heater Setting",
            native_min_value=1.0,
            native_max_value=float(HBH3_MAX_SETTING),
            native_step=1.0,
        )
        async_add_entities(
            [HcaloryHBH3SettingNumber(coordinator, config, entity_description)]
        )
        return

    # W1 thermostat/gear setting.
    entity_description = NumberEntityDescription(
        key="heater_setting",
        device_class=NumberDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.FAHRENHEIT,
        mode=NumberMode.BOX,
        name="Heater Setting",
        native_min_value=1.0,
        native_max_value=104.0,
        native_step=1.0,
    )
    async_add_entities([HcalorySettingNumber(coordinator, config, entity_description)])


class HcalorySettingNumber(HcaloryHeaterEntity, NumberEntity):
    """W1 setpoint.

    The W1 has no "set setpoint" command: the value is changed by sending
    up/down key presses, one per degree. That is why this walks the delta
    instead of sending a single write.
    """

    def __init__(
        self,
        coordinator: HcaloryCoordinator,
        entry: ConfigEntry[heater.HCaloryHeater],
        entity_description: NumberEntityDescription,
    ) -> None:
        super().__init__(coordinator, entry, entity_description)
        self._change_lock = asyncio.Lock()

    @property
    def native_value(self) -> float | None:
        if self.coordinator.data is None:
            return None
        return float(self.coordinator.data.heater_setting)

    async def async_set_native_value(self, value: float) -> None:
        async with self._change_lock:
            if self.coordinator.data is None:
                raise HomeAssistantError(
                    f"Current setpoint of {self.address} is unknown"
                )
            current = int(self.coordinator.data.heater_setting)
            target = int(round(value))
            if current == target:
                return
            LOGGER.debug(
                "(%s) changing setpoint from %d to %d", self.address, current, target
            )
            try:
                for _ in range(abs(target - current)):
                    if target > current:
                        await self.heater.change_setting_up()
                    else:
                        await self.heater.change_setting_down()
                    await asyncio.sleep(0.3)
            except (bleak.BleakError, TimeoutError) as err:
                raise HomeAssistantError(
                    f"Could not change setpoint of {self.address}: {err}"
                ) from err

        await self.coordinator.async_request_refresh()

        new_value = (
            None if self.coordinator.data is None
            else int(self.coordinator.data.heater_setting)
        )
        if new_value is not None and new_value == current:
            LOGGER.warning(
                "(%s) Attempt to change setpoint from %d to %d did not change "
                "anything. Giving up so we don't accidentally change the "
                "setpoint to something bonkers.",
                self.address,
                current,
                target,
            )


class HcaloryHBH3SettingNumber(HcaloryHeaterEntity, NumberEntity):
    """HBH-3/HBH1S setting field.

    Holds the target temperature (degC) in thermostat mode and the gear level
    (1-10) in gear mode. The heater has no "set value" command, so the value is
    walked with up/down key presses, one step per unit - the same way the arrow
    keys on the heater's own panel work.
    """

    def __init__(
        self,
        coordinator: HcaloryCoordinator,
        entry: ConfigEntry[heater.HCaloryHeater],
        entity_description: NumberEntityDescription,
    ) -> None:
        super().__init__(coordinator, entry, entity_description)
        self._change_lock = asyncio.Lock()
        # The heater reports 0 for its setting while it is off.
        self._last_setting: int | None = None

    def _current_setting(self) -> int | None:
        if self.coordinator.data is not None:
            setting = int(self.coordinator.data.heater_setting)
            if 1 <= setting <= HBH3_MAX_SETTING:
                self._last_setting = setting
                return setting
        return self._last_setting

    @property
    def native_value(self) -> float | None:
        setting = self._current_setting()
        if setting is None:
            return None
        return float(setting)

    async def async_set_native_value(self, value: float) -> None:
        async with self._change_lock:
            current = self._current_setting()
            if current is None:
                LOGGER.warning(
                    "(%s) Cannot change the setting yet: the heater has not "
                    "reported its current value. Retrying on the next poll.",
                    self.address,
                )
                return
            target = int(round(value))
            steps = target - current
            if steps == 0:
                return
            LOGGER.debug(
                "(%s) changing setting from %d to %d (%d key presses)",
                self.address,
                current,
                target,
                steps,
            )
            try:
                for _ in range(abs(steps)):
                    if steps > 0:
                        await self.heater.change_setting_up()
                    else:
                        await self.heater.change_setting_down()
                    # The heater needs a moment between key presses.
                    await asyncio.sleep(0.3)
            except (bleak.BleakError, TimeoutError) as err:
                raise HomeAssistantError(
                    f"Could not change the setting of {self.address}: {err}"
                ) from err

        await self.coordinator.async_request_refresh()
