# Huawei SUN2000 - Scraper Setup Guide

> **Supported Models:** SUN2000 residential and commercial inverters with Modbus enabled
> **Protocol:** Huawei Modbus over TCP or RS485
> **Interface:** Smart Dongle, SmartLogger, or RS485
> **Status:** Initial read-only MPG protocol available

---

## Overview

Huawei SUN2000 inverters expose operating state, alarms, PV string data, AC power, grid values, temperature, and energy counters over Modbus. MPG includes an initial read-only `huawei_sun2000` map based on public Huawei SUN2000 Modbus interface definitions.

Huawei publishes several register-definition variants by inverter family, including SUN2000MA, SUN2000MB, SUN2000MC, and SUN2000ME. Validate the exact register table against the target inverter before enabling any write behavior.

## Supported Protocols

| Model Family | Protocol Version | Transport |
| --- | --- | --- |
| SUN2000 residential / commercial family | `huawei_sun2000` | Modbus TCP or RTU |

## MPG Configuration

### Modbus TCP

``` ini
transport = modbus_tcp
host = 192.168.1.50
port = 502
unit_id = 1
protocol_version = huawei_sun2000
```

### Modbus RTU

``` ini
transport = modbus_rtu
port = /dev/ttyUSB0
baud = 9600
unit_id = 1
protocol_version = huawei_sun2000
```

## Notes

- Enable Modbus in FusionSolar / SmartLogger / dongle settings.
- Cascaded inverters may use different unit IDs behind the same dongle.
- The current MPG map is read-only and intentionally omits power-control registers.

## Sources

- Photomate SUN2000 Modbus definition list: <https://photomate.zendesk.com/hc/cs/articles/4573250566941-SUN2000-Inverter-MODBUS-definition-list>
- Huawei SUN2000 public Modbus definition excerpts
- `protocols/huawei/huawei_sun2000.json`

---

## Additional Huawei Protocols From Public Previews

| Protocol | Model | Basis | Rows | Read disabled | Startup |
| --- | --- | --- | --- | --- | --- |
| `huawei_smartlogger` | SmartLogger | Preview only (partial) | 12 holding | 0 | 0 |

Configuration follows the usual form; change `protocol_version` to the protocol you need.

``` ini
[transport.huawei]
transport = modbus_rtu
protocol_version = huawei_smartlogger
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Huawei
device_model = SmartLogger
```

### Accuracy and Limits

- **No map here has been confirmed on hardware.**
- A *preview only* map holds just the representative registers that a public device preview publishes (usually 12). It is a starting point, not a complete map. Integer values are published raw, without units, because the preview gives no scale.
- A *secondary-source block* map covers a core measurement block taken from an open-source driver, a shared MPG layout or a layout match. See the notes for each protocol.
- The preview does not state word order, baud rate or unit ID. High word first, 9600 baud and unit ID 1 are assumptions.
- If every value reads one register off, or floats look scrambled, adjust the CSV. The [Live Analysis tool](../../README.md#live-device-analysis) helps.
- The manufacturer's own register manual was not reviewed for these maps unless the notes say so. Request it from the maker to finish a map.

### Sources for These Protocols

- qbs-attribution:huawei_smartlogger Register preview from Quantum Bit Solutions 'Modbus Device Maps' (huawei/smartlogger), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:huawei_smartlogger -->
- `protocols/huawei/huawei_smartlogger.json` and its CSV map(s)
