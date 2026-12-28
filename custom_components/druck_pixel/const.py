"""Feste Werte."""

DOMAIN = "druck_pixel"
NAME = "Druck Pixel"
PREIS = "preis"

CONF_NAME = "name"
CONF_DRUCKER = "drucker"
CONF_STATUS = "status"
CONF_GEWICHT = "gewicht"
CONF_TITEL = "titel"
CONF_FORTSCHRITT = "fortschritt"
CONF_FAECHER = "faecher"
CONF_TITELBILD = "titelbild"
CONF_KAMERA = "kamera"
CONF_ENERGIE = "energie"
CONF_STROMPREIS = "strompreis"
CONF_KG = "filament_kg"
CONF_KNAPP = "knapp_g"

CONF_PASST = "passt_zu"
CONF_EUR_KG = "eur_kg"

KG, KNAPP = 20.0, 150

BEGINN = {"prepare", "running"}
LAEUFT = {"prepare", "running", "pause", "slicing", "init"}
WEG = {"unavailable", "unknown", "offline"}

GESTARTET, FERTIG, ABGEBROCHEN, REICHT_NICHT, IST_KNAPP = "gestartet", "fertig", "abgebrochen", "reicht_nicht", "knapp"
MELDUNGEN = [GESTARTET, FERTIG, ABGEBROCHEN, REICHT_NICHT, IST_KNAPP]
