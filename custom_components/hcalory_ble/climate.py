from __future__ import annotations

import hcalory_control.heater
from homeassistant.components.climate import (
    ClimateEntity,
    ClimateEntityFeature,
    HVACMode,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ADDRESS, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import slugify

from .const import DOMAIN, LOGGER, MANUFACTURER, MODEL_HBH3, MODEL_W1
from .coordinator import HcaloryCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    config: ConfigEntry[hcalory_control.heater.HCaloryHeater],
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: HcaloryCoordinator = hass.data[DOMAIN][config.entry_id]
    heater_model = coordinator.heater.model
    LOGGER.debug(
        "(%s) Setting up climate platform for model %s",
        coordinator.heater.device.address,
        heater_model,
    )

    if heater_model == MODEL_HBH3:
        async_add_entities([HcaloryHBH3Climate(coordinator, config)])
    else:
        async_add_entities([HcaloryW1Climate(coordinator, config)])


class HcaloryClimateBase(CoordinatorEntity[HcaloryCoordinator], ClimateEntity):
    _attr_name = "Climate"
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_precision = 0.1

    def __init__(
        self,
        coordinator: HcaloryCoordinator,
        entry: ConfigEntry[hcalory_control.heater.HCaloryHeater],
    ) -> None:
        super().__init__(coordinator)
        self.entry = entry
        self.heater = self.entry.runtime_data
        self.address = self.entry.data[CONF_ADDRESS]
        self._attr_device_info = DeviceInfo(
            connections={(CONNECTION_BLUETOOTH, self.address)},
            manufacturer=MANUFACTURER,
            name=coordinator.name,
        )
        self._attr_unique_id = slugify(f"{coordinator.name}_climate")

    @property
    def native_current_temperature(self) -> float | None:
        if self.coordinator.data is not None:
            return self.coordinator.data.ambient_temperature
        return None

    @property
    def hvac_action(self) -> HVACMode | None:
        if self.coordinator.data is None:
            return None
        state = self.coordinator.data.heater_state
        if state == hcalory_control.heater.HeaterState.hbh3_off:
            return HVACMode.OFF
        if state == hcalory_control.heater.HeaterState.hbh3_fan_only:
            return HVACMode.FAN_ONLY
        if state == hcalory_control.heater.HeaterState.hbh3_heating:
            return HVACMode.HEAT
        # W1 states
        if state in (
            hcalory_control.heater.HeaterState.off,
            hcalory_control.heater.HeaterState.cooldown,
            hcalory_control.heater.HeaterState.cooldown_received,
            hcalory_control.heater.HeaterState.cooldown_starting,
        ):
            return HVACMode.OFF
        if state == hcalory_control.heater.HeaterState.error:
            return HVACMode.OFF
        return HVACMode.HEAT


class HcaloryHBH3Climate(HcaloryClimateBase):
    """HBH-3/HBH1S climate entity.

    Maps power level 1-10 to fan modes. Target temperature is not meaningful
    for this heater, so it is reported as the current power level and changes
    are ignored.
    """

    _attr_hvac_modes = [HVACMode.OFF, HVACMode.HEAT, HVACMode.FAN_ONLY]
    _attr_fan_modes = [str(i) for i in range(1, 11)]
    _attr_supported_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE | ClimateEntityFeature.FAN_MODE
    )
    _attr_min_temp = 1.0
    _attr_max_temp = 10.0
    _attr_target_temperature_step = 1.0

    @property
    def hvac_mode(self) -> HVACMode:
        if self.coordinator.data is None:
            return HVACMode.OFF
        state = self.coordinator.data.heater_state
        if state == hcalory_control.heater.HeaterState.hbh3_off:
            return HVACMode.OFF
        if state == hcalory_control.heater.HeaterState.hbh3_fan_only:
            return HVACMode.FAN_ONLY
        return HVACMode.HEAT

    @property
    def native_target_temperature(self) -> float | None:
        if self.coordinator.data is not None:
            return float(self.coordinator.data.heater_setting)
        return None

    @property
    def fan_mode(self) -> str | None:
        if self.coordinator.data is not None:
            level = self.coordinator.data.heater_setting
            if 1 <= level <= 10:
                return str(level)
            return self._attr_fan_modes[0]
        return None

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        if hvac_mode == HVACMode.OFF:
            await self.heater.stop_heat()
        elif hvac_mode == HVACMode.HEAT:
            await self.heater.start_heat()
        elif hvac_mode == HVACMode.FAN_ONLY:
            await self.heater.fan_only_mode()
        else:
            LOGGER.warning("(%s) Unsupported HVAC mode: %s", self.address, hvac_mode)
            return
        await self.coordinator.async_refresh()

    async def async_set_fan_mode(self, fan_mode: str) -> None:
        try:
            level = int(fan_mode)
        except ValueError:
            LOGGER.warning("(%s) Invalid fan mode: %s", self.address, fan_mode)
            return
        await self.heater.set_power_level(level)
        await self.coordinator.async_refresh()

    async def async_set_temperature(self, **kwargs) -> None:
        # HBH-3 has no real thermostat setpoint; ignore target temp changes.
        LOGGER.debug(
            "(%s) HBH-3 target temperature changes are not supported, ignoring",
            self.address,
        )


class HcaloryW1Climate(HcaloryClimateBase):
    """W1 climate entity.

    The W1 supports thermostat and gear modes. The target temperature maps to
    the heater's setting when in thermostat mode.
    """

    _attr_hvac_modes = [HVACMode.OFF, HVACMode.HEAT, HVACMode.FAN_ONLY]
    _attr_supported_features = ClimateEntityFeature.TARGET_TEMPERATURE
    _attr_min_temp = 1.0
    _attr_max_temp = 104.0
    _attr_target_temperature_step = 1.0

    @property
    def hvac_mode(self) -> HVACMode:
        if self.coordinator.data is None:
            return HVACMode.OFF
        state = self.coordinator.data.heater_state
        if state == hcalory_control.heater.HeaterState.off:
            return HVACMode.OFF
        return HVACMode.HEAT

    @property
    def native_target_temperature(self) -> float | None:
        if self.coordinator.data is not None:
            return float(self.coordinator.data.heater_setting)
        return None

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        if hvac_mode == HVACMode.OFF:
            await self.heater.stop_heat()
        elif hvac_mode == HVACMode.HEAT:
            await self.heater.start_heat()
        elif hvac_mode == HVACMode.FAN_ONLY:
            await self.heater.fan_only_mode()
        else:
            LOGGER.warning("(%s) Unsupported HVAC mode: %s", self.address, hvac_mode)
            return
        await self.coordinator.async_refresh()

    async def async_set_temperature(self, **kwargs) -> None:
        temperature = kwargs.get("temperature")
        if temperature is None:
            return
        new_value = int(temperature)
        if self.coordinator.data is None:
            return
        current_value = int(self.coordinator.data.heater_setting)
        while current_value != new_value:
            if current_value < new_value:
                current_value += 1
                await self.heater.send_command(hcalory_control.heater.Command.up)
            else:
                current_value -= 1
                await self.heater.send_command(hcalory_control.heater.Command.down)
            await self.coordinator.async_refresh()
            await self.heater.get_data()
