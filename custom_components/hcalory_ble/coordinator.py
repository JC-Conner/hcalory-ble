from __future__ import annotations

import asyncio
import json
from datetime import timedelta

import aioesphomeapi.core
from bleak import BleakError
from bleak_retry_connector import close_stale_connections_by_address
from homeassistant.components import bluetooth
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DOMAIN, LOGGER
from .hcalory_client import heater

# The Hcalory app polls every 100 milliseconds. That is pointless for Home
# Assistant: every poll is a full BLE round trip (often through an ESPHome
# proxy), and hammering the link is what makes the connection flaky. 30 seconds
# is plenty to follow a diesel heater, which changes state on the scale of
# minutes.
SCAN_INTERVAL = timedelta(seconds=30)

# One poll (connect + handshake + status query, including one retry) must never
# outlive this. The library gives up on a single status query after ~18 s, so a
# reconnect plus one retry fits comfortably.
POLL_TIMEOUT = 75.0


class HcaloryCoordinator(DataUpdateCoordinator[heater.HeaterResponse]):
    def __init__(
        self,
        hass: HomeAssistant,
        heater_device: heater.HCaloryHeater,
        address: str,
        name: str,
    ) -> None:
        super().__init__(
            hass=hass, logger=LOGGER, name=DOMAIN, update_interval=SCAN_INTERVAL
        )
        self.heater: heater.HCaloryHeater = heater_device
        self.address: str = address
        self.name: str = name
        # Number of consecutive failed polls. Used to decide whether the old
        # link is a zombie that has to be torn down before reconnecting.
        self._failed_attempts: int = 0

    async def async_shutdown(self) -> None:
        LOGGER.debug("Shutdown")
        await super().async_shutdown()
        await self.heater.disconnect()

    async def async_find_device(self) -> None:
        """Refresh the ``BLEDevice`` the heater talks to.

        This does *not* connect: ``get_data()`` connects on demand, which keeps
        a single connect path and avoids the double polling we used to do.
        """
        device = bluetooth.async_ble_device_from_address(
            self.hass, self.address, connectable=True
        )
        if device is None:
            raise UpdateFailed(
                f"No connectable BLE device for {self.address}. "
                "Is a Bluetooth adapter or ESPHome proxy in range?"
            )
        if not device.name:
            raise UpdateFailed(
                f"BLE device {self.address} has no name. A heater needs a name."
            )
        self.heater.device = device

    async def _async_update_data(self) -> heater.HeaterResponse:
        LOGGER.debug("Polling device %s", self.address)

        if not self.heater.is_connected:
            # This is normal for these heaters: they drop the GATT link once a
            # poll is answered, so nearly every poll starts with a reconnect.
            # Real problems surface as UpdateFailed below, not here.
            LOGGER.debug(
                "Heater %s with addr %s is not connected. Reconnecting.",
                self.name,
                self.address,
            )

            # Only after a real failure: a stale link may still occupy a
            # connection slot on the ESPHome proxy and block the reconnect.
            if self._failed_attempts:
                await close_stale_connections_by_address(self.address)

            await self.async_find_device()

        try:
            async with asyncio.timeout(POLL_TIMEOUT):
                data = await self.heater.get_data()
        except (
            BleakError,
            TimeoutError,
            ValueError,
            aioesphomeapi.core.BluetoothGATTAPIError,
            aioesphomeapi.core.BluetoothConnectionDroppedError,
        ) as err:
            self._failed_attempts += 1
            # Deliberately not LOGGER.exception(): DataUpdateCoordinator already
            # reports the UpdateFailed message. A full traceback per poll is
            # what flooded the log.
            LOGGER.debug(
                "Poll attempt %d for %s failed: %s",
                self._failed_attempts,
                self.address,
                err,
                exc_info=True,
            )
            raise UpdateFailed(
                f"Error getting data from device with addr {self.address}: {err}"
            ) from err

        self._failed_attempts = 0
        LOGGER.debug(
            "Data from %s (addr %s): %s",
            self.name,
            self.address,
            json.dumps(data.asdict(), indent=4, sort_keys=True),
        )
        return data
