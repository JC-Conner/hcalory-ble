import dataclasses
import enum
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Generic, TypeVar

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.typing import StateType

from .const import DOMAIN, LOGGER, MODEL_HBH3, DataAttributeType
from .coordinator import HcaloryCoordinator
from .entity import HcaloryHeaterEntity
from .hcalory_client import heater

_T = TypeVar("_T")


@dataclass(frozen=True, kw_only=True)
class HcalorySensorDescription(SensorEntityDescription, Generic[_T]):
    data_attribute: DataAttributeType
    # Set to a tuple of models that expose this sensor. None = all models.
    models: tuple[str, ...] | None = None


SENSORS: tuple[HcalorySensorDescription, ...] = (
    HcalorySensorDescription[str](
        key="heater_state",
        device_class=SensorDeviceClass.ENUM,
        options=heater.HeaterState.list(),
        data_attribute="heater_state",
        name="Heater State",
    ),
    HcalorySensorDescription[int](
        key="voltage",
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement="V",
        data_attribute="voltage",
        name="Voltage",
    ),
    HcalorySensorDescription[int](
        key="body_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement="°F",
        data_attribute="body_temperature",
        name="Body Temperature",
    ),
    HcalorySensorDescription[int](
        key="ambient_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement="°F",
        data_attribute="ambient_temperature",
        name="Ambient Temperature",
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    config: ConfigEntry[heater.HCaloryHeater],
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: HcaloryCoordinator = hass.data[DOMAIN][config.entry_id]
    heater_model = coordinator.heater.model
    # The library reports HBH-3 temperatures in Celsius and W1 in Fahrenheit.
    temperature_unit = (
        UnitOfTemperature.CELSIUS
        if heater_model == MODEL_HBH3
        else UnitOfTemperature.FAHRENHEIT
    )
    entities = []
    for entity_description in SENSORS:
        if entity_description.models is not None and heater_model not in entity_description.models:
            continue
        if entity_description.device_class == SensorDeviceClass.TEMPERATURE:
            entity_description = dataclasses.replace(
                entity_description, native_unit_of_measurement=temperature_unit
            )
        entities.append(
            HcalorySensor[HcalorySensorDescription](coordinator, config, entity_description)
        )

    async_add_entities(entities)


class HcalorySensor(
    HcaloryHeaterEntity,
    SensorEntity,
    Generic[_T],
):
    SensorEntityDescription: HcalorySensorDescription[_T]
    # Mypy doesn't seem to understand that an HcalorySensorDescription is a subclass of the EntityDescription
    # that the typevar is bound to over in entity.py. Alternatively (and much more likely), I suck at
    # devlop and do not understand how to type system.
    entity_description: HcalorySensorDescription[_T]

    @property
    def native_value(self) -> StateType | date | datetime | Decimal:
        if self.coordinator.data is None:
            return None
        data = getattr(self.coordinator.data, self.entity_description.data_attribute)
        if isinstance(data, enum.Enum):
            # A value that is not part of our declared options (e.g. a heater
            # state we have not mapped yet) must never reach the state machine:
            # it raises ValueError and aborts the listener update for *every*
            # entity of this device.
            if data.name not in (self.options or ()):
                LOGGER.debug(
                    "(%s) Ignoring unmapped %s value %s",
                    self.address,
                    self.entity_description.key,
                    data.name,
                )
                return None
            return data.name
        return data
