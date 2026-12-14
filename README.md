# Renpho Smart Scale Integration für Home Assistant

HACS-kompatible Custom Integration für Renpho Bluetooth-Körperanalyse-Waagen
(R-A031 und weitere OKOK/Chipsea-basierte Modelle). Sobald die Waage durch
Draufstehen aufwacht, baut die Integration eine aktive BLE-GATT-Verbindung
zur Waage auf, liest Gewicht und Bioimpedanz und berechnet die
Körperwerte lokal mit denselben Formeln wie die Renpho-App. Keine Cloud,
kein Account nötig.

## Funktionen

- Gewicht, BMI, Körperfett, Fettmasse, Magermasse, Körperwasser,
  Muskelmasse, Knochenmasse, Protein, viszerales Fett, Grundumsatz (BMR)
  und Impedanz als Sensoren pro Person
- **Mehrbenutzer-Unterstützung** (bis zu 4 Personen): Zuordnung über
  Gewichtsbereiche; bei überlappenden Bereichen gewinnt die Person mit dem
  nächstliegenden letzten Gewicht
- Sensor **"Nicht zugeordnete Messung"** für Messungen, die keiner Person
  zugeordnet werden konnten
- **App-Kompatibilitäts-Modus** (siehe unten): Messungen erscheinen
  weiter in der Renpho-App und auf dem Waagen-Display
- Debug-Modus, der die rohen BLE-Pakete protokolliert

## Wie es funktioniert

1. **Aufwachen erkennen**: Home Assistants Bluetooth-Scan erkennt die
   Advertising-Pakete der Waage, sobald sie aufwacht.
2. **Aktive GATT-Sitzung**: Die Integration verbindet sich per GATT mit
   der Waage (Bibliothek [renpho-escs20m](https://github.com/okal/renpho-escs20m),
   wird automatisch als Requirement installiert) und liest die Echtzeit-
   und finalen Messframes.
3. **Gast-Profil schreiben (Standard)**: Einige Modelle (z. B. R-A031)
   senden den finalen Frame mit Impedanz nur an einen Client, der zuvor
   ein Profil geschrieben hat. Die Integration schreibt daher nach dem
   Absetzen des Gewichts ein temporäres Gast-Profil (Geschlecht,
   Alter/Geburtsdatum, Grösse, Athleten-Flag) auf die Waage und löscht
   es nicht von den App-Benutzerplätzen. Danach sendet die Waage Gewicht
   und Impedanz an Home Assistant.
4. **Körperwerte berechnen**: Aus Gewicht, Impedanz und dem Profil werden
   die Körperwerte lokal berechnet (Algorithmus 0x03, identisch zur
   Renpho-App).

### Modus "App-Kompatibilität" und sein Kompromiss

Standardmässig schreibt die Integration das Gast-Profil auf die Waage.
Dadurch gehört die Messung auf der Waage dem Gastprofil: Die Renpho-App
erhält die Messung nicht mehr (die Waage synchronisiert sie nicht mehr
ins App-Profil).

Aktivierst du in den Optionen der Integration die **App-Kompatibilität**,
wird **kein Profil** mehr geschrieben. Die Waage macht dann ihre eigene
Benutzererkennung: Der App-Benutzer erscheint wieder auf dem Display, und
jede Messung wird wie gewohnt per WLAN in die Renpho-App synchronisiert.
In diesem Modus liefert die Waage ihren finalen Frame **nicht** an
Home Assistant (sie sendet ihn nur an Clients mit geschriebenem Profil);
die Integration liest aber das stabilisierte Gewicht aus dem
Echtzeit-Stream und liefert es sofort nach dem Abschalten der Waage
aus. Die Körperwerte (Impedanz, Körperfett etc.) bleiben in diesem Modus
in Home Assistant leer - sie stehen in der Renpho-App zur Verfügung.

| Modus | Waagen-Display | Renpho-App | Home Assistant |
|---|---|---|---|
| Standard (Gast-Profil) | kein App-Benutzer | keine Messungen | Gewicht + alle Körperwerte |
| App-Kompatibilität | App-Benutzer | alle Werte | nur Gewicht |

Der Modus lässt sich jederzeit in den Integrationsoptionen umschalten;
die Änderung wird ohne Neustart wirksam.

## Installation

### Über HACS (empfohlen)

1. HACS öffnen → unten rechts auf die drei Punkte →
   **Benutzerdefinierte Repositorys**.
2. Repository `https://github.com/rknoerle/renpho_scale` mit Typ
   **Integration** hinzufügen.
3. In HACS die Integration "Renpho Smart Scale" installieren.
4. Home Assistant neu starten.
5. **Einstellungen → Geräte & Dienste → Integration hinzufügen** →
   "Renpho Smart Scale".

> Die Integration ist zur Aufnahme in die HACS-Standardliste eingereicht;
> nach Freigabe entfällt Schritt 2.

### Manuell

1. Den Ordner `custom_components/renpho_scale` aus diesem Repository in
   das `custom_components`-Verzeichnis deiner HA-Konfiguration kopieren
   (falls nötig: anlegen).
2. Home Assistant neu starten.
3. Integration wie oben hinzufügen.

### Einrichtung

Waage auswählen (ggf. kurz auf die Waage treten, damit sie sendet und im
Bluetooth-Scan auftaucht), dann bis zu 4 Personen mit Gewichtsbereich,
Grösse, Alter und Geschlecht anlegen. Nach dem ersten Wiegen erscheinen
die Sensoren.

## Wichtige Hinweise

- **Nur eine BLE-Verbindung**: Die Waage kann nur mit einem Client
  verbunden sein. Beim Wiegen sollte die Renpho-App (bzw. deren
  Bluetooth-Verbindung) nicht gleichzeitig aktiv sein.
- **Bluetooth-Reichweite**: Die Waage muss im Bluetooth-Empfangsbereich
  des Home-Assistant-Hosts (oder eines Bluetooth-Proxys) stehen; die
  GATT-Verbindung wird über Home Assistants Bluetooth-Stack aufgebaut.
- **Zuordnung**: Min-/Max-Gewichte so wählen, dass sich die Bereiche
  möglichst nicht überlappen (z. B. ±5 kg um das Normalgewicht).
- **Impedanz fehlt**: Kommt der finale Frame nicht an (z. B.
  Nullstrom-/Schwangerschaftsmodus in der Renpho-App aktiviert), liefert
  die Integration das stabilisierte Gewicht ohne Körperwerte.

## Troubleshooting

Falls nach dem Wiegen keine Werte erscheinen:

1. In den Integrationsoptionen **Debug-Protokollierung** aktivieren
   (wirkt sofort, kein Neustart nötig).
2. In `configuration.yaml` aktivieren:
   ```yaml
   logger:
     logs:
       custom_components.renpho_scale: debug
   ```
3. Auf die Waage treten und die Zeilen `[renpho_scale] ...` im
   Log prüfen (Advertising-Paket, GATT-Verbindung, empfangene Frames).

## Ordnerstruktur

```
custom_components/renpho_scale/
├── manifest.json        # Metadaten (Domain, Version, Requirements)
├── const.py             # Konstanten, bekannte Gerätenamen-Präfixe
├── decoder.py           # Chipsea/OKOK "CSB" Broadcast-Dekoder (passiver Fallback)
├── body_metrics.py      # BIA-Formeln (BMI, Körperfett, BMR, ...)
├── user_matching.py     # Mehrbenutzer-Zuordnung nach Gewichtsbereichen
├── config_flow.py       # Einrichtungsdialog (Discovery + Benutzer + Optionen)
├── __init__.py          # BLE-Callback, Messungsverarbeitung, Reload bei Optionsänderung
├── gatt.py              # Aktive GATT-Sitzung (renpho-escs20m), Profile, Fallback
├── sensor.py            # Sensoren pro Person + Unbekannt-Sensor
├── strings.json         # UI-Texte
└── translations/        # de.json, en.json
```

## Unterstützte Waagen

| Modell | Protokoll | Status |
|---|---|---|
| Renpho R-A031 | Chipsea 0x55aa GATT + CSB Broadcast | getestet |
| Renpho R-A032 u.ä. | Chipsea 0x55aa GATT | erwartet: identisch |
| Renpho ES-CS20M (QN-Scale) | Chipsea 0x55aa GATT | erwartet: identisch |

Andere OKOK/Chipsea-Waagen mit 0x55aa-Protokoll funktionieren voraussichtlich;
der passive CSB-Broadcast-Dekoder bleibt als Fallback enthalten.

## Lizenz

MIT
