# Eaton - Scraper Setup Guide

> **Supported Models:** 93PM, BladeUPS, EM19 M, EM20, EM22-DIN, IQ100 Series / IQ130 / IQ140 / IQ150, IQ250, IQ260, IQ DP 4000, Power Xpert Meter,PXM 1000, PXM1000 Series, PXM2000, PXM3000, PXM4000
> **Protocol:** Modbus RTU over RS485 (assumed; check your model)
> **Status:** **Partial maps only.** Not confirmed on hardware

---

## Table of Contents

1. [Protocols](#1-protocols)
2. [Connection Settings](#2-connection-settings)
3. [Startup (Static) Registers](#3-startup-static-registers)
4. [MPG Configuration](#4-mpg-configuration)
5. [Accuracy and Limits](#accuracy-and-limits)
6. [Source Documents](#6-source-documents)

---

## 1. Protocols

| Protocol | Model | Basis | Rows | Read disabled | Startup |
| --- | --- | --- | --- | --- | --- |
| `eaton_93pm` | 93PM | Preview only (partial) | 12 holding | 0 | 4 |
| `eaton_bladeups` | BladeUPS | Preview only (partial) | 12 input | 0 | 5 |
| `eaton_em19_m` | EM19 M | Preview only (partial) | 12 holding | 0 | 0 |
| `eaton_em20` | EM20 | Preview only (partial) | 12 holding | 0 | 0 |
| `eaton_em22_din` | EM22-DIN | Preview only (partial) | 12 holding | 0 | 0 |
| `eaton_iq100` | IQ100 Series / IQ130 / IQ140 / IQ150 / IQ100 series,IQ130,IQ140,IQ150 | Preview only (partial) | 12 holding | 0 | 1 |
| `eaton_iq250_iq260` | IQ250, IQ260 | Preview only (partial) | 12 holding | 0 | 1 |
| `eaton_iq_dp_4000` | IQ DP 4000 | Preview only (partial) | 12 input | 0 | 0 |
| `eaton_power_xpert_meter_pxm_1000` | Power Xpert Meter,PXM 1000 | Preview only (partial) | 12 input | 0 | 0 |
| `eaton_pxm1000_series` | PXM1000 Series | Preview only (partial) | 9 input, 3 holding | 0 | 0 |
| `eaton_pxm2000` | PXM2000 | Preview only (partial) | 12 input | 0 | 3 |
| `eaton_pxm3000` | PXM3000 | Preview only (partial) | 12 holding | 0 | 0 |
| `eaton_pxm4000` | PXM4000 | Preview only (partial) | 12 holding | 0 | 0 |

- `eaton_em20`: The preview list is treated as 1-based (offset = number - 1).
- `eaton_em22_din`: The preview list is treated as 1-based (offset = number - 1).

---

## 2. Connection Settings

| Setting | Value |
| --- | --- |
| Interface | RS485 (some models also offer Modbus TCP) |
| Baud | 9600 in the protocol file (assumed) |
| Unit ID | 1 (assumed) |

---

## 3. Startup (Static) Registers

Identity and transformer-ratio rows are marked `startup` and read once per connection. The table above counts them; `0` means the source lists none.

---

## 4. MPG Configuration

``` ini
[transport.eaton]
transport = modbus_rtu
protocol_version = eaton_93pm
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Eaton
device_model = 93PM
```

---

## Accuracy and Limits

- **No map here has been confirmed on hardware.**
- A *preview only* map holds just the representative registers that a public device preview publishes (usually 12). It is a starting point, not a complete map. Integer values are published raw, without units, because the preview gives no scale.
- A *secondary-source block* map covers a core measurement block taken from an open-source driver, a shared MPG layout or a layout match. See the notes for each protocol.
- The preview does not state word order, baud rate or unit ID. High word first, 9600 baud and unit ID 1 are assumptions.
- If every value reads one register off, or floats look scrambled, adjust the CSV. The [Live Analysis tool](../../README.md#live-device-analysis) helps.
- The manufacturer's own register manual was not reviewed for these maps unless the notes say so. Request it from the maker to finish a map.

---

## 6. Source Documents

- qbs-attribution:eaton_93pm Register preview from Quantum Bit Solutions 'Modbus Device Maps' (eaton/93pm), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:eaton_93pm -->
- qbs-attribution:eaton_bladeups Register preview from Quantum Bit Solutions 'Modbus Device Maps' (eaton/bladeups), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:eaton_bladeups -->
- qbs-attribution:eaton_em19_m Register preview from Quantum Bit Solutions 'Modbus Device Maps' (eaton/em19-m), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:eaton_em19_m -->
- qbs-attribution:eaton_em20 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (eaton/em20), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:eaton_em20 -->
- qbs-attribution:eaton_em22_din Register preview from Quantum Bit Solutions 'Modbus Device Maps' (eaton/em22-din), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:eaton_em22_din -->
- qbs-attribution:eaton_iq100 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (eaton/iq100-iq130-iq140-iq150), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:eaton_iq100 -->
- qbs-attribution:eaton_iq250_iq260 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (eaton-power-meter/iq250-iq260), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:eaton_iq250_iq260 -->
- qbs-attribution:eaton_iq_dp_4000 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (eaton/iq-dp-4000), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:eaton_iq_dp_4000 -->
- qbs-attribution:eaton_power_xpert_meter_pxm_1000 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (eaton/power-xpert-meter-pxm-1000), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:eaton_power_xpert_meter_pxm_1000 -->
- qbs-attribution:eaton_pxm1000_series Register preview from Quantum Bit Solutions 'Modbus Device Maps' (eaton/pxm1000-series), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:eaton_pxm1000_series -->
- qbs-attribution:eaton_pxm2000 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (eaton/pxm2000), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:eaton_pxm2000 -->
- qbs-attribution:eaton_pxm3000 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (eaton/pxm3000), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:eaton_pxm3000 -->
- qbs-attribution:eaton_pxm4000 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (eaton/pxm4000), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:eaton_pxm4000 -->
- `protocols/eaton/eaton_93pm.json` and its CSV map(s)
- `protocols/eaton/eaton_bladeups.json` and its CSV map(s)
- `protocols/eaton/eaton_em19_m.json` and its CSV map(s)
- `protocols/eaton/eaton_em20.json` and its CSV map(s)
- `protocols/eaton/eaton_em22_din.json` and its CSV map(s)
- `protocols/eaton/eaton_iq100.json` and its CSV map(s)
- `protocols/eaton/eaton_iq250_iq260.json` and its CSV map(s)
- `protocols/eaton/eaton_iq_dp_4000.json` and its CSV map(s)
- `protocols/eaton/eaton_power_xpert_meter_pxm_1000.json` and its CSV map(s)
- `protocols/eaton/eaton_pxm1000_series.json` and its CSV map(s)
- `protocols/eaton/eaton_pxm2000.json` and its CSV map(s)
- `protocols/eaton/eaton_pxm3000.json` and its CSV map(s)
- `protocols/eaton/eaton_pxm4000.json` and its CSV map(s)
