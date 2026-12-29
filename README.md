# Druck Pixel 1.1.0

Rechnet für jeden 3D-Druck aus, was er gekostet hat: Filament und Strom. Dazu ein Verlauf mit Foto und eine Warnung, wenn eine Rolle nicht reicht.
Läuft komplett lokal und braucht keine Zusatzpakete. Es wird nur gerechnet, nie etwas geschaltet.

## Einbauen
1. Im Marketplace (früher HACS) `https://github.com/xYzMeRLiNxYz/Druck-Pixel` als eigenes Repository hinzufügen, Kategorie Integration, und herunterladen.
   Von Hand geht es auch: Ordner `druck_pixel` nach `/config/custom_components/` kopieren.
2. Home Assistant neu starten.
3. Einstellungen → Geräte & Dienste → Integration hinzufügen → „Druck Pixel“.
4. Drucker wählen. Mit der Integration „Bambu Lab“ ist der nächste Schritt fast fertig ausgefüllt, es fehlen nur Energiezähler und Strompreis.
5. Auf Wunsch „Filamentpreis hinzufügen“, zum Beispiel ASA für 28 €/kg.

Andere Drucker gehen auch, wenn sie einen Status-Sensor mit `running`, `pause`, `finish` und `failed` haben.

## Gut zu wissen
- **Filament:** Gewicht aus dem Slicer, nicht gewogen. Bei mehreren Farben wird je Fach gerechnet.
- **Eigene Preise:** „Passt zu“ sucht in Material und Name. Passt mehreres, gewinnt das genauere: „PLA Silk“ schlägt „PLA“.
- **Strom:** Was der Zähler vom Start bis zum Ende misst, zum gerade gültigen Preis. Solarstrom wird nicht abgezogen.
- **Abbruch:** Es zählt das Filament bis zum letzten Fortschritt. Das ist geschätzt und steht als `geschaetzt` dabei.
- **Reicht nicht und knapp:** Bei Rollen von Bambu Lab mit Chip misst das AMS den Rest selbst.
- **Rollen ohne Chip:** Bei `number.druck_<name>_rest_<nr>` einmal eintragen, wie viel drauf ist, zum Beispiel 1000. Danach zieht jeder Druck ab, und die Warnungen klappen auch hier. Erkannt wird die Rolle an Material, Name und Farbe. Legst du eine gleiche neue ein, trag den Rest neu ein. Spülreste zählen nur mit, soweit der Slicer sie im Gewicht hat.
- **Drucker aus:** Geht er mitten im Druck aus, wartet Druck Pixel. Meldet er sich danach ohne den Druck zurück, zählt er als abgebrochen.
- **Bilder:** Von den letzten 60 Drucken, im Medienordner unter `druck_pixel`.

## Für Automationen
`event.druck_<name>_meldung` mit `gestartet`, `fertig`, `abgebrochen`, `reicht_nicht`, `knapp`.
Bei `fertig` und `abgebrochen` stehen `name`, `minuten`, `gramm`, `filament_eur`, `kwh`, `strom_eur`, `eur`, `foto` und `bild` dabei.
Bei `reicht_nicht` steht je Fach, wie viel es braucht und wie viel noch da ist, bei `knapp` die Rolle mit `rest`.

## Fehlersuche
Bei der Integration unter ⋮ „Diagnose herunterladen“. Die Namen der Drucke fehlen absichtlich.

## Lizenz
MIT, siehe `LICENSE`.
