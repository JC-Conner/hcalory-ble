# Hcalory BLE
Control Hcalory Bluetooth-enabled heaters using Home Assistant!

### Supported models
This fork supports both the original **W1** heater and the **HBH-3 / HBH1S** family of heaters.

During setup you can choose the model:
- **Auto** — try to detect the model from the BLE response.
- **W1** — use the original W1 protocol and service UUID (`0000fff0-…`).
- **HBH-3 / HBH1S** — use the HBH-3 protocol and service UUID (`0000bd39-…`).

HBH-3/HBH1S UUIDs used:
- Service: `0000bd39-0000-1000-8000-00805f9b34fb`
- Write:   `0000bdf7-0000-1000-8000-00805f9b34fb`
- Notify:  `0000bdf8-0000-1000-8000-00805f9b34fb`

### Library dependency note
The integration depends on `hcalory-control`. Upstream `0.1.6` declares `bleak<1.0.0`, which conflicts with current Home Assistant's `bleak==3.1.0`. A patched library with relaxed requirements and HBH-3 support lives at `https://github.com/Quanghoster/hcalory-control` (version `0.1.7`).

Until `0.1.7` is published to PyPI, install the patched wheel manually inside the Home Assistant container:
```bash
pip install --no-deps --force-reinstall \
  https://github.com/Quanghoster/hcalory-control/releases/download/0.1.7/hcalory_control-0.1.7-py3-none-any.whl
```
Or build it locally from the fork and install with `--no-deps --force-reinstall`.

### What it does
This integration lets Home Assistant do many of the things the Hcalory app does. You can:
* Turn the heater on and off
* View the current operating state
* View the battery voltage
* View the heat-exchanger (body) temperature
* View the ambient/intake temperature
* For W1 only: set the heater mode (thermostat or "gear"/power scale) and adjust the mode setting
* For HBH-3/HBH1S only: view fan speed
* View error conditions

### What it probably doesn't do
* Work reliably
* Work with any Hcalory heater model beyond the [one I tested](https://www.amazon.com/gp/product/B0D4529QY2)
    * It's possible it could work, but I only own the heater I own, so I can't reverse engineer anything else
    * If that link dies, [here's an archive link](https://web.archive.org/web/20241125231404/https://www.amazon.com/gp/product/B0D4529QY2)
    * Additionally, here's what I assume is the same model on [Hcalory's website](https://hcalory.com/collections/diesel-heater/products/w1-diesel-heater-handy-se-8kw-12v-all-in-one-bluetooth?variant=41155845849131), plus a [Wayback Machine link](https://web.archive.org/web/20241125231708/https://hcalory.com/collections/diesel-heater/products/w1-diesel-heater-handy-se-8kw-12v-all-in-one-bluetooth?variant=41155845849131)
    * If _all of those_ links die or fail to work, it's the Hcalory "short-app" (ridiculous model "name"). The model number listed on the Amazon page is SKUK63125. The model listed on Hcalory's website is "W1". The "variant" on the Hcalory website is 41155845849131

### What it doesn't do
Currently, this integration doesn't support doing these things:
* Changing the units. In fact, you should probably set the units on your heater to °F because that's the unit I assumed. I believe Home Assistant should let you convert to °C on the frontend if you'd like
* Setting timers. Just use Home Assistant to turn the thing on/off, or send a PR to [hcalory-control](https://github.com/evanfoster/hcalory-control/) if you'd like to add support for this feature
* Using the "Blow Wind" (AKA "just turn on the fan") feature
* Toggling high plateau mode. If anyone besides me uses this integration and has a need for it, submit an issue and I'll go reverse engineer it myself

### What you need
* Some way for your Home Assistant instance to use Bluetooth
    * While this integration _can_ be used with something like a USB Bluetooth dongle, I wouldn't recommend it. Instead, an ESPHome Bluetooth Proxy should be used, which lets you get a Bluetooth antenna anywhere you have wifi reception. Don't be scared off by the thought of flashing microcontrollers because it's [shockingly easy.](https://esphome.io/projects/index.html) You can literally do everything you need from within your web browser
* Install the Hcalory BLE integration using this handy button: [![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=evanfoster&repository=hcalory-ble&category=Integration)

### A note on safety
Please be careful. These heaters are relatively safe, but they're still _on fire_ and they still produce horribly toxic exhaust products. You're trusting your control over your heater to _Bluetooth_ and code written by some random idiot on the internet. Please ensure you have carbon monoxide detectors and fire alarms installed where you plan to use your heater.
