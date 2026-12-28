"""Meldungen, zum Beispiel für einen Push."""

from __future__ import annotations

from typing import Any

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import MELDUNGEN
from .entity import DruckEntity
from .zentrale import DruckEntry


async def async_setup_entry(hass: HomeAssistant, entry: DruckEntry, hinzu: AddConfigEntryEntitiesCallback) -> None:
    """Anlegen."""
    hinzu([Meldung(entry.runtime_data, "meldung")])


class Meldung(DruckEntity, EventEntity):
    """Gestartet, fertig, abgebrochen, reicht nicht, knapp."""

    plattform = "event"
    _attr_icon = "mdi:printer-3d"
    _attr_event_types = MELDUNGEN

    @callback
    def _los(self, art: str | None, daten: dict[str, Any]) -> None:
        if art is not None:
            self._trigger_event(art, daten)
            self.async_write_ha_state()
