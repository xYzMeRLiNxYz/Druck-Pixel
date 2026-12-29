"""Hört dem Drucker zu und führt Buch."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
import logging
from math import isfinite
import re
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, State, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.event import async_call_later, async_track_state_change_event
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import const as c
from .bilder import Bilder
from .rechnen import Buch, Druck, gewichte

_LOGGER = logging.getLogger(__name__)
KWH = {"kWh": 1, "Wh": 0.001, "MWh": 1000}
MIT_BILD = 60
REST_NACH = 300
MAX_ROLLEN = 60

type DruckEntry = ConfigEntry[Zentrale]


def ablage(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    """Wo das Buch liegt."""
    return Store(hass, 1, f"{c.DOMAIN}.{entry_id}", private=True)


def zahl(s: State | None, einheiten: dict[str, float] | None = None) -> float | None:
    """Zustand als Zahl, None wenn gerade nichts da ist."""
    try:
        wert = float(s.state)  # type: ignore[union-attr]
    except (AttributeError, ValueError):
        return None
    return wert * (einheiten or {}).get(s.attributes.get("unit_of_measurement"), 1) if isfinite(wert) else None  # type: ignore[union-attr]


def fach_name(hass: HomeAssistant, entity_id: str) -> str | None:
    """Wie die Bambu-Integration dieses Fach am Gewicht nennt."""
    s = hass.states.get(entity_id)
    slot = s.attributes.get("slot") if s else None
    e = er.async_get(hass).async_get(entity_id)
    g = dr.async_get(hass).async_get(e.device_id) if e and e.device_id else None
    m = re.search(r"AMS[ _](\d+)$", (g.name if g else None) or "") or re.search(r"ams_(\d+)_", entity_id)
    if slot is None and (n := re.search(r"_(\d+)$", entity_id)):
        slot = int(n[1])
    if m is None or slot is None:
        return None
    nr = int(m[1])
    return f"AMS HT {nr - 127}" if nr >= 128 else f"AMS {nr} Tray {slot}"


def merker(fach: str, i: dict[str, Any]) -> str:
    """Woran eine schon gemeldete knappe Rolle erkannt wird."""
    return f"{fach}|{i['name']}|{i['farbe']}"


def rolle(fach: str, i: dict[str, Any]) -> str:
    """Eine Rolle ohne Chip hat keine Nummer. Fach, Material, Name und Farbe müssen reichen."""
    return f"{fach}|{i.get('typ')}|{i.get('name')}|{i.get('farbe')}"


class Zentrale:
    """Eine je Drucker."""

    def __init__(self, hass: HomeAssistant, entry: DruckEntry) -> None:
        """Einstellungen lesen."""
        self.hass, self.entry = hass, entry
        self.d = dict(entry.data)
        self.preise = {s.data[c.CONF_PASST]: s.data[c.CONF_EUR_KG] for s in entry.subentries.values()}
        self.bilder = Bilder(hass, entry.entry_id)
        self.buch = Buch()
        self.druck: Druck | None = None
        self.knapp: list[str] = []
        self.rollen: dict[str, float] = {}  # selbst gezählter Rest von Rollen ohne Chip
        self.strompreis = 0.0
        self._ablage = ablage(hass, entry.entry_id)
        self._hoerer: list[Callable[[str | None, dict[str, Any]], None]] = []

    # ---- Leben

    async def laden(self) -> None:
        """Alten Stand holen."""
        if alt := await self._ablage.async_load():
            self.buch = Buch(**alt["buch"])
            self.knapp, self.rollen = alt["knapp"], alt.get("rollen", {})
            self.druck = Druck(**alt["druck"]) if alt["druck"] else None

    @callback
    def starten(self) -> None:
        """Zuhören, sobald die Entitäten da sind."""
        d = self.d
        alle = {d[c.CONF_STATUS], *(d.get(k) for k in (c.CONF_GEWICHT, c.CONF_TITEL, c.CONF_FORTSCHRITT, c.CONF_ENERGIE, c.CONF_STROMPREIS))} - {None}
        self.entry.async_on_unload(async_track_state_change_event(self.hass, list(alle), self._neu))
        if d.get(c.CONF_FAECHER):
            self.entry.async_on_unload(async_track_state_change_event(self.hass, d[c.CONF_FAECHER], self._fach_neu))
            self._umziehen()
        self._tarif()
        if self.druck and (e := self._zaehler()) is not None:
            self.druck.energie(e, self.strompreis)
        self._status(self._lies(c.CONF_STATUS), erster=True)

    def _stand(self) -> dict[str, Any]:
        b = self.buch
        return {
            "buch": {"laeufe": b.laeufe, "monate": b.monate, "gesamt": b.gesamt}, "knapp": self.knapp, "rollen": self.rollen,
            "druck": self.druck.speichern() if self.druck else None,
        }

    async def sichern(self) -> None:
        """Sofort ablegen."""
        await self._ablage.async_save(self._stand())

    # ---- Werte

    def _lies(self, was: str) -> State | None:
        return self.hass.states.get(e) if (e := self.d.get(was)) else None

    def _zaehler(self) -> float | None:
        return zahl(self._lies(c.CONF_ENERGIE), KWH)

    def _tarif(self) -> None:
        """Strompreis in Euro. Fehlt er kurz, gilt der letzte weiter."""
        s = self._lies(c.CONF_STROMPREIS)
        if (p := zahl(s)) is not None:
            self.strompreis = p / 100 if str(s.attributes.get("unit_of_measurement", "")).lower().startswith(("ct", "cent", "¢")) else p  # type: ignore[union-attr]

    def faecher(self) -> dict[str, dict[str, Any]]:
        """Was gerade in den Fächern steckt. „rest“ nur, wenn das AMS es wirklich messen kann."""
        raus = {}
        for e in self.d.get(c.CONF_FAECHER, []):
            s, name = self.hass.states.get(e), fach_name(self.hass, e)
            if s is None or name is None or s.state in c.WEG or s.attributes.get("empty"):
                continue
            a = s.attributes
            echt = bool(str(a.get("tag_uid") or "").strip("0")) and a.get("remain_enabled") is not False
            rest = a.get("remaining_weight_g")
            if rest is None and isinstance(a.get("remain"), (int, float)) and a["remain"] >= 0:
                try:
                    rest = float(a.get("tray_weight") or 0) * a["remain"] / 100 or None
                except ValueError:
                    rest = None
            raus[name] = {
                "typ": a.get("type"), "name": a.get("name") or s.state, "farbe": str(a.get("color") or "")[:7] or None, "farbname": a.get("color_name"),
                "rest": round(rest) if echt and isinstance(rest, (int, float)) else None, "chip": echt,
            }
            if not echt and (g := self.rollen.get(rolle(name, raus[name]))) is not None:
                raus[name]["rest"] = round(g)
        return raus

    # ---- Rollen ohne Chip

    def ohne_chip(self, entity_id: str) -> tuple[str, dict[str, Any]] | None:
        """Fach und Rolle, wenn dort gerade eine Rolle steckt, die das AMS nicht messen kann."""
        name = fach_name(self.hass, entity_id)
        i = self.faecher().get(name) if name else None
        return (name, i) if name and i and not i["chip"] else None

    @callback
    def rest_setzen(self, entity_id: str, gramm: float) -> None:
        """So viel ist jetzt auf der Rolle in diesem Fach."""
        if (da := self.ohne_chip(entity_id)) is None:
            return
        k = rolle(*da)
        self.rollen.pop(k, None)
        self.rollen = dict([*self.rollen.items(), (k, float(gramm))][-MAX_ROLLEN:])
        if gramm > self.d[c.CONF_KNAPP]:
            self.knapp = [x for x in self.knapp if x != merker(*da)]
        self._wiegen()  # läuft gerade ein Druck, lässt sich jetzt sagen, ob es reicht
        self._ablage.async_delay_save(self._stand, 1)
        self._bescheid()

    @callback
    def _fach_neu(self, _: Event[EventStateChangedData]) -> None:
        self._umziehen()
        self._bescheid()

    @callback
    def _umziehen(self) -> None:
        """Eine Rolle nimmt ihren Rest mit in ein anderes Fach, aber nur, wenn sie im alten sicher nicht mehr steckt."""
        da = self.faecher()
        leer = {fach_name(self.hass, e) for e in self.d.get(c.CONF_FAECHER, []) if (s := self.hass.states.get(e)) and s.state not in c.WEG and s.attributes.get("empty")}
        for fach, i in da.items():
            k = rolle(fach, i)
            if i["chip"] or k in self.rollen:
                continue
            for alt in reversed(self.rollen):
                war, art = alt.split("|", 1)
                if art == k.split("|", 1)[1] and (war in leer or (war in da and rolle(war, da[war]) != alt)):
                    self.rollen[k] = self.rollen.pop(alt)
                    self._ablage.async_delay_save(self._stand, 1)
                    break

    def _abziehen(self, lauf: dict[str, Any]) -> None:
        for f in lauf["faecher"]:
            if f["fach"] and (k := rolle(f["fach"], f)) in self.rollen:
                self.rollen[k] = max(0.0, round(self.rollen[k] - f["g"], 1))

    # ---- Ablauf

    @callback
    def _neu(self, ereignis: Event[EventStateChangedData]) -> None:
        e, s = ereignis.data["entity_id"], ereignis.data["new_state"]
        d, x = self.d, self.druck
        if e == d.get(c.CONF_STROMPREIS):
            if x and (z := self._zaehler()) is not None:
                x.energie(z, self.strompreis)
            self._tarif()
        if e == d.get(c.CONF_ENERGIE) and x and (z := zahl(s, KWH)) is not None:
            x.energie(z, self.strompreis)
        if e == d.get(c.CONF_TITEL) and x and not x.weg_seit and s and s.state not in c.WEG and s.state:
            x.name = s.state
        if e == d.get(c.CONF_FORTSCHRITT) and x and (f := zahl(s)) is not None and self._druckt():
            x.anteil = min(max(f / 100, 0.0), 1.0)
        if e == d.get(c.CONF_GEWICHT) and x:
            self._wiegen()
        if e == d[c.CONF_STATUS]:
            self._status(s)
        elif x:
            self._ablage.async_delay_save(self._stand, 60)
        self._bescheid()

    def _druckt(self) -> bool:
        s = self._lies(c.CONF_STATUS)
        return bool(s and s.state in c.LAEUFT)

    @callback
    def _status(self, s: State | None, erster: bool = False) -> None:
        jetzt = dt_util.utcnow().timestamp()
        zustand = s.state if s else "unavailable"
        x = self.druck
        if zustand in c.WEG:
            if x and x.weg_seit is None:
                x.weg_seit = jetzt
                self._ablage.async_delay_save(self._stand, 1)
            return
        if x and zustand in c.LAEUFT:
            titel = self._lies(c.CONF_TITEL)
            if x.weg_seit and titel and titel.state not in c.WEG and x.name and titel.state and titel.state != x.name:
                self._ende(x.weg_seit, False, wiegen=False)  # in der Zwischenzeit läuft schon ein anderer
                x = None
            else:
                x.weg_seit = None
                x.lief = x.lief or zustand in ("running", "pause")
        if x is None and (zustand in c.BEGINN or (erster and zustand == "pause")):
            self._anfang(jetzt, zustand)
        elif x and zustand not in c.LAEUFT:
            self._ende(x.weg_seit or jetzt, zustand == "finish")
        self._ablage.async_delay_save(self._stand, 1)

    @callback
    def _anfang(self, jetzt: float, zustand: str) -> None:
        self.druck = x = Druck(von=jetzt, lief=zustand != "prepare", zaehler=self._zaehler())
        if (t := self._lies(c.CONF_TITEL)) and t.state not in c.WEG and t.state:
            x.name = t.state
        # Der Fortschritt steht am Anfang oft schon auf 0 und ändert sich dann nicht. Bei 100 stammt er noch vom letzten Druck.
        if (f := zahl(self._lies(c.CONF_FORTSCHRITT))) is not None:
            x.anteil = f / 100 if zustand != "prepare" and 0 <= f < 100 else 0.0
        self._melden(c.GESTARTET, {"name": x.name})

    @callback
    def _wiegen(self) -> None:
        """Gewicht und Fächer übernehmen, sobald der Drucker sie kennt. Null heißt nur: noch nicht."""
        x, s = self.druck, self._lies(c.CONF_GEWICHT)
        if x is None or not (g := zahl(s, {"kg": 1000})):
            return
        infos = self.faecher()
        x.filament(g, gewichte(dict(s.attributes)), infos, self.preise, self.d[c.CONF_KG])  # type: ignore[union-attr]
        knapp = [
            {"fach": f["fach"], "name": f.get("name"), "braucht": round(f["g"]), "rest": f["rest"]}
            for f in x.faecher if f.get("rest") is not None and f["g"] > f["rest"]
        ]
        if knapp and not x.gewarnt:
            x.gewarnt = True
            self._melden(c.REICHT_NICHT, {"name": x.name, "faecher": knapp})

    @callback
    def _ende(self, bis: float, ok: bool, wiegen: bool = True) -> None:
        x = self.druck
        if x is None:
            return
        if (z := self._zaehler()) is not None:
            x.energie(z, self.strompreis)
        if wiegen:
            self._wiegen()
        self.druck = None
        if not x.lief:
            return  # nur vorbereitet, nie gedruckt
        lauf = x.schluss(bis, ok)
        self._abziehen(lauf)
        self.buch.dazu(lauf, dt_util.as_local(dt_util.utc_from_timestamp(bis)).strftime("%Y-%m"))
        self.entry.async_create_task(self.hass, self._abschluss(lauf), "Druck Pixel Foto")

    async def _abschluss(self, lauf: dict[str, Any]) -> None:
        """Fotos holen, dann melden. Ohne Bild geht es genauso."""
        lauf["bild"] = await self._holen(c.CONF_TITELBILD, lauf["von"], True)
        lauf["foto"] = await self._holen(c.CONF_KAMERA, lauf["von"], False)
        for alt in self.buch.laeufe[:-MIT_BILD]:
            alt["bild"] = alt["foto"] = None
        behalten = {x[k] for x in self.buch.laeufe for k in ("bild", "foto") if x[k]}
        await self.hass.async_add_executor_job(self.bilder.aufraeumen, behalten)
        await self.sichern()
        self._melden(c.FERTIG if lauf["ok"] else c.ABGEBROCHEN, self.zeigen(lauf))

        @callback
        def spaeter(_: datetime) -> None:
            self._reste(lauf)

        self.entry.async_on_unload(async_call_later(self.hass, REST_NACH, spaeter))

    async def _holen(self, was: str, nr: int, modell: bool) -> str | None:
        if not (e := self.d.get(was)):
            return None
        try:
            if modell:
                from homeassistant.components import image  # nur bei Bedarf

                roh = (await image.async_get_image(self.hass, e, timeout=15)).content
            else:
                from homeassistant.components import camera

                roh = (await camera.async_get_image(self.hass, e, timeout=20)).content
            return await self.hass.async_add_executor_job(self.bilder.ablegen, roh, nr, modell)
        except (HomeAssistantError, TimeoutError, OSError, ValueError) as err:
            _LOGGER.info("Kein Bild von %s: %s", e, type(err).__name__)
            return None

    @callback
    def _reste(self, lauf: dict[str, Any]) -> None:
        """Etwas später nachsehen, dann hat das AMS den neuen Rest gemeldet. Je Rolle nur einmal melden."""
        benutzt, wenig = {f["fach"] for f in lauf["faecher"]}, []
        jetzt_da = self.faecher()
        for fach, i in jetzt_da.items():
            k = merker(fach, i)
            if i["rest"] is None:
                continue
            if i["rest"] > self.d[c.CONF_KNAPP]:
                self.knapp = [x for x in self.knapp if x != k]
            elif fach in benutzt and k not in self.knapp:
                self.knapp.append(k)
                wenig.append({"fach": fach, **{n: i[n] for n in ("typ", "name", "farbe", "farbname", "rest")}})
        self._ablage.async_delay_save(self._stand, 1)
        for w in wenig:
            self._melden(c.IST_KNAPP, w)

    # ---- Auskunft

    def zeigen(self, x: dict[str, Any]) -> dict[str, Any]:
        """Ein Druck für Attribute und Meldungen."""
        zeit = lambda t: dt_util.as_local(dt_util.utc_from_timestamp(t)).isoformat()
        return {
            "name": x["name"], "von": zeit(x["von"]), "bis": zeit(x["bis"]), "minuten": x["min"], "gelungen": x["ok"], "gramm": x["g"],
            "filament_eur": round(x["filament"], 2), "kwh": round(x["kwh"], 3), "strom_eur": round(x["strom"], 2), "eur": round(x["eur"], 2),
            "geschaetzt": x["geschaetzt"], "faecher": x["faecher"], "bild": self.bilder.adresse(x["bild"]), "foto": self.bilder.adresse(x["foto"]),
        }

    def monat(self) -> dict[str, float]:
        """Summen des laufenden Monats."""
        return self.buch.monate.get(dt_util.now().strftime("%Y-%m"), {"n": 0, "min": 0, "g": 0.0, "kwh": 0.0, "eur": 0.0})

    @callback
    def zuhoeren(self, wer: Callable[[str | None, dict[str, Any]], None]) -> Callable[[], None]:
        """Bei Änderungen (None) und Meldungen Bescheid bekommen."""
        self._hoerer.append(wer)
        return lambda: self._hoerer.remove(wer)

    @callback
    def _bescheid(self) -> None:
        for wer in list(self._hoerer):
            wer(None, {})

    @callback
    def _melden(self, art: str, daten: dict[str, Any]) -> None:
        for wer in list(self._hoerer):
            wer(art, daten)
        self._bescheid()
