"""Sensor platform for the Renpho Smart Scale integration."""

from __future__ import annotations

import logging

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, UnitOfMass
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import ATTR_UNASSIGNED, CONF_USERS, DOMAIN, SIGNAL_MEASUREMENT

_LOGGER = logging.getLogger(__name__)

_METRIC_FIELDS = {
    "weight": ("weight_kg", "Gewicht", UnitOfMass.KILOGRAMS, SensorDeviceClass.WEIGHT),
    "bmi": ("bmi", "BMI", None, None),
    "body_fat": ("body_fat_pct", "Körperfett", PERCENTAGE, None),
    "fat_mass": ("fat_mass_kg", "Fettmasse", UnitOfMass.KILOGRAMS, None),
    "lean_mass": ("lean_mass_kg", "Magermasse", UnitOfMass.KILOGRAMS, None),
    "body_water": ("body_water_pct", "Körperwasser", PERCENTAGE, None),
    "muscle_mass": ("muscle_mass_kg", "Muskelmasse", UnitOfMass.KILOGRAMS, None),
    "bone_mass": ("bone_mass_kg", "Knochenmasse", UnitOfMass.KILOGRAMS, None),
    "protein": ("protein_pct", "Protein", PERCENTAGE, None),
    "visceral_fat": ("visceral_fat_level", "Viszerales Fett", None, None),
    "bmr": ("bmr_kcal", "Grundumsatz (BMR)", "kcal", SensorDeviceClass.ENERGY),
    "impedance": ("impedance", "Impedanz", "Ω", None),
}


class RenphoScaleSensor(SensorEntity):
    """A per-user body metric sensor."""

    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_has_entity_name = True

    def __init__(
        self,
        entry: ConfigEntry,
        runtime,
        user_name: str,
        metric_key: str,
        field: str,
        friendly: str,
        unit: str | None,
        device_class: str | None,
    ) -> None:
        self._entry = entry
        self._runtime = runtime
        self._user = user_name
        self._field = field
        self._attr_name = f"{user_name} {friendly}"
        self._attr_native_unit_of_measurement = unit
        self._attr_device_class = device_class
        self._attr_unique_id = (
            f"{entry.entry_id}_{user_name}_{metric_key}".lower().replace(" ", "_")
        )
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="Renpho",
            model="Bluetooth Smart Scale",
        )
        self._async_update()

    @callback
    def _async_update(self) -> None:
        data = self._runtime.last_measurement.get(self._user) or {}
        value = data.get(self._field)
        if value is not None:
            self._attr_native_value = value
            self._attr_extra_state_attributes = {"user": self._user}
        else:
            self._attr_native_value = None

    @callback
    def _handle_measurement(self) -> None:
        self._async_update()
        self.async_write_ha_state()

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                f"{SIGNAL_MEASUREMENT}_{self._entry.entry_id}",
                self._handle_measurement,
            )
        )


class RenphoUnassignedSensor(SensorEntity):
    """Shows the weight of measurements that could not be assigned."""

    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_name = "Nicht zugeordnete Messung"
    _attr_native_unit_of_measurement = UnitOfMass.KILOGRAMS
    _attr_device_class = SensorDeviceClass.WEIGHT

    def __init__(self, entry, runtime) -> None:
        self._entry = entry
        self._runtime = runtime
        self._attr_unique_id = f"{entry.entry_id}_unassigned"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="Renpho",
            model="Bluetooth Smart Scale",
        )
        self._async_update()

    @callback
    def _async_update(self) -> None:
        un = self._runtime.unassigned
        self._attr_native_value = un["weight_kg"] if un else None

    @callback
    def _handle_measurement(self) -> None:
        self._async_update()
        self.async_write_ha_state()

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                f"{SIGNAL_MEASUREMENT}_{self._entry.entry_id}",
                self._handle_measurement,
            )
        )


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    runtime = hass.data[DOMAIN][entry.entry_id]
    users = entry.options.get(CONF_USERS, entry.data.get(CONF_USERS, []))

    entities: list[SensorEntity] = []
    for user in users:
        user_name = user["name"]
        for metric_key, (field, friendly, unit, device_class) in _METRIC_FIELDS.items():
            entities.append(
                RenphoScaleSensor(
                    entry, runtime, user_name, metric_key,
                    field, friendly, unit, device_class,
                )
            )
    entities.append(RenphoUnassignedSensor(entry, runtime))
    async_add_entities(entities)
