# Changelog

## 0.1.4

- **Removed the module-level `import aioesphomeapi.core` from `coordinator.py`.**
  `aioesphomeapi` is the ESPHome integration's library; it is not part of Home Assistant's
  base requirements and was not listed in `requirements`. On an installation without ESPHome
  the import failed and the integration did not load at all.
- The poll error handler now catches `BleakError`, `TimeoutError`, `ValueError` and `OSError`
  only, so no dependency is required. `BluetoothGATTAPIError` and
  `BluetoothConnectionDroppedError` from `aioesphomeapi` are no longer referenced.

## 0.1.3

Packaging and documentation cleanup — **no functional changes** to the heater control.

- **Config flow texts fixed.** `strings.json` still contained the boilerplate from the
  integration blueprint (`host`, `username`, `password`, `invalid_auth`) and described steps
  that do not exist. It now reflects the real flow (`bluetooth`, `confirm`, `user`) with the
  actual aborts and fields.
- **`translations/en.json` added** — the integration had no translations at all, so the setup
  dialog had no usable labels.
- **Manifest keys sorted alphabetically** (`domain`, `name`, then alphabetical order), as
  required by hassfest.
- **Brand icon** added at `custom_components/hcalory_ble/brand/icon.png` (256×256).
- **CI validation**: `hassfest` and `HACS Action` now run on every push. Both pass.
- Compiled Python files (`__pycache__/*.pyc`) removed from the repository.

## 0.1.2

- W1 responses are now parsed without the optional `datastruct` package. The layout was
  transcribed from the upstream `datastruct` definition to the standard library, so the
  integration has no external dependencies at all.
- A W1 packet that is shorter than the expected layout now logs the raw bytes and its length
  instead of failing with an `ImportError`.

> [!NOTE]
> The W1 path is still not verified against real hardware. The HBH-3/HBH1S path is untouched
> by this change — 43 byte packets are always parsed by `_parse_hbh3_response()`.

## 0.1.1

- W1 parsing no longer fails with a bare `ImportError`/traceback when the optional data
  structure package is missing. The log contained an explanatory message with an install
  command.
  **Correction:** the distribution is `py-datastruct` (the *import* name is `datastruct`), not
  `datastruct` — the message shipped in 0.1.1 named the wrong package. Moot since 0.1.2, which
  removed the dependency entirely.

## 0.1.0 — working on Home Assistant 2026.11+

### Library (now vendored in `custom_components/hcalory_ble/hcalory_client/`)

- **Fixed the status query**: the mandatory `0x35` byte was missing, so the packet was 29
  instead of 30 bytes and the heater ignored every request
  (`TimeoutError: No status response received`).
- **Corrected the HBH1S response offsets**: state byte 23 → **20**, mode 23 → **21**,
  heat exchanger `14:16` → **`27:28` (16 bit big endian)**, ambient `28:30` → **`31`**.
  Verified by diffing on/off packets and cross-checking against physics (~186 °C in operation).
- **Setting value**: the device does have a setpoint (byte 22). The assumption that the
  HBH-3 has no setpoint was wrong.
- **Temperature unit**: the HBH1S reports Celsius (previously converted from Fahrenheit).
- **New commands** in the HBH-3 frame: `thermostat 0x06`, `gear 0x07`, `up 0x03`,
  `down 0x04`. Settings are changed incrementally.
- Fixed `_send_w1_command` (`Command(W1Command.x)` always raised `ValueError`).
- `disconnect()` without `assert` — no more `AssertionError` during unload.
- Status query is retried once; wait reduced to 6 × 3 s (was 20 × 10 s);
  `max_attempts` lowered from 20 to 4.
- Notification queue is drained before every poll (no more stale packets).

### Integration

- **`ATTR_TEMPERATURE`** no longer exists in HA 2026.11 → replaced by the stable service key
  (this was an `ImportError` while loading the platform).
- **`native_temperature_unit` / `native_target_temperature`** instead of the old property names.
- **`hvac_action`** returns `HVACAction` instead of `HVACMode`.
- **Model detection**: with "auto" the detected model is adopted after the probe poll, so the
  correct entity set is created (previously W1 entities were created for an HBH-3).
- **Target temperature** is only shown when it means something (not while the heater is off,
  not in gear mode); `min_temp` set to 5 °C.
- **Setpoint while the heater is off**: the last known value is remembered instead of raising,
  which used to abort every automation.
- `Command.up/down/gear/thermostat` used by `number.py`, `select.py` and `climate.py`
  no longer existed → replaced by the library methods.
- **Coordinator**: interval 5 s → 30 s, no duplicate polls, `close_stale_connections` only
  after a failure, no warning on every poll, errors reported as `UpdateFailed`.
- **Switch**: no `get_data()` before switching (it blocked power on/off), errors raised as
  `HomeAssistantError`.
- **Sensor**: enum values outside the option list are discarded instead of tearing down the
  state machine with a `ValueError`; heat exchanger and ambient in °C; misleading
  "Fan Speed" sensor removed.
- **Unload** cleans up `hass.data` and no longer crashes when the heater was never connected.
- **No external dependencies anymore** (`requirements` removed, library embedded) — a HACS
  installation is enough, and the fix survives Home Assistant core updates.
