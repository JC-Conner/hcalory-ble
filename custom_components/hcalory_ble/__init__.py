"""The Hcalory BLE integration."""

from __future__ import annotations

import bleak
import bleak_retry_connector
import homeassistant.components.bluetooth
import homeassistant.exceptions
from homeassistant.components.bluetooth import async_ble_device_from_address
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ADDRESS, Platform
from homeassistant.core import HomeAssistant

from .const import CONF_MODEL, DOMAIN, LOGGER, MODEL_AUTO, MODEL_HBH3, MODEL_W1
from .coordinator import HcaloryCoordinator
from .hcalory_client import heater

PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.SELECT,
    Platform.SWITCH,
    Platform.NUMBER,
    Platform.CLIMATE,
]


def _determine_model(entry_data: dict) -> str:
    """Return the model from the config entry, defaulting to auto."""
    model = entry_data.get(CONF_MODEL, MODEL_AUTO)
    if model in (MODEL_AUTO, MODEL_W1, MODEL_HBH3):
        return model
    LOGGER.warning("Unknown model %r in entry data, falling back to auto", model)
    return MODEL_AUTO


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry[heater.HCaloryHeater]
) -> bool:
    mac_address = entry.data[CONF_ADDRESS]
    model = _determine_model(entry.data)
    LOGGER.debug("(%s) Setting up device (model=%s)", mac_address, model)
    LOGGER.debug("(%s) Closing any stale connections", mac_address)
    await bleak_retry_connector.close_stale_connections_by_address(mac_address)
    LOGGER.debug("(%s) Attempting to connect", mac_address)
    try:
        ble_device = async_ble_device_from_address(hass, mac_address, connectable=True)
        if ble_device is None:
            LOGGER.debug(
                "(%s) async_ble_device_from_address failed, using bleak_retry_connector",
                mac_address,
            )
            ble_device = await bleak_retry_connector.get_device(mac_address)
            if ble_device is None:
                raise homeassistant.exceptions.ConfigEntryNotReady(
                    f"{mac_address} Could not get BLEDevice. We cannot get a name this way. A heater needs a name."
                )

        if not ble_device.name:
            raise homeassistant.exceptions.ConfigEntryNotReady(
                f"Device with address {mac_address} didn't give us a name. A heater needs a name."
            )
        device = heater.HCaloryHeater(ble_device, model=model)
        await device.get_data()
        # The probe poll may have identified the real model. Adopt it so the
        # correct entity set is created (HBH-3 power level vs W1 setpoint).
        detected_model = getattr(device, "_detected_model", None)
        if model == MODEL_AUTO and detected_model:
            LOGGER.debug(
                "(%s) Auto-detected heater model: %s", mac_address, detected_model
            )
            device.model = detected_model
    except (TimeoutError, bleak.BleakError) as e:
        raise homeassistant.exceptions.ConfigEntryNotReady(
            f"Unable to connect to device {mac_address}"
        ) from e
    LOGGER.debug("(%s) Connected and paired", mac_address)
    entry.runtime_data = device
    device_name = ble_device.name
    if device_name is None:
        raise homeassistant.exceptions.ConfigEntryNotReady(
            f"Device with address {mac_address} unaccountably _still_ didn't give us a name. A. Device. Needs. A. Name."
        )
    _coordinator = HcaloryCoordinator(hass, device, mac_address, device_name)
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = _coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await _coordinator.async_config_entry_first_refresh()

    return True


async def async_unload_entry(
    hass: HomeAssistant, entry: ConfigEntry[heater.HCaloryHeater]
) -> bool:
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
        heater: heater.HCaloryHeater = entry.runtime_data
        # Safe even if we never managed to connect.
        await heater.disconnect()

    return unload_ok
