from __future__ import annotations

import asyncio
from typing import Any

import bleak
from homeassistant.components.climate import (
    ClimateEntity,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ADDRESS, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import slugify

from .const import DOMAIN, LOGGER, MANUFACTURER, MODEL_HBH3
from .coordinator import HcaloryCoordinator
from .hcalory_client import heater


async def async_setup_entry(
    hass: HomeAssistant,
    config: ConfigEntry[heater.HCaloryHeater],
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
    # The library reports HBH-3 temperatures in Celsius and W1 temperatures in
    # Fahrenheit. This must match, or Home Assistant shows 62.6 °C instead of
    # 17.0 °C. HcaloryW1Climate overrides it.
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS

    def __init__(
        self,
        coordinator: HcaloryCoordinator,
        entry: ConfigEntry[heater.HCaloryHeater],
    ) -> None:
        super().__init__(coordinator)
        self.entry = entry
        self.heater = self.entry.runtime_data
        self.address = self.entry.data[CONF_ADDRESS]
        self._change_lock = asyncio.Lock()
        # The heater reports 0 for its setting while it is off. Remember the last
        # valid value so the entity stays usable and automations do not fail.
        self._last_setting: int | None = None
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

    def _current_setting(self) -> int | None:
        """Return the heater's setting, falling back to the last known value."""
        if self.coordinator.data is not None:
            setting = int(self.coordinator.data.heater_setting)
            if 1 <= setting <= 35:
                self._last_setting = setting
                return setting
        return self._last_setting

    @property
    def hvac_action(self) -> HVACAction:
        """Return the *action* (not the mode) the heater is currently doing."""
        if self.coordinator.data is None:
            return HVACAction.OFF
        data = self.coordinator.data
        if data.heater_state == heater.HeaterState.hbh3_fan_only:
            return HVACAction.FAN
        if data.preheating or data.running:
            return HVACAction.HEATING
        return HVACAction.OFF

    async def _async_apply_hvac_mode(self, hvac_mode: HVACMode) -> None:
        try:
            if hvac_mode == HVACMode.OFF:
                await self.heater.stop_heat()
            elif hvac_mode == HVACMode.HEAT:
                await self.heater.start_heat()
            elif hvac_mode == HVACMode.FAN_ONLY:
                await self.heater.fan_only_mode()
            else:
                LOGGER.warning(
                    "(%s) Unsupported HVAC mode: %s", self.address, hvac_mode
                )
                return
        except (bleak.BleakError, TimeoutError) as err:
            raise HomeAssistantError(
                f"Could not switch heater {self.address} to {hvac_mode}: {err}"
            ) from err
        # The heater needs a moment before it reports the new state.
        await asyncio.sleep(1.5)
        await self.coordinator.async_request_refresh()


class HcaloryHBH3Climate(HcaloryClimateBase):
    """HBH-3/HBH1S climate entity.

    The heater runs in thermostat mode: it reports a target temperature in its
    status packet and is switched with on / fan-only / off commands.
    """

    _attr_hvac_modes = [HVACMode.OFF, HVACMode.HEAT, HVACMode.FAN_ONLY]
    _attr_supported_features = ClimateEntityFeature.TARGET_TEMPERATURE
    _attr_min_temp = 5.0
    _attr_max_temp = 35.0
    _attr_target_temperature_step = 1.0

    @property
    def hvac_mode(self) -> HVACMode:
        if self.coordinator.data is None:
            return HVACMode.OFF
        data = self.coordinator.data
        if data.heater_state == heater.HeaterState.hbh3_fan_only:
            return HVACMode.FAN_ONLY
        # Default to OFF: a state we cannot map (the heater reports states this
        # integration does not know yet) must never look like "heating".
        if data.running or data.preheating:
            return HVACMode.HEAT
        return HVACMode.OFF

    @property
    def native_target_temperature(self) -> float | None:
        data = self.coordinator.data
        if data is None:
            return None
        # Two cases where the setting field is NOT a usable temperature:
        # - gear mode: the field holds a power level (1-10)
        # - heater off: it reports 0, and the last known value is only the
        #   heater's stored thermostat setpoint, which is ignored in gear mode.
        # Showing it would look like an active setting that does nothing.
        if not data.running and not data.preheating:
            return None
        if data.heater_mode == heater.HeaterMode.gear:
            return None
        setting = self._current_setting()
        if setting is None or not self._attr_min_temp <= setting <= self._attr_max_temp:
            return None
        return float(setting)

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        await self._async_apply_hvac_mode(hvac_mode)

    async def async_set_temperature(self, **kwargs: Any) -> None:
        temperature = kwargs.get("temperature")
        if temperature is None:
            return
        async with self._change_lock:
            current = self._current_setting()
            if current is None:
                # Happens right after power-on: the heater reports 0 until its
                # first status packet with a real setting. Skip instead of
                # raising, so automations are not aborted - the next poll (or
                # the next automation run) will succeed.
                LOGGER.warning(
                    "(%s) Cannot change the target temperature yet: the heater "
                    "has not reported its current setting. Retrying on the next poll.",
                    self.address,
                )
                return
            target = int(round(temperature))
            steps = target - current
            if steps == 0:
                return
            LOGGER.debug(
                "(%s) changing target temperature from %d to %d (%d key presses)",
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
                    f"Could not change target temperature of {self.address}: {err}"
                ) from err
        await self.coordinator.async_request_refresh()


class HcaloryW1Climate(HcaloryClimateBase):
    """W1 climate entity.

    The W1 supports thermostat and gear modes. The target temperature maps to
    the heater's setting when in thermostat mode. Fan-only ("blow wind") is not
    implemented for this model, so it is not offered.
    """

    _attr_hvac_modes = [HVACMode.OFF, HVACMode.HEAT]
    _attr_supported_features = ClimateEntityFeature.TARGET_TEMPERATURE
    _attr_native_temperature_unit = UnitOfTemperature.FAHRENHEIT
    _attr_min_temp = 1.0
    _attr_max_temp = 104.0
    _attr_target_temperature_step = 1.0

    @property
    def hvac_mode(self) -> HVACMode:
        if self.coordinator.data is None:
            return HVACMode.OFF
        data = self.coordinator.data
        if data.running or data.preheating:
            return HVACMode.HEAT
        return HVACMode.OFF

    @property
    def native_target_temperature(self) -> float | None:
        if self.coordinator.data is not None:
            return float(self.coordinator.data.heater_setting)
        return None

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        await self._async_apply_hvac_mode(hvac_mode)

    async def async_set_temperature(self, **kwargs: Any) -> None:
        # "temperature" is the field Home Assistant hands over from the
        # set_temperature service. Referenced as a plain string on purpose: the
        # ATTR_TEMPERATURE constant was removed from climate.const in newer
        # core versions, and the service field name itself is stable.
        temperature = kwargs.get("temperature")
        if temperature is None:
            return
        async with self._change_lock:
            if self.coordinator.data is None:
                raise HomeAssistantError(
                    f"Current setpoint of {self.address} is unknown"
                )
            current = int(self.coordinator.data.heater_setting)
            target = int(round(temperature))
            steps = target - current
            if steps == 0:
                return
            LOGGER.debug(
                "(%s) changing setpoint from %d to %d (%d steps)",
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
                    f"Could not change setpoint of {self.address}: {err}"
                ) from err
        await self.coordinator.async_request_refresh()
