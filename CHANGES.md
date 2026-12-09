# Änderungen

## 0.1.0 — lauffähig auf Home Assistant 2026.11+

### Bibliothek (jetzt eingebettet in `custom_components/hcalory_ble/hcalory_client/`)

- **Status-Query repariert**: das Byte `0x35` fehlte, das Paket war 29 statt 30 Byte lang.
  Die Heizung ignorierte jede Anfrage (`TimeoutError: No status response received`).
- **Parse-Offsets der HBH1S korrigiert**: Zustand von Byte 23 → **20**, Modus von 23 → **21**,
  Wärmetauscher von `14:16` → **`27:28` (16 Bit Big Endian)**, Umgebung von `28:30` → **`31`**.
  Verifiziert durch Differenzbildung (Heizung an/aus) und gegen die Physik (~186 °C im Betrieb).
- **Einstellwert**: das Gerät hat sehr wohl einen Sollwert (Byte 22). Die Annahme „die HBH-3
  hat keinen Sollwert" war falsch.
- **Temperatur-Einheit**: HBH1S liefert Celsius (vorher fälschlich Fahrenheit konvertiert).
- **Neue Kommandos** im HBH-3-Rahmen: `thermostat 0x06`, `gear 0x07`, `up 0x03`, `down 0x04`.
  Einstellwerte werden inkrementell gestellt.
- `_send_w1_command` repariert (`Command(W1Command.x)` war immer ein `ValueError`).
- `disconnect()` ohne `assert` — kein `AssertionError` mehr beim Entladen.
- Statusabfrage wird einmal wiederholt; Wartezeit auf 6 × 3 s reduziert (statt 20 × 10 s);
  `max_attempts` der Verbindung von 20 auf 4.
- Queue wird vor jeder Abfrage geleert (keine veralteten Notifications mehr).

### Integration

- **`ATTR_TEMPERATURE`** existiert in HA 2026.11 nicht mehr → durch den stabilen Service-Key
  ersetzt (war ein `ImportError` beim Laden der Plattform).
- **`native_temperature_unit` / `native_target_temperature`** statt der alten Property-Namen.
- **`hvac_action`** liefert `HVACAction` statt `HVACMode`.
- **Modell-Erkennung**: bei „Auto" wird der erkannte Wert nach dem Probe-Poll übernommen,
  damit der richtige Entitätssatz entsteht (vorher wurden für die HBH-3 W1-Entitäten angelegt).
- **Zieltemperatur** wird nur angezeigt, wenn sie etwas bedeutet (nicht bei ausgeschalteter
  Heizung, nicht im Gear-Modus); `min_temp` auf 5 °C.
- **Sollwert bei ausgeschalteter Heizung**: der letzte bekannte Wert wird gemerkt, statt einen
  Fehler zu werfen (sonst bricht jede Automation ab).
- `Command.up/down/gear/thermostat` in `number.py`, `select.py`, `climate.py` existierten nicht
  mehr → durch die Bibliotheksmethoden ersetzt.
- **Coordinator**: Intervall 5 s → 30 s, kein Doppel-Poll mehr, `close_stale_connections`
  nur nach einem Fehlschlag, keine Warnung mehr bei jedem Poll, Fehler als `UpdateFailed`.
- **Switch**: kein `get_data()` vor dem Schaltbefehl (blockierte das Ein-/Ausschalten),
  Fehler als `HomeAssistantError`.
- **Sensor**: ENUM-Werte außerhalb der Optionsliste werden verworfen statt die State-Machine
  mit einem `ValueError` abzureißen; Wärmetauscher/Umgebung in °C; irreführender
  „Fan Speed"-Sensor entfernt.
- **Unload** räumt `hass.data` auf und stürzt nicht mehr ab, wenn nie verbunden wurde.
- **Keine externen Abhängigkeiten mehr** (`requirements` entfernt, Bibliothek eingebettet) —
  Installation über HACS genügt, der Patch überlebt Core-Updates.
