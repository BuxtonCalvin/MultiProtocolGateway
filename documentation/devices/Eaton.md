# Eaton - Scraper Setup Guide

> **Supported Models:** 93PM, BladeUPS, EM19 M, EM20, EM22-DIN, IQ100 Series / IQ130 / IQ140 / IQ150, IQ250, IQ260, IQ DP 4000, Power Xpert Meter,PXM 1000, PXM1000 Series, PXM2000, PXM3000, PXM4000
> **Protocol:** Modbus RTU over RS485 (assumed; check your model)
> **Status:** `eaton_iq100`, `eaton_iq250_iq260` and `eaton_power_xpert_meter_pxm_1000` are sourced; the others are partial. Nothing is confirmed on hardware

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
| `eaton_93pm` | 93PM | Card guide plus preview rows (partial) | 27 input, 9 discrete | 0 | 11 |
| `eaton_bladeups` | BladeUPS | Card guide plus preview rows (partial) | 27 input, 9 discrete | 0 | 12 |
| `eaton_em19_m` | EM19 M | Preview only (partial) | 12 holding | 0 | 0 |
| `eaton_em20` | EM20 M | Manufacturer excerpts (partial) | 24 holding | 0 | 11 |
| `eaton_em22_din` | EM22-DIN | Preview only (partial) | 12 holding | 0 | 0 |
| `eaton_iq100` | IQ100 Series / IQ130 / IQ140 / IQ150 / IQ100 series,IQ130,IQ140,IQ150 | Manufacturer map IM02601003E | 90 holding | 0 | 14 |
| `eaton_iq250_iq260` | IQ250, IQ260 | Manufacturer map IB02601006E | 175 holding | 0 | 13 |
| `eaton_iq_dp_4000` | IQ DP 4000 | Preview only (partial) | 12 input | 0 | 0 |
| `eaton_power_xpert_meter_pxm_1000` | Power Xpert Meter,PXM 1000 | Manual MN150009EN via transcription | 69 holding | 0 | 9 |
| `eaton_pxm1000_series` | PXM1000 Series | Preview only (partial) | 9 input, 3 holding | 0 | 0 |
| `eaton_pxm2000` | PXM2000 | Preview only (partial) | 12 input | 0 | 3 |
| `eaton_pxm3000` | PXM3000 | Preview only (partial) | 12 holding | 0 | 0 |
| `eaton_pxm4000` | PXM4000 | Preview only (partial) | 12 holding | 0 | 0 |

- `eaton_93pm` and `eaton_bladeups` use the PXGX UPS card layout (Modbus TCP, FC04 and FC02). That these UPS models carry this card is assumed. They differ only in unverified preview rows: 93PM 3000, 6202, 17016, 17027; BladeUPS 1670, 1675, 3003, 18489.
- The Eaton Industrial Gateway (INDGW) card uses a different register layout ([UID 245 map](https://www.eaton.com/content/dam/eaton/products/backup-power-ups-surge-it-power-distribution/power-management-software-connectivity/eaton-INDGW-modbus-map-UID245.pdf)) that lists both models. These maps do not fit that card.
- `eaton_iq100` and `eaton_iq250_iq260`: the measurement layout is shared, but the status, demand and setup rows differ, so they stay separate. Energy is converted to kWh, kvarh and kVAh using the meter's Power and Energy Format register. Readings are primary values.
- `eaton_power_xpert_meter_pxm_1000`: set Basic Parameter Mode (0x101D) to 1. In the default secondary mode the voltages, currents and powers are not corrected for PT/CT ratios, because the PT register scale is not confirmed. Baud is 19200 by default. The older preview used input registers in the 0x3000 block; this map uses the 0x4000 holding block.
- `eaton_pxm1000_series`: unchanged preview map. It appears to be the same meter as `eaton_power_xpert_meter_pxm_1000`, which is the better choice. Its holding rows 4111, 4143 and 16489 do not agree with MN150009EN.
- `eaton_iq_dp_4000`: unchanged. Two web searches (Eaton IQ DP-4000 register map, and the Industrial Gateway maps) found only previews and third-party sample lists, no manufacturer register document.
- `eaton_em20`: Only addresses visible in the manufacturer excerpts are mapped. No voltage, current or kW registers, and values are raw. The earlier preview listed floating-point rows at 0 and 42-66, which this document does not show; check which meter you have.
- `eaton_em19_m`: Unchanged. No EM19 M register document was found. The EM20 M excerpts show a similar layout with addresses one lower than the preview (current demand period 3593 against 3594).
- `eaton_em22_din`: Unchanged. Two web searches found no EM22-DIN register document.
- `eaton_em22_din`: The preview list is treated as 1-based (offset = number - 1).

---

## 2. Connection Settings

| Setting | Value |
| --- | --- |
| Interface | RS485; `eaton_93pm` and `eaton_bladeups` use Modbus TCP (port 502) through the PXGX card |
| Baud | 9600 in the protocol file (assumed) |
| Unit ID | 1 (assumed) |

---

## 3. Startup (Static) Registers

Identity, rating and meter setup rows are marked `startup` and read once per connection. The table above counts them.

---

## 4. MPG Configuration

``` ini
[transport.eaton]
transport = modbus_tcp
protocol_version = eaton_93pm
host = 192.168.1.50
port = 502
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

- Eaton IM02601003E, IQ 100 Series manual, Appendix B Modbus map, September 2011 (opened; third-party host): <https://files.engineering.com/files/a4ad11a4-7a75-4a3e-8168-d57f3679ac01/IQ_100_Series_Modbus_Map.pdf>
- Eaton IB02601006E, IQ 250/260 Modbus map (opened): <https://www.eaton.com/content/dam/eaton/products/low-voltage-power-distribution-controls-systems/power-energy-meters/power-xpert-meter-2000-series/iq250-260-and-pxm2k-modbus-register-map-ib02601006e.pdf>
- Eaton MN150009EN, PXM 1000 User Manual, June 2021 (opened in part; the address tables were not reached): <https://www.eaton.com/content/dam/eaton/products/low-voltage-power-distribution-controls-systems/power-energy-meters/power-xpert-meter-1000/power-xpert-meter-1000-user-manual-mn15009en-2021-06.pdf>
- Easy Modbus, PXM 1000 register list, from MN150009EN revision 2018-10 (opened; source of the addresses): <https://easymodbus.com/modbus-register-maps/eaton/pxm-1000>
- Eaton, Power Xpert Gateway PXGX UPS Card User's Guide 164000972 Rev 1 (opened): <https://www.eaton.com/content/dam/eaton/products/backup-power-ups-surge-it-power-distribution/power-management-software-connectivity/power-xpert-gateway-ups-card/eaton-pxgx-ups-card-user-guide-164202123.pdf>
- Eaton, Industrial Gateway Modbus map UID 245 (opened in part, not mapped): <https://www.eaton.com/content/dam/eaton/products/backup-power-ups-surge-it-power-distribution/power-management-software-connectivity/eaton-INDGW-modbus-map-UID245.pdf>
- Eaton, EM20 M/MH Modbus communication (excerpts opened): <https://pdf.directindustry.com/pdf/eaton/em20-modbus-communication/5067-952809.html>
- qbs-attribution:eaton_93pm Register preview from Quantum Bit Solutions 'Modbus Device Maps' (eaton/93pm), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:eaton_93pm -->
- qbs-attribution:eaton_bladeups Register preview from Quantum Bit Solutions 'Modbus Device Maps' (eaton/bladeups), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:eaton_bladeups -->
- qbs-attribution:eaton_em19_m Register preview from Quantum Bit Solutions 'Modbus Device Maps' (eaton/em19-m), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:eaton_em19_m -->
- qbs-attribution:eaton_em22_din Register preview from Quantum Bit Solutions 'Modbus Device Maps' (eaton/em22-din), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:eaton_em22_din -->
- qbs-attribution:eaton_iq_dp_4000 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (eaton/iq-dp-4000), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:eaton_iq_dp_4000 -->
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
