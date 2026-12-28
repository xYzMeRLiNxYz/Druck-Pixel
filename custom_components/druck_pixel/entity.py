"""Gemeinsames aller Entitäten."""

from __future__ import annotations

from typing import Any

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.util import slugify

from .const import DOMAIN, NAME
from .zentrale import Zentrale


class DruckEntity(Entity):
    """Hängt an einem Drucker."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    plattform: str

    def __init__(self, z: Zentrale, schluessel: str) -> None:
        """Name und Kennung."""
        self.z = z
        self.entity_id = f"{self.plattform}.druck_{slugify(z.entry.title)}_{schluessel}"
        self._attr_translation_key = schluessel
        self._attr_unique_id = f"{z.entry.entry_id}_{schluessel}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, z.entry.entry_id)}, name=f"Drucke {z.entry.title}", manufacturer=NAME, model="Druckbuch")

    async def async_added_to_hass(self) -> None:
        """Zuhören."""
        await super().async_added_to_hass()
        self.async_on_remove(self.z.zuhoeren(self._los))

    @callback
    def _los(self, art: str | None, daten: dict[str, Any]) -> None:
        if art is None:
            self.async_write_ha_state()
