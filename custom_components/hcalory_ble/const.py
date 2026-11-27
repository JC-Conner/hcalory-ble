"""Constants for the Hcalory BLE integration."""

import logging
from typing import Final, Literal

DataAttributeType = Literal[
    "heater_state",
    "heater_mode",
    "heater_setting",
    "voltage",
    "body_temperature",
    "ambient_temperature",
    "fan_speed",
]
DOMAIN: Final[str] = "hcalory_ble"
MANUFACTURER = "HCalory"

GET_DEVICE_TIMEOUT = 5  # seconds
MANUFACTURER_BLE_ID: int = 45548

W1_SERVICE_UUID = "0000fff0-0000-1000-8000-00805f9b34fb"
HBH3_SERVICE_UUID = "0000bd39-0000-1000-8000-00805f9b34fb"

DEVICE_SERVICE_UUIDS: set[str] = {W1_SERVICE_UUID, HBH3_SERVICE_UUID}

CONF_MODEL = "model"
MODEL_AUTO = "auto"
MODEL_W1 = "w1"
MODEL_HBH3 = "hbh3"

LOGGER = logging.getLogger(__package__)
