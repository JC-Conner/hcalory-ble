# Hcalory BLE — HBH-3 / HBH1S

Home-Assistant-Integration für HCalory Diesel-Standheizungen (Luftheizer) über Bluetooth LE.

Dieser Fork macht die Integration mit **Home Assistant 2026.11+** wieder benutzbar und
ergänzt die **HBH1S / HBH-3**-Modelle. Die Bibliothek ist fest eingebettet — es ist kein
manuelles `pip install` im Container mehr nötig.

### Herkunft

```
evanfoster/hcalory-ble + evanfoster/hcalory-control   (Original, W1)
   └── Quanghoster/hcalory-ble                        (Fork, HBH-3-Vorarbeiten)
          └── dieser Fork                             (Protokoll verifiziert, lauffähig)
```

Protokoll-Reverse-Engineering der HBH1S basiert auf
[tottorollo/ESP32-Hcalory-HBH1S-bluetooth](https://github.com/tottorollo/ESP32-Hcalory-HBH1S-bluetooth);
alle Angaben hier wurden an einem echten Gerät gegengeprüft und korrigiert.

## Unterstützte Modelle

| Modell | Status |
| --- | --- |
| **HBH1S / HBH-3** | getestet, alle Funktionen |
| W1 | Code vorhanden, **ungetestet**. Benötigt zusätzlich das Paket `datastruct` (nicht in den Abhängigkeiten) |

## Installation

Die Integration liegt in `custom_components/hcalory_ble` und benötigt **keine** externen
Bibliotheken.

### Über HACS (Custom Repository)

1. HACS → Integrationen → ⋮ → **Benutzerdefinierte Repositories**
2. URL dieses Repos eintragen, Kategorie **Integration**
3. Installieren, Home Assistant neu starten
4. Einstellungen → Geräte & Dienste → Integration hinzufügen → *Hcalory BLE*

> [!IMPORTANT]
> Die Domain ist weiterhin `hcalory_ble`. Wenn eine ältere Version (evanfoster oder
> Quanghoster-Fork) installiert ist, diese **vorher entfernen** — sonst kollidieren die
> Dateien in `custom_components/`.

### Manuell

Ordner `custom_components/hcalory_ble` nach `/config/custom_components/` kopieren und
Home Assistant neu starten.

### Voraussetzungen

Bluetooth in Reichweite — ein **ESPHome-Bluetooth-Proxy** ist deutlich zuverlässiger als
ein USB-Dongle am Server. Nach dem Start dauert es ~30 s bis die ersten Werte erscheinen
(Poll-Intervall).

## Entitäten

| Entität | Bedeutung |
| --- | --- |
| `climate.…_climate` | Aus / Heizen / Pusten, Zieltemperatur (nur Thermostat-Modus) |
| `select.…_heater_mode` | `thermostat` oder `gear` |
| `number.…_heater_power_level` | Einstellwert: Zieltemperatur (Thermostat) bzw. Stufe 1–10 (Gear) |
| `sensor.…_heater_state` | `off`, `igniting`, `running`, `heating`, `cooldown`, `error` |
| `sensor.…_body_temperature` | Wärmetauscher (kalt ≈ Umgebung, im Betrieb 150–235 °C) |
| `sensor.…_ambient_temperature` | Fühler im Bedienpanel — **ungenau**, nur zur Anzeige |
| `sensor.…_voltage` | Bordspannung |

**Wichtig:** Die HBH1S kennt zwei Regelstrategien. Im `thermostat`-Modus regelt sie selbst
(nach ihrem ungenauen internen Fühler). Im `gear`-Modus läuft sie auf fester Stufe und muss
extern über Ein/Aus geregelt werden — das ist der empfohlene Weg, wenn man einen genauen
Raumfühler hat. Der Wechsel erfolgt über `select.…_heater_mode`.

## Protokoll (verifiziert an einer HBH1S)

Alle Frames sind Little-Endian-Felder in einem Transport-Rahmen. Status-Response: 43 Byte,
Header `00 01 00 01 00 01 00 23` (0x23 = 35 Byte Nutzlast).

### Status-Response (Byte-Indizes, 0-basiert)

| Byte | Bedeutung | Beispiel |
| --- | --- | --- |
| 20 | Betriebszustand | `0x00` aus · `0x83`=131 igniting · `0x85`=133 running · `0x87`=135 heating · `0xFF`=255 error |
| 21 | Modus | `1` thermostat · `2` gear · `0` wenn aus |
| 22 | Einstellwert | Thermostat: Zieltemperatur in °C · Gear: Stufe 1–10 · `0` wenn aus |
| 25 | Spannung ×10 | `0x78` → 12,0 V |
| 27:28 | Wärmetauscher, 16 Bit **Big Endian**, 0,1 °C | `0x0744` → 186,0 °C |
| 31 | Umgebungstemperatur, 0,1 °C | `0xAA` → 17,0 °C |

### Status-Query (30 Byte, alle 5 s)

```
02 10 00 19 00 15 00 04 00 52 03 00 00 02 00 01 00 01 00 0a 0a 00 00 05 0d 35 <seq> 05 00 <crc>
crc = 0x56 + seq        seq startet bei 21, +3 pro Abfrage
```

> [!WARNING]
> Das Byte `0x35` direkt vor `seq` ist **zwingend**. Fehlt es (29 statt 30 Byte), ignoriert
> die Heizung die Anfrage komplett und antwortet nie — genau dieser Fehler steckte im
> Quanghoster-Fork und war die Ursache für „No status response received".

### Kommandos

Transport-Rahmen: `02 10 00 1d 00 19 00 04 00 52 03 00 00 02 00 01 00 01 00 0e 04 00 00 09 00 00 00 00 00 00 00 00 00 <val> <crc>`
mit `crc = val + 0x0D`:

| val | Funktion |
| --- | --- |
| `0x01` | Heizen stoppen |
| `0x02` | Heizen starten |
| `0x03` | Einstellwert erhöhen |
| `0x04` | Einstellwert verringern |
| `0x06` | Modus Thermostat |
| `0x07` | Modus Gear |
| `0x08` | Nur Pusten |

Einstellwerte werden **inkrementell** gestellt — es gibt kein „setze auf X". Für einen
Sprung von 5 auf 7 werden zwei `0x03`-Tasten gesendet.

### Handshake (nach jedem Verbindungsaufbau)

```
01 00
00 02 00 01 00 01 00 0a 0c 00 00 05 01 00 00 00 00 12
02 10 00 1d ... 00 0d      (Security Lock)
02 10 00 16 ... 00 0f      (Activation)
```

Die Heizung schließt die BLE-Verbindung nach jeder Antwort. Ein Poll besteht daher aus
Verbinden → Handshake → Query → Auswerten, typisch 2,5 s.

## Bekannte Einschränkungen

- **Kein Options-Flow.** Das Modell wird bei der Einrichtung gewählt; „Auto" übernimmt den
  erkannten Wert. Eine spätere Änderung erfordert das Löschen und Neuanlegen des Eintrags.
- **Poll-Intervall 30 s.** Häufiger ist über BLE-Proxies nicht sinnvoll.
- **W1-Pfad ungetestet** und ohne die Abhängigkeit `datastruct` nicht funktionsfähig.
- Der interne Temperaturfühler weicht typisch ~2 K ab; für Regelung einen externen
  Raumfühler verwenden.

## Lizenz

MIT — siehe [LICENSE](LICENSE). Copyright (c) Evan Foster und Mitwirkende.
