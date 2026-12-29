"""Druck Pixel: was jeder 3D-Druck gekostet hat, mit Foto und Verlauf."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .bilder import Bilder
from .zentrale import DruckEntry, Zentrale, ablage

PLATFORMS = [Platform.EVENT, Platform.IMAGE, Platform.NUMBER, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: DruckEntry) -> bool:
    """Einrichten."""
    z = Zentrale(hass, entry)
    await z.laden()
    entry.runtime_data = z
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    z.starten()
    entry.async_on_unload(entry.add_update_listener(_neu_laden))
    return True


async def _neu_laden(hass: HomeAssistant, entry: DruckEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: DruckEntry) -> bool:
    """Abmelden."""
    if ok := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        await entry.runtime_data.sichern()
    return ok


async def async_remove_entry(hass: HomeAssistant, entry: DruckEntry) -> None:
    """Beim Löschen auch Buch und Bilder entfernen."""
    await hass.async_add_executor_job(Bilder(hass, entry.entry_id).alles_weg)
    await ablage(hass, entry.entry_id).async_remove()
