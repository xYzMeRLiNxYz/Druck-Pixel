"""Formulare: Drucker wählen, Werte prüfen. Filamentpreise kommen einzeln dazu."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, ConfigSubentryFlow, SubentryFlowResult
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr, entity_registry as er, selector as sel

from . import const as c

BAMBU = "bambu_lab"
SCHLUESSEL = {
    ("sensor", "print_status"): c.CONF_STATUS, ("sensor", "print_weight"): c.CONF_GEWICHT, ("sensor", "subtask_name"): c.CONF_TITEL,
    ("sensor", "print_progress"): c.CONF_FORTSCHRITT, ("image", "cover_image"): c.CONF_TITELBILD,
}


def _zahl(von: float, bis: float, einheit: str) -> sel.NumberSelector:
    return sel.NumberSelector(sel.NumberSelectorConfig(min=von, max=bis, step="any", mode=sel.NumberSelectorMode.BOX, unit_of_measurement=einheit))


def _entitaet(*bereiche: str, klasse: str | None = None, mehrere: bool = False) -> sel.EntitySelector:
    f = sel.EntityFilterSelectorConfig(domain=list(bereiche))
    if klasse:
        f["device_class"] = klasse
    return sel.EntitySelector(sel.EntitySelectorConfig(filter=f, multiple=mehrere))


WAHL = vol.Schema({
    vol.Required(c.CONF_NAME, default="3D-Drucker"): str,
    vol.Optional(c.CONF_DRUCKER): sel.DeviceSelector(sel.DeviceSelectorConfig(filter=sel.DeviceFilterSelectorConfig(integration=BAMBU))),
})
WERTE = vol.Schema({
    vol.Required(c.CONF_STATUS): _entitaet("sensor"),
    vol.Required(c.CONF_KG, default=c.KG): _zahl(0, 1000, "€/kg"),
    vol.Optional(c.CONF_ENERGIE): _entitaet("sensor", klasse="energy"),
    vol.Optional(c.CONF_STROMPREIS): _entitaet("sensor", "input_number", "number"),
    vol.Optional(c.CONF_GEWICHT): _entitaet("sensor", klasse="weight"),
    vol.Optional(c.CONF_FAECHER, default=list): _entitaet("sensor", mehrere=True),
    vol.Required(c.CONF_KNAPP, default=c.KNAPP): _zahl(0, 5000, "g"),
    vol.Optional(c.CONF_KAMERA): _entitaet("camera"),
    vol.Optional(c.CONF_TITELBILD): _entitaet("image"),
    vol.Optional(c.CONF_TITEL): _entitaet("sensor"),
    vol.Optional(c.CONF_FORTSCHRITT): _entitaet("sensor"),
})
PREIS = vol.Schema({vol.Required(c.CONF_PASST): str, vol.Required(c.CONF_EUR_KG): _zahl(0, 1000, "€/kg")})


@callback
def vom_drucker(hass: HomeAssistant, geraet: str | None) -> dict[str, Any]:
    """Alles, was sich beim Drucker und seinen AMS von selbst findet."""
    if not geraet:
        return {}
    reg, geraete = er.async_get(hass), dr.async_get(hass)
    raus: dict[str, Any] = {}
    for e in er.async_entries_for_device(reg, geraet):
        if k := SCHLUESSEL.get((e.domain, e.translation_key or "")):
            raus[k] = e.entity_id
        elif e.domain == "camera":
            raus.setdefault(c.CONF_KAMERA, e.entity_id)
    ams = [g.id for g in geraete.devices if g.via_device_id == geraet]
    faecher = [e.entity_id for g in ams for e in er.async_entries_for_device(reg, g) if e.domain == "sensor" and e.translation_key == "tray"]
    if faecher:
        raus[c.CONF_FAECHER] = sorted(faecher)
    return raus


class DruckFlow(ConfigFlow, domain=c.DOMAIN):
    """Zwei Schritte je Drucker."""

    def __init__(self) -> None:
        """Zwischenstand."""
        self._d: dict[str, Any] = {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Name und Drucker."""
        fehler = {}
        if user_input is not None:
            user_input[c.CONF_NAME] = user_input[c.CONF_NAME].strip()
            if user_input[c.CONF_NAME]:
                self._d = user_input
                return await self.async_step_werte()
            fehler[c.CONF_NAME] = "name"
        return self.async_show_form(step_id="user", data_schema=self.add_suggested_values_to_schema(WAHL, user_input), errors=fehler)

    async def async_step_werte(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Was woher kommt."""
        if user_input is not None:
            self._async_abort_entries_match({c.CONF_STATUS: user_input[c.CONF_STATUS]})
            return self.async_create_entry(title=self._d[c.CONF_NAME], data={c.CONF_DRUCKER: self._d.get(c.CONF_DRUCKER)} | user_input)
        return self.async_show_form(step_id="werte", data_schema=self.add_suggested_values_to_schema(WERTE, vom_drucker(self.hass, self._d.get(c.CONF_DRUCKER))))

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ändern."""
        entry = self._get_reconfigure_entry()
        if user_input is not None:
            return self.async_update_and_abort(entry, data={c.CONF_DRUCKER: entry.data.get(c.CONF_DRUCKER)} | user_input)
        return self.async_show_form(step_id="reconfigure", data_schema=self.add_suggested_values_to_schema(WERTE, dict(entry.data)))

    @classmethod
    @callback
    def async_get_supported_subentry_types(cls, config_entry: ConfigEntry) -> dict[str, type[ConfigSubentryFlow]]:
        """Filamentpreise."""
        return {c.PREIS: PreisSub}


class PreisSub(ConfigSubentryFlow):
    """Eine Sorte mit eigenem Preis."""

    def _fehler(self, d: dict[str, Any], eigen: str | None) -> dict[str, str]:
        d[c.CONF_PASST] = " ".join(d[c.CONF_PASST].split())
        if not d[c.CONF_PASST]:
            return {c.CONF_PASST: "name"}
        andere = {s.data[c.CONF_PASST].casefold() for k, s in self._get_entry().subentries.items() if k != eigen}
        return {c.CONF_PASST: "gibt_es"} if d[c.CONF_PASST].casefold() in andere else {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Neu."""
        fehler: dict[str, str] = {}
        if user_input is not None and not (fehler := self._fehler(user_input, None)):
            return self.async_create_entry(title=user_input[c.CONF_PASST], data=user_input)
        return self.async_show_form(step_id="user", data_schema=self.add_suggested_values_to_schema(PREIS, user_input), errors=fehler)

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Ändern."""
        sub = self._get_reconfigure_subentry()
        fehler: dict[str, str] = {}
        if user_input is not None and not (fehler := self._fehler(user_input, sub.subentry_id)):
            return self.async_update_and_abort(self._get_entry(), sub, title=user_input[c.CONF_PASST], data=user_input)
        return self.async_show_form(step_id="reconfigure", data_schema=self.add_suggested_values_to_schema(PREIS, user_input or dict(sub.data)), errors=fehler)
