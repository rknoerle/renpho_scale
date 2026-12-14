# Changelog

Alle nennenswerten Änderungen an dieser Integration werden hier dokumentiert.
Das Format folgt [Keep a Changelog](https://keepachangelog.com/de/1.1.0/),
die Versionierung folgt [Semantic Versioning](https://semver.org/lang/de/).

## [Unreleased]

### Removed

- Removed `custom_components/renpho_scale/icon.png`, an identical
  duplicate of `custom_components/renpho_scale/brand/icon.png`
  (cleanup from the HACS catalog review).
## [0.5.2] - 2026-12-14

### Fixed

- Options changes were not applied until the next restart: the
  integration now registers an update listener and reloads the config
  entry when the options flow is saved, so edited users get their
  sensors immediately and the debug toggle takes effect right away.
- Removed an unreachable duplicate line in config_flow.py.

### Changed

- README rewritten to match the implementation (HACS review feedback):
  documents the active GATT session, the guest profile write, the
  app-compat option and its trade-off, the renpho-escs20m requirement
  and real install steps; removed the outdated "passive advertisements
  only / no requirements" claims.

## [0.5.1] - 2026-12-08

### Fixed

- App-compat mode: the settled weight was only delivered after the full
  120-second listen window, so Home Assistant appeared to receive nothing
  for two minutes after weighing. The session now ends as soon as the
  scale switches off (status frame 0x11 with power_on=0) and the weight
  is delivered immediately.

## [0.5.0] - 2026-12-08

### Added

- New option "App compatibility" (in the integration's options flow): when
  enabled, no guest profile is written to the scale at all. The scale then
  performs its own user recognition, shows the registered app user on its
  display and syncs every measurement to the Renpho app via Wi-Fi - like
  before the integration existed. Home Assistant then only receives the
  settled weight (via the existing fallback), without impedance/body
  composition, because the scale only releases its final measurement frame
  to a client that wrote a profile. Default remains off (guest profiles,
  full body composition in Home Assistant, no app sync).


### Fixed

- CI: the hassfest job now checks out the repository before running
  ("No integrations found" error), without the unsupported
  `integration_path` input.
- CI: manifest keys sorted (domain, name, then alphabetical) and the
  invalid `brand/icon@2x.png` (identical to `icon.png`, wrong size)
  removed to satisfy hassfest.

## [0.4.2] - 2026-12-06

### Fixed

- Fat mass was computed inverted (`weight × (100 - body fat%)`, i.e.
  the fat-free mass) instead of `weight × body fat%` in the
  impedance-based metrics path.

## [0.4.1] - 2026-12-06

### Fixed

- CI: added `categories: ["health_wellbeing"]` to the integration manifest
  (required by the HACS action / Marketplace catalog) and removed the
  non-JSON icon files from the `translations/` directory, which broke
  hassfest. The HACS repository icon belongs at the repository root.

## [0.4.0] - 2026-12-06

### Changed

- Body composition values are now computed with the `renpho-escs20m`
  library's impedance-based formulas when a bioimpedance reading is
  available: body fat via `calculate_body_fat` (approximating Renpho's
  own on-device algorithm using the measured resistance) and the
  remaining metrics via the library's `BodyMetrics` class, which uses
  the same linear regressions as the Renpho app. The previous
  Deurenberg/Mifflin-St Jeor estimates remain as fallback when no
  impedance is present. Values should now match the Renpho app much
  more closely.

## [0.3.3] - 2026-12-06

### Added

- Guest-profile sessions: scales that compute body composition on-device
  but never release a final measurement frame without a user profile
  (observed on the R-A031, model id 0x0033) now receive a guest profile.
  The integration passes an async profile resolver to the library
  (matching the settled weight against the configured users' weight
  ranges) and forces the library's extended-flavor handling, so the
  scale releases the final frame with weight and impedance.

## [0.3.2] - 2026-12-06

### Added

- Fallback for scales that power off without sending a final measurement
  frame (observed on the R-A031, model id 0x0033): the last settled realtime
  weight is recovered from the library's diagnostic trace and delivered
  without impedance, so the weight sensor still updates. A warning with
  troubleshooting hints (zero-current/pregnancy mode in the Renpho app,
  barefoot weighing) is logged in that case.

## [0.3.1] - 2026-12-06

### Fixed

- GATT sessions via `renpho-escs20m` stayed silent ("session running" but no
  connection): the library's own BLE scanner did not reliably see the scale's
  short advertisement bursts next to Home Assistant's scanner. The
  integration now hands the library Home Assistant's already-running BLE
  scanner (`async_get_scanner`), with a fallback to the library's own scanner.
- Library logging now flows into the integration's logger, connection retries
  raised to 6, and with debug logging enabled the library's diagnostic info
  (session trace) is logged at the end of each session.

## [0.3.0] - 2026-12-06

### Changed

- **GATT-Kommunikation auf die Community-Bibliothek `renpho-escs20m`
  umgestellt** (dieselbe Bibliothek wie in der renpho_fitness_scale_ble
  Integration). Sie implementiert das 0x55aa-Protokoll (Vendor-Service
  0x1A10, Notify 0x2A10) vollständig: Handshake, Echtzeit- und Final-Frames,
  Batterie- und Einheitenabfrage, Verbindungswiederholungen.
- Die R-A031 wurde als 0x55aa-Basic-Variante identifiziert (Modell-ID
  0x0033 im Standby-Beacon, analog R-A012/R-A016): Die Waage liefert
  Gewicht **und Bioimpedanz (Widerstand in Ohm)** im Final-Frame, ganz ohne
  Profil-Schreibbefehl.

### Added

- **Impedanz-Sensor mit echten Messwerten**: Der Widerstand der
  Körperanalyse (Fuss-Elektroden, barfuss messen!) wird ausgelesen und
  in den Sensoren angezeigt. Für echte Werte nach dem Einpendeln auf der
  Waage **stehen bleiben**, bis die Analyse durchgelaufen ist.
- GitHub-Action-Workflow für die HACS- und Hassfest-Validierung
  (.github/workflows/validate.yml) - Voraussetzung für die Aufnahme in
  den Home Assistant Marketplace (HACS-Standardkatalog).

### Removed

- Eigener experimenteller Frame-Parser (0x55AA) - die Bibliothek übernimmt
  Dekodierung und Finalisierung zuverlässig.

## [0.2.3] - 2026-12-06

### Fixed

- TypeError "process_measurement() missing 2 required positional arguments"
  im GATT-Pfad: Der Mess-Callback wird jetzt korrekt mit (weight, impedance)
  aufgerufen und intern um hass/entry/runtime ergänzt. Dadurch wurden
  finalisierte Messungen zuvor nicht in die Sensoren geschrieben und die
  BLE-Verbindung brach mit einem Fehler ab.

## [0.2.2] - 2026-12-06

### Added

- **Echter 0x55AA-Frame-Parser** (an der R-A031 kalibriert): Frames nach dem
  Schema `[0x55, 0xAA, cmd, len, payload..., checksum]` werden mit
  Checksummen-Prüfung dekodiert.
- Cmd 0x14 (Echtzeit-Gewicht) wird erkannt: Gewicht = Big-Endian
  Nutzdaten Bytes 3-4 / 100 (kg), im Protokoll sichtbar.
- **Finalisierung**: Der letzte stabilisierte Echtzeitwert wird als
  Messung übernommen, sobald der Echtzeitstrom nach 8 Sekunden verstummt
  (Runtersteigen) oder ein finales 0x15-Frame eintrifft; die Verbindung
  bleibt danach noch 30 Sekunden offen für Folge-Frames.
- Cmd 0x11 (Status) und unbekannte Frames werden mitaktiv protokolliert.
- Hör-Fenster auf 90 Sekunden verlängert.

## [0.2.1] - 2026-12-06

### Fixed

- GATT-Verbindung wird jetzt bis zu 6x im Abstand von je 5 Sekunden
  wiederholt (Gerät wird bei jedem Versuch neu aus dem Bluetooth-Verlauf
  geladen), da Renpho-Waagen erst einige Sekunden nach dem Aufwachen als
  verbindbar beworben werden.

### Note

- Home Assistant (ab Core 2026.3) erwartet das Brand-Icon unter
  `custom_components/renpho_scale/brand/icon.png` (256x256) und
  `brand/icon@2x.png` (512x512), nicht als `icon.png` auf der
  Verzeichnisobersten Ebene.

## [0.2.0] - 2026-12-06

### Added

- **Aktiver GATT-Auslesemodus**: Wenn die Waage aufwacht (Standby-Beacon
  erkannt), baut die Integration jetzt eine BLE-Verbindung auf, abonniert
  alle Notify-Characteristics des Chipsea-UART-Service 0xFFF0 und liest die
  Messung aktiv mit. Notwendig, da viele Renpho-Waagen (u.a. R-A031) ihre
  Daten nicht per BLE-Broadcast senden, sondern nur über GATT übertragen.
- 60-Sekunden-Cooldown zwischen zwei GATT-Verbindungen.
- Alle empfangenen GATT-Frames werden protokolliert (INFO), wenn die
  Debug-Protokollierung aktiviert ist; erster Best-Effort-Parser für
  OKOK/Chipsea-Messframes (0x10/0x11).

### Changed

- Messverarbeitung in zentrale Funktion `process_measurement` ausgelagert,
  die von Broadcast- und GATT-Pfad gemeinsam genutzt wird.

## [0.1.7] - 2026-12-06

### Fixed

- "Error in bluetooth callback: TypeError: _handle_discovery() missing 1
  required positional argument" - der BLE-Callback akzeptiert jetzt eine
  variable Anzahl Argumente, da neuere HA-Cores den Callback nur mit
  zwei Argumenten aufrufen. Dieser Fehler verhinderte bislang die
  gesamte Verarbeitung eingehender Waagen-Advertisments.

## [0.1.6] - 2026-12-06

### Added

- Verbesserte Diagnose: Bei aktivierter Debug-Protokollierung im Protokoll
  der Integration wird jetzt jedes BLE-Advertisement der Waage mit vollem
  Inhalt (Service Data, Manufacturer Data, RSSI) auf INFO-Ebene geloggt -
  auch ohne zusätzlichen `logger:`-Eintrag in der configuration.yaml.
  Damit lässt sich klären, in welchem Format die Waage ihre Daten sendet.

### Note

- Version, Versionshinweise und Icon in HACS/Marketplace erscheinen erst,
  wenn ein GitHub-Release (Tag `v0.1.6`) veröffentlicht wurde.

## [0.1.5] - 2026-12-06

### Fixed

- Warnung "state class 'measurement' is impossible considering device class 'energy'"
  beim BMR-Sensor: Die unpassende `device_class: energy` wurde entfernt
  (BMR in kcal ist ein Punktewert, keine Energie-Messung).

## [0.1.4] - 2026-12-06

### Fixed

- `ImportError: cannot import name 'SIGNAL_MEASUREMENT' from '.const'` beim Setup:
  `SIGNAL_MEASUREMENT` ist jetzt zentral in `const.py` definiert.

### Changed

- Benutzerslots (Person 2-4) sind jetzt optional: Standardmässig sind
  alle Slots leer; eine Person wird nur angelegt, wenn ihr Name eingegeben
  wird. Vorher wurden alle 4 Slots mit Standarddaten ("Person N") angelegt.

### Note

- HACS zeigt diese Versionshinweise automatisch aus dem CHANGELOG.md an,
  sofern die Versionsnummer im CHANGELOG mit der im manifest.json
  übereinstimmt.

## [0.1.3] - 2026-12-06

### Fixed

- Warnung "Detected blocking call to import_module inside the event loop" auf
  Python 3.14 / HA 2026.x behoben: Die Plattform-Module werden nun vorab im
  Executor importiert, bevor `async_forward_entry_setups` aufgerufen wird.

## [0.1.2] - 2026-12-06

### Fixed

- Setup auf Home Assistant 2026.11: `ConfigEntries.async_forward_platforms`
  wurde aus Home Assistant Core entfernt. Die Integration verwendet jetzt die
  aktuelle API `hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)`
  ([HA Contributors Blog](https://contributors.home-assistant.io/blog/2026/10/23/config-entry-methods-return-none/)).

## [0.1.1] - 2026-12-06

### Fixed

- Erster Kompatibilitätsversuch für neuere HA-Versionen über
  `ConfigEntry.async_create_platforms` / `async_remove_platforms`
  (in HA 2026.11 nicht vorhanden, siehe 0.1.2).

## [0.1.0] - 2026-12-06

### Added

- Initiale Version.
- Passive Auslesung von Renpho-/OKOK-/Chipsea-Waagen über BLE-Advertisements
  (Service-Data UUID `0xF00D`), inkl. Herstellerdaten-Fallback.
- Konfigurationsdialog mit Geräteauswahl (Discovery über bekannte
  Namenspräfixe: R-A0, ES-, Elis, QN-Scale, ...).
- Mehrbenutzer-Unterstützung für bis zu 4 Personen mit Zuordnung über
  Gewichtsbereiche und nächstgelegenes letztes Gewicht.
- Sensoren pro Person: Gewicht, BMI, Körperfett, Fettmasse, Magermasse,
  Körperwasser, Muskelmasse, Knochenmasse, Protein, viszerales Fett,
  BMR und Impedanz (Standard-BIA-Formeln: Deurenberg, Mifflin-St Jeor).
- Sensor „Nicht zugeordnete Messung" für nicht zuordenbare Messungen.
- Debug-Modus zur Protokollierung der roren BLE-Pakete
  (zur Kalibrierung des Dekoders bei Firmware-Varianten).
- HACS-Unterstützung (`hacs.json`), deutsche und englische UI-Texte.