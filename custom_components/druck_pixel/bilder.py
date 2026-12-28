"""Vorschaubild und Foto ablegen und wieder wegräumen."""

from __future__ import annotations

from contextlib import suppress
import io
from pathlib import Path
import re

from PIL import Image

from homeassistant.core import HomeAssistant

from .const import DOMAIN

KANTE = 1280
UNSERE = re.compile(r"[0-9]{10}_(druck\.jpg|modell\.png)")


class Bilder:
    """Ein Ordner im Medienverzeichnis."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        """Ordner und Adresse bestimmen."""
        orte = hass.config.media_dirs
        ort = "local" if "local" in orte or not orte else next(iter(orte))
        self._unter = f"{DOMAIN}/{entry_id[-6:].lower()}"
        self.ordner = Path(orte.get(ort) or hass.config.path("media")) / self._unter
        self._vor = f"/media/{ort}/{self._unter}/"

    def adresse(self, datei: str | None) -> str | None:
        """Für Push und Dashboard, nur mit Anmeldung erreichbar."""
        return self._vor + datei if datei else None

    def ablegen(self, roh: bytes, nr: int, modell: bool) -> str:
        """Verkleinern und sichern. Erst fertig schreiben, dann umbenennen."""
        datei = f"{nr:010d}_" + ("modell.png" if modell else "druck.jpg")
        with Image.open(io.BytesIO(roh)) as i:
            bild = i.convert("RGBA" if modell else "RGB")
        bild.thumbnail((512, 512) if modell else (KANTE, KANTE))
        self.ordner.mkdir(parents=True, exist_ok=True)
        neu = self.ordner / f".{datei}.neu"
        if modell:
            bild.save(neu, "PNG", optimize=True)
        else:
            bild.save(neu, "JPEG", quality=85)
        neu.replace(self.ordner / datei)
        return datei

    def lesen(self, datei: str) -> bytes | None:
        """Für die Bild-Entität."""
        try:
            return (self.ordner / datei).read_bytes() if UNSERE.fullmatch(datei) else None
        except OSError:
            return None

    def aufraeumen(self, behalten: set[str]) -> None:
        """Weg, was zu keinem gemerkten Druck mehr gehört."""
        with suppress(OSError):
            for p in list(self.ordner.iterdir()):
                if UNSERE.fullmatch(p.name) and p.name not in behalten:
                    p.unlink(missing_ok=True)

    def alles_weg(self) -> None:
        """Beim Löschen der Integration."""
        self.aufraeumen(set())
        for o in (self.ordner, self.ordner.parent):
            with suppress(OSError):
                o.rmdir()
