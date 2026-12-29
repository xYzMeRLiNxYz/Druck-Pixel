"""Rechnet einen Druck zusammen. Ohne Home Assistant, damit es sich leicht prüfen lässt."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import re
from typing import Any

AUFHEBEN = 300
_FACH = re.compile(r"(AMS|External Spool|A\d|N\d).*")


def gewichte(attribute: dict[str, Any]) -> dict[str, float]:
    """Gramm je Fach, wie die Bambu-Integration sie am Gewicht mitliefert: „AMS 1 Tray 2“: 12.3."""
    raus = {}
    for k, v in attribute.items():
        if _FACH.fullmatch(k) and isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0:
            raus[k] = float(v)
    return raus


def preis_fuer(texte: str, preise: dict[str, float], standard: float) -> float:
    """Der genaueste passende Preis je Kilo: „ASA“ schlägt den Standard, „SUNLU PLA“ schlägt „PLA“."""
    klein = f" {texte.casefold()} "
    passend = [(len(k), v) for k, v in preise.items() if all(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", klein) for w in k.casefold().split())]
    return max(passend)[1] if passend else standard


@dataclass
class Druck:
    """Ein laufender Druck."""

    von: float
    name: str | None = None
    lief: bool = False
    anteil: float | None = None  # 0 bis 1
    gramm: float = 0.0
    faecher: list[dict[str, Any]] = field(default_factory=list)
    kwh: float = 0.0
    strom: float = 0.0
    zaehler: float | None = None
    weg_seit: float | None = None
    gewarnt: bool = False
    bild: str | None = None

    def energie(self, stand: float, preis: float) -> None:
        """Neuer Zählerstand. Ein kleinerer heißt: Zähler wurde zurückgesetzt."""
        if self.zaehler is not None:
            d = stand - self.zaehler if stand >= self.zaehler else stand
            self.kwh += d
            self.strom += d * preis
        self.zaehler = stand

    def filament(self, gramm: float, je_fach: dict[str, float], infos: dict[str, dict[str, Any]], preise: dict[str, float], standard: float) -> None:
        """Gewicht des ganzen Drucks, wenn möglich aufgeteilt."""
        self.gramm = gramm
        self.faecher = []
        for fach, g in je_fach.items():
            i = infos.get(fach, {})
            kg = preis_fuer(f"{i.get('typ') or ''} {i.get('name') or ''}", preise, standard)
            self.faecher.append({"fach": fach, "g": round(g, 2), "eur_kg": kg, **i})
        # Bei gemischten Drucken fehlt manchmal ein Fach, etwa die externe Spule. Auch das kostet.
        if (offen := gramm - sum(je_fach.values())) > (0.1 if self.faecher else 0):
            self.faecher.append({"fach": None, "g": round(offen, 2), "eur_kg": standard})

    def filament_eur(self, anteil: float = 1.0) -> float:
        """Was das Filament kostet."""
        return sum(f["g"] * f["eur_kg"] for f in self.faecher) / 1000 * anteil

    def kosten(self) -> float:
        """Filament für den ganzen Druck und der Strom bis jetzt."""
        return self.filament_eur() + self.strom

    def schluss(self, bis: float, ok: bool) -> dict[str, Any]:
        """Als fertiger Eintrag. Bei Abbruch zählt nur, was bis dahin gedruckt war."""
        teil = 1.0 if ok or self.anteil is None else self.anteil
        eur = self.filament_eur(teil)
        return {
            "von": round(self.von), "bis": round(max(bis, self.von)), "min": round(max(0.0, bis - self.von) / 60), "name": self.name, "ok": ok,
            "g": round(self.gramm * teil, 1), "filament": round(eur, 4), "kwh": round(self.kwh, 4), "strom": round(self.strom, 4),
            "eur": round(eur + self.strom, 4), "geschaetzt": not ok and self.gramm > 0,
            "faecher": [{k: v for k, v in f.items() if k not in ("rest", "chip")} | {"g": round(f["g"] * teil, 1)} for f in self.faecher], "bild": self.bild, "foto": None,
        }

    def speichern(self) -> dict[str, Any]:
        """Für die Ablage."""
        return asdict(self)


@dataclass
class Buch:
    """Alle Drucke."""

    laeufe: list[dict[str, Any]] = field(default_factory=list)
    monate: dict[str, dict[str, float]] = field(default_factory=dict)
    gesamt: dict[str, float] = field(default_factory=lambda: {"n": 0, "min": 0, "g": 0.0, "kwh": 0.0, "eur": 0.0})

    def dazu(self, x: dict[str, Any], monat: str) -> None:
        """Einen Druck eintragen."""
        self.laeufe = [*self.laeufe, x][-AUFHEBEN:]
        for m in (self.gesamt, self.monate.setdefault(monat, {"n": 0, "min": 0, "g": 0.0, "kwh": 0.0, "eur": 0.0})):
            m["n"] += 1
            for k in ("min", "g", "kwh", "eur"):
                m[k] = round(m[k] + x[k], 4)
        for alt in sorted(self.monate)[:-36]:
            del self.monate[alt]
