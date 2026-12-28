"""Foto vom letzten Druck."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.image import ImageEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import CONF_KAMERA, CONF_TITELBILD
from .entity import DruckEntity
from .zentrale import DruckEntry, Zentrale


async def async_setup_entry(hass: HomeAssistant, entry: DruckEntry, hinzu: AddConfigEntryEntitiesCallback) -> None:
    """Nur, wenn es Bilder gibt."""
    if entry.data.get(CONF_KAMERA) or entry.data.get(CONF_TITELBILD):
        hinzu([Bild(hass, entry.runtime_data)])


class Bild(DruckEntity, ImageEntity):
    """Foto der Kamera, sonst das Bild vom Modell."""

    plattform = "image"

    def __init__(self, hass: HomeAssistant, z: Zentrale) -> None:
        """Beide Vorfahren einrichten."""
        ImageEntity.__init__(self, hass)
        DruckEntity.__init__(self, z, "foto")

    def _letztes(self) -> dict[str, Any] | None:
        return next((x for x in reversed(self.z.buch.laeufe) if x["foto"] or x["bild"]), None)

    @property
    def content_type(self) -> str:
        """JPEG von der Kamera, PNG vom Modell."""
        return "image/jpeg" if (x := self._letztes()) is None or x["foto"] else "image/png"

    @property
    def image_last_updated(self) -> datetime | None:
        """Wann der Druck fertig war."""
        return dt_util.utc_from_timestamp(x["bis"]) if (x := self._letztes()) else None

    async def async_image(self) -> bytes | None:
        """Aus dem Ordner."""
        return await self.hass.async_add_executor_job(self.z.bilder.lesen, x["foto"] or x["bild"]) if (x := self._letztes()) else None
