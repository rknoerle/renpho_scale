# Renpho Smart Scale Integration für Home Assistant

HACS-kompatible Custom Integration für Renpho Bluetooth-Körperanalyse-Waagen
(R-A031, R-A032, ES-32MD, ES-CS20M/Elis, QN-Scale und weitere
OKOK/Chipsea-basierte Modelle). Sie liest die Messdaten **passiv aus den
BLE-Advertisements** der Waage - keine Cloud, keine Renpho-App, keine
BLE-Verbindung nötig. Funktioniert auch über einen ESPHome-Bluetooth-Proxy,
wenn die Waage ausser Reichweite des Home-Assistant-Hosts steht.

## Funktionen

- Gewicht, BMI, Körperfett, Fettmasse, Magermasse, Körperwasser,
  Muskelmasse, Knochenmasse, Protein, viszerales Fett, Grundumsatz (BMR)
  und Impedanz als Sensoren pro Person
- **Mehrbenutzer-Unterstützung** (bis  4 Personen): Zuordnung über
  Gewichtsbereiche; bei überlappenden Bereichen gewinnt die Person mit dem
  nächstliegenden letzten Gewicht
- Sensor **"Nicht zugeordnete Messung"** für Messungen, die keiner Person
  zugeordnet werden konnten
- Debug-Modus, der die rohen BLE-Pakete protokolliert (zur
  Protokoll-Kalibrierung bei Firmware-Varianten)
- Keine Requirements, keine externe Abhängigkeiten

## Installation

1. Ordner `custom_components/renpho_scale` in dein HA-Konfigurationsverzeichnis
   kopieren (falls `custom_components` noch nicht existiert: anlegen).
2. Home Assistant neu starten.
3. **Einstellungen → Geräte & Dienste → Integration hinzufügen** →
   "Renpho Smart Scale".
4. Waage auswählen (ggf. kurz auf die Waage treten, damit sie sendet und
   im Bluetooth-Scan auftaucht), dann Personen mit Gewichtsbereich,
   Grösse, Alter und Geschlecht anlegen.

### Installation über HACS

Als "Custom Repository" (Typ: Integration) mit dieser Repo-URL hinzufügen.
Für die Zukunft: `hacs.json` ist enthalten, sobald du das in ein eigenes
Git-Repo legst.

## Wichtige Hinweise

- **Body-Metrik-Formeln**: Körperfett etc. werden aus Gewicht, Impedanz und
  Profil mit Standard-BIA-Formeln (Deurenberg, Mifflin-St Jeor) berechnet -
  dieselbe Methode wie in openScale. Die Werte können leicht von denen der
  Renpho-App abweichen, da Renpho seine eigene (undokumentierte) Formel nutzt.
- **Zuordnung**: Min-/Max-Gewichte so wählen, dass sich die Bereiche
  möglichst nicht überlappen (z. B. ±5 kg um das Normalgewicht).
- **Renpho-App**: während des Wiegens sollte die App nicht gleichzeitig
  verbunden sein; die Waage kann nur eine BLE-Verbindung halten.
  Passive Advertisements funktionieren aber auch, wenn die App verbundet ist.

## Troubleshooting / Protokoll-Kalibrierung

Falls nach dem Wiegen keine Werte erscheinen:

1. In den Integrationsoptionen **Debug-Protokollierung** aktivieren.
2. In `configuration.yaml` aktivieren:
   ```yaml
   logger:
     logs:
       custom_components.renpho_scale: debug
   ```
3. Auf die Waage treten und die Zeilen `[renpho_scale] ... raw CSB packet`
   bzw. `manufacturer data` aus `home-assistant.log` prüfen.
4. Diese Zeilen enthalten die rohen Bytes des Pakets. Damit kann die
   genaue Byte-Position von Gewicht/Stabilized-Flag deiner Firmwarevariante
   verifiziert und der Dekoder ggf. angepasst werden
   (`decoder.py` ist dokumentiert und kommentiert).

## Ordnerstruktur

```
custom_components/renpho_scale/
├── manifest.json        # Metadaten (Domain, Version, Abhängigkeiten)
├── const.py             # Konstanten, bekannte Gerätenamen-Präfixe
├── decoder.py           # Chipsea/OKOK "CSB" Broadcast-Dekoder
├── body_metrics.py      # BIA-Formeln (BMI, Körperfett, BMR, ...)
├── user_matching.py     # Mehrbenutzer-Zuordnung nach Gewichtsbereichen
├── config_flow.py       # Einrichtungsdialog (Discovery + Benutzer)
├── __init__.py          # BLE-Callback, Messungsverarbeitung
├── sensor.py            # Sensoren pro Person + Unbekannt-Sensor
├── strings.json         # UI-Texte (Deutsch)
└── translations/        # de.json, en.json
```

## Unterstützte Waagen (getestet/anvisiert)

| Modell | Protokoll | Status |
|---|---|---|
| Renpho R-A031 | Chipsea/OKOK CSB Broadcast | Zielgerät, via Debug-Modus kalibrierbar |
| Renpho R-A032 u.ä. | Chipsea/OKOK | erwartet: identisch |
| Renpho ES-32MD, ES-CS20M (QN-Scale) | Chipsea/OKOK | erwartet: identisch |
| Andere OKOK/Chipsea-Waagen | CSB Broadcast | funktionieren, sofern sie 0xF00D-Service-Data senden |

Hinweis: Neuere ES-CS20M-Varianten mit anderem Protokoll werden ggf. nicht
korrekt dekodiert - hier hilft der Debug-Modus zur Paketaufzeichnung.

## Lizenz

MIT
