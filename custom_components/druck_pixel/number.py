"""Rest auf Rollen ohne Chip. Einmal eintragen, danach zieht jeder Druck ab."""

from __future__ import annotations

from typing import Any

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.const import EntityCategory, UnitOfMass
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import const as c
from .entity import DruckEntity
from .zentrale import DruckEntry, Zentrale, fach_name


async def async_setup_entry(hass: HomeAssistant, entry: DruckEntry, hinzu: AddConfigEntryEntitiesCallback) -> None:
    """Je Fach eine."""
    hinzu(Rest(entry.runtime_data, e, nr) for nr, e in enumerate(entry.data.get(c.CONF_FAECHER, []), 1))


class Rest(DruckEntity, NumberEntity):
    """Nur verfügbar, solange im Fach eine Rolle ohne Chip steckt."""

    plattform = "number"
    _attr_icon = "mdi:printer-3d-nozzle-alert"
    _attr_device_class = NumberDeviceClass.WEIGHT
    _attr_native_unit_of_measurement = UnitOfMass.GRAMS
    _attr_native_min_value, _attr_native_max_value, _attr_native_step = 0, 10000, 1
    _attr_mode = NumberMode.BOX
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, z: Zentrale, fach: str, nr: int) -> None:
        """Kennung vom Fach, damit eine andere Reihenfolge nichts vertauscht."""
        super().__init__(z, f"rest_{nr}")
        self._fach = fach
        self._attr_translation_key = "rest"
        self._attr_translation_placeholders = {"fach": fach_name(z.hass, fach) or str(nr)}
        self._attr_unique_id = f"{z.entry.entry_id}_rest_{fach}"

    @property
    def available(self) -> bool:
        """Rollen mit Chip misst das AMS selbst."""
        return self.z.ohne_chip(self._fach) is not None

    @property
    def native_value(self) -> float | None:
        """Gramm, unbekannt bis zum ersten Eintragen."""
        return da[1]["rest"] if (da := self.z.ohne_chip(self._fach)) else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Welche Rolle das ist."""
        if (da := self.z.ohne_chip(self._fach)) is None:
            return None
        return {"fach": da[0], **{k: da[1][k] for k in ("typ", "name", "farbe", "farbname")}}

    async def async_set_native_value(self, value: float) -> None:
        """Neue Rolle oder nachgewogen."""
        self.z.rest_setzen(self._fach, value)
