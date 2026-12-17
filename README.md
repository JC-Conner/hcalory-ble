# Hcalory BLE — HBH-3 / HBH1S

Home Assistant integration for HCalory diesel air heaters (parking heaters) over Bluetooth LE.

This fork makes the integration usable again with **Home Assistant 2026.11+** and adds support
for the **HBH1S / HBH-3** models. The library is embedded — no manual `pip install` inside the
container is required anymore.

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=JC-Conner&repository=hcalory-ble&category=integration)

If this integration is useful to you, a [small donation](#support) is appreciated — no
obligation, of course.

### Origin

```
evanfoster/hcalory-ble + evanfoster/hcalory-control   (original, W1)
   └── Quanghoster/hcalory-ble                        (fork, HBH-3 groundwork)
          └── this fork                               (protocol verified, working)
```

The HBH1S protocol reverse engineering is based on
[tottorollo/ESP32-Hcalory-HBH1S-bluetooth](https://github.com/tottorollo/ESP32-Hcalory-HBH1S-bluetooth);
every value documented here was checked against a real device and corrected where necessary.

## Supported models

| Model | Status |
| --- | --- |
| **HBH1S / HBH-3** | tested, all features working |
| W1 | code present, **untested on hardware**. No extra packages required |

## Installation

The integration lives in `custom_components/hcalory_ble` and needs **no** external libraries.

### Via HACS

1. HACS → **Integrations**
2. Search for **Hcalory BLE** and install it
3. Restart Home Assistant
4. Settings → Devices & Services → Add integration → *Hcalory BLE*

> [!NOTE]
> If the integration does not show up in the catalog yet, HACS is still using an older copy of
> its default list. Restart or update HACS — or use the custom repository route below in the
> meantime.

> [!IMPORTANT]
> The integration domain is `hcalory_ble`. If an older version is installed (evanfoster's
> integration or the Quanghoster fork, normally added as a custom repository), **remove it
> first** — otherwise the files in `custom_components/` collide.

### Via HACS (custom repository)

Use this if the catalog does not list the integration yet, or to test a specific branch:

1. HACS → Integrations → ⋮ → **Custom repositories**
2. Enter the URL of this repository, category **Integration**
3. Install, then restart Home Assistant
4. Settings → Devices & Services → Add integration → *Hcalory BLE*

### Manual

Copy the `custom_components/hcalory_ble` folder to `/config/custom_components/` and restart
Home Assistant.

### Requirements

Bluetooth within range — an **ESPHome Bluetooth proxy** is far more reliable than a USB dongle
attached to the server. After startup it takes about 30 s until the first values appear
(poll interval).

## Entities

| Entity | Meaning |
| --- | --- |
| `climate.…_climate` | off / heat / fan only, target temperature (thermostat mode only) |
| `select.…_heater_mode` | `thermostat` or `gear` |
| `number.…_heater_power_level` | setting value: target temperature (thermostat) or level 1–10 (gear) |
| `sensor.…_heater_state` | `off`, `igniting`, `running`, `heating`, `cooldown`, `error` |
| `sensor.…_body_temperature` | heat exchanger (cold ≈ ambient, in operation 150–235 °C) |
| `sensor.…_ambient_temperature` | sensor inside the control panel — **inaccurate**, display only |
| `sensor.…_voltage` | supply voltage |

**Note:** the HBH1S has two control strategies. In `thermostat` mode it regulates itself using
its own (inaccurate) internal sensor. In `gear` mode it runs at a fixed level and has to be
regulated externally by switching it on and off — this is the recommended approach if you have
an accurate room sensor. Switch modes with `select.…_heater_mode`.

## Protocol (verified on an HBH1S)

All frames consist of little-endian fields inside a transport frame. The status response is
43 bytes long, header `00 01 00 01 00 01 00 23` (0x23 = 35 bytes payload).

### Status response (0-based byte indices)

| Byte | Meaning | Example |
| --- | --- | --- |
| 20 | operating state | `0x00` off · `0x83`=131 igniting · `0x85`=133 running · `0x87`=135 heating · `0xFF`=255 error |
| 21 | mode | `1` thermostat · `2` gear · `0` when off |
| 22 | setting | thermostat: target temperature in °C · gear: level 1–10 · `0` when off |
| 25 | voltage ×10 | `0x78` → 12.0 V |
| 27:28 | heat exchanger, 16 bit **big endian**, 0.1 °C | `0x0744` → 186.0 °C |
| 31 | ambient temperature, 0.1 °C | `0xAA` → 17.0 °C |

### Status query (30 bytes, every 5 s)

```
02 10 00 19 00 15 00 04 00 52 03 00 00 02 00 01 00 01 00 0a 0a 00 00 05 0d 35 <seq> 05 00 <crc>
crc = 0x56 + seq        seq starts at 21, +3 per query
```

> [!WARNING]
> The `0x35` byte right before `seq` is **mandatory**. Without it (29 instead of 30 bytes) the
> heater ignores the request completely and never answers — this exact bug existed in the
> Quanghoster fork and was the cause of "No status response received".

### Commands

Transport frame: `02 10 00 1d 00 19 00 04 00 52 03 00 00 02 00 01 00 01 00 0e 04 00 00 09 00 00 00 00 00 00 00 00 00 <val> <crc>`
with `crc = val + 0x0D`:

| val | Function |
| --- | --- |
| `0x01` | stop heating |
| `0x02` | start heating |
| `0x03` | increase setting |
| `0x04` | decrease setting |
| `0x06` | thermostat mode |
| `0x07` | gear mode |
| `0x08` | fan only |

Setting values are changed **incrementally** — there is no "set to X" command. Jumping from
5 to 7 requires two `0x03` key presses.

### Handshake (after every connection)

```
01 00
00 02 00 01 00 01 00 0a 0c 00 00 05 01 00 00 00 00 12
02 10 00 1d ... 00 0d      (security lock)
02 10 00 16 ... 00 0f      (activation)
```

The heater closes the BLE connection after every response. A poll therefore consists of
connect → handshake → query → parse, typically 2.5 s.

## Known limitations

- **No options flow.** The model is chosen during setup; "auto" adopts the detected value.
  Changing it later requires deleting and re-adding the config entry.
- **Poll interval is 30 s.** Polling faster is not sensible over BLE proxies.
- **The W1 code path is untested.** The parser is a dependency-free transcription of the
  upstream layout, so it should behave exactly as before. If your W1 reports no data, the
  debug log contains the raw packet and its length — please open an issue with it.
- The internal temperature sensor is typically off by ~2 K; use an external room sensor for
  regulation.

## Support

This is a spare-time project. If it is useful to you, a small donation is appreciated —
no obligation, and nothing here depends on it.

<a href="https://www.paypal.com/donate/?hosted_button_id=MYXSKUJ8RJ3MU"><img src="https://www.paypalobjects.com/en_US/i/btn/btn_donateCC_LG.gif" alt="Donate with PayPal" width="180"></a>

## License

MIT — see [LICENSE](LICENSE). Copyright (c) Evan Foster and contributors.
