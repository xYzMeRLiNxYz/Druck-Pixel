"""Kosten, Filament und Verlauf."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass as Klasse, SensorEntity, SensorEntityDescription, SensorStateClass as Art
from homeassistant.const import UnitOfMass, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import DruckEntity
from .zentrale import DruckEntry, Zentrale


def _letzter(z: Zentrale) -> dict[str, Any] | None:
    return z.buch.laeufe[-1] if z.buch.laeufe else None


def _aktuell(z: Zentrale) -> dict[str, Any]:
    """Was der laufende Druck bis jetzt kostet."""
    if (x := z.druck) is None:
        return {"laeuft": False}
    return {
        "laeuft": True, "name": x.name, "gramm": round(x.gramm, 1), "filament_eur": round(x.filament_eur(), 2), "kwh": round(x.kwh, 3),
        "strom_eur": round(x.strom, 2), "faecher": x.faecher,
    }


@dataclass(frozen=True, kw_only=True)
class Beschreibung(SensorEntityDescription):
    """Ein Sensor und woher sein Wert kommt."""

    wert: Callable[[Zentrale], Any]
    mehr: Callable[[Zentrale], dict[str, Any]] | None = None


SENSOREN = [
    Beschreibung(
        key="letzter", icon="mdi:printer-3d", wert=lambda z: ((x["name"] or "Ohne Namen")[:255] if (x := _letzter(z)) else None),
        mehr=lambda z: (z.zeigen(x) if (x := _letzter(z)) else {}) | {"verlauf": [z.zeigen(x) for x in reversed(z.buch.laeufe[-30:])]},
    ),
    Beschreibung(
        key="kosten", device_class=Klasse.MONETARY, icon="mdi:cash", suggested_display_precision=2,
        wert=lambda z: round(z.druck.kosten() if z.druck else x["eur"], 3) if z.druck or (x := _letzter(z)) else None, mehr=_aktuell,
    ),
    Beschreibung(
        key="filament", device_class=Klasse.WEIGHT, native_unit_of_measurement=UnitOfMass.GRAMS, icon="mdi:printer-3d-nozzle", suggested_display_precision=0,
        wert=lambda z: round(z.druck.gramm if z.druck else x["g"], 1) if z.druck or (x := _letzter(z)) else None,
        mehr=lambda z: {"faecher": [{"fach": k, **v} for k, v in z.faecher().items()]},
    ),
    Beschreibung(
        key="monat_drucke", icon="mdi:counter", wert=lambda z: int(z.monat()["n"]),
        mehr=lambda z: {"monate": [
            {"monat": m, "drucke": x["n"], "minuten": x["min"], "gramm": round(x["g"]), "kwh": round(x["kwh"], 2), "eur": round(x["eur"], 2)}
            for m, x in sorted(z.buch.monate.items(), reverse=True)[:13]
        ]},
    ),
    Beschreibung(key="monat_kosten", device_class=Klasse.MONETARY, icon="mdi:calendar-month", suggested_display_precision=2, wert=lambda z: round(z.monat()["eur"], 3)),
    Beschreibung(
        key="gesamt_kosten", device_class=Klasse.MONETARY, state_class=Art.TOTAL, icon="mdi:sigma", suggested_display_precision=2,
        wert=lambda z: round(z.buch.gesamt["eur"], 3), mehr=lambda z: {"drucke": z.buch.gesamt["n"]},
    ),
    Beschreibung(
        key="gesamt_filament", device_class=Klasse.WEIGHT, state_class=Art.TOTAL_INCREASING, native_unit_of_measurement=UnitOfMass.GRAMS,
        icon="mdi:weight-gram", suggested_display_precision=0, wert=lambda z: round(z.buch.gesamt["g"], 1),
    ),
    Beschreibung(
        key="gesamt_zeit", device_class=Klasse.DURATION, state_class=Art.TOTAL_INCREASING, native_unit_of_measurement=UnitOfTime.HOURS,
        icon="mdi:timer-outline", suggested_display_precision=1, wert=lambda z: round(z.buch.gesamt["min"] / 60, 2),
    ),
]


async def async_setup_entry(hass: HomeAssistant, entry: DruckEntry, hinzu: AddConfigEntryEntitiesCallback) -> None:
    """Anlegen."""
    hinzu([Sensor(entry.runtime_data, b) for b in SENSOREN])


class Sensor(DruckEntity, SensorEntity):
    """Einer für alle."""

    plattform = "sensor"
    entity_description: Beschreibung
    _unrecorded_attributes = frozenset({"verlauf", "monate", "faecher"})

    def __init__(self, z: Zentrale, b: Beschreibung) -> None:
        """Beschreibung merken."""
        super().__init__(z, b.key)
        self.entity_description = b
        if b.device_class is Klasse.MONETARY:
            self._attr_native_unit_of_measurement = z.hass.config.currency

    @property
    def native_value(self) -> Any:
        """Der Wert."""
        return self.entity_description.wert(self.z)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Einzelheiten."""
        return self.entity_description.mehr(self.z) if self.entity_description.mehr else None
