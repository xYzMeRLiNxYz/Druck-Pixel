"""Diagnose zum Herunterladen. Ohne Namen der Drucke und ohne Bilder."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from . import const as c
from .zentrale import DruckEntry, fach_name


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: DruckEntry) -> dict[str, Any]:
    """Alles, was man zur Fehlersuche braucht."""
    d = {k: v for k, v in entry.data.items() if k != c.CONF_DRUCKER}
    raus: dict[str, Any] = {"zeit": dt_util.now().isoformat(), "einstellungen": d, "preise": [dict(s.data) for s in entry.subentries.values()]}
    if (z := getattr(entry, "runtime_data", None)) is None:
        return raus | {"hinweis": "Die Integration ist gerade nicht geladen."}
    werte = [v for k, v in entry.data.items() if k in (c.CONF_STATUS, c.CONF_GEWICHT, c.CONF_FORTSCHRITT, c.CONF_ENERGIE, c.CONF_STROMPREIS) and v]
    ohne = lambda x: {k: v for k, v in x.items() if k not in ("name", "bild", "foto")}
    return raus | {
        "sensoren": {e: s.state if (s := hass.states.get(e)) else None for e in werte},
        "faecher": {e: fach_name(hass, e) for e in entry.data.get(c.CONF_FAECHER, [])},
        "rollen": z.rollen, "laufend": ohne(z.druck.speichern()) if z.druck else None, "monate": z.buch.monate, "gesamt": z.buch.gesamt,
        "letzte": [ohne(x) for x in z.buch.laeufe[-10:]],
    }
