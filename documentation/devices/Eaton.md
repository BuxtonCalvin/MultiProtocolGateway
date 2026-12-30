# Eaton - Scraper Setup Guide

> **Supported Models:** 93PM, BladeUPS, EM19 M, EM20, EM22-DIN, IQ100 Series / IQ130 / IQ140 / IQ150, IQ250, IQ260, IQ DP 4000, Power Xpert Meter,PXM 1000, PXM2000, PXM3000, PXM4000
> **Protocol:** Modbus RTU over RS485 or Modbus TCP, by protocol
> **Status:** Mix of sourced and partial maps. Not confirmed on hardware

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
| `eaton_em20` | EM20 | Preview floating-point rows and Eaton EM20 M integer rows (partial) | 30 holding | 0 | 11 |
| `eaton_em22_din` | EM22-DIN | Preview only (partial) | 12 holding | 0 | 0 |
| `eaton_iq100` | IQ100 Series / IQ130 / IQ140 / IQ150 | Eaton manual IM02601003E | 90 holding | 0 | 14 |
| `eaton_iq250_iq260` | IQ250, IQ260, PXM2000 (RS485) | Eaton manual IB02601006E | 175 holding | 0 | 13 |
| `eaton_iq_dp_4000` | IQ DP 4000 | Preview only (partial) | 12 input | 0 | 0 |
| `eaton_power_xpert_meter_pxm_1000` | Power Xpert Meter,PXM 1000 | MN150009EN transcription | 69 holding | 0 | 9 |
| `eaton_pxm2000` | PXM2000 (Modbus TCP) | Eaton TCP register list | 141 input | 0 | 13 |
| `eaton_pxm3000` | PXM3000 | Preview only (partial) | 12 holding | 0 | 0 |
| `eaton_pxm4000` | PXM4000 (PXM6000 and PXM8000 share the source map) | Eaton IB150014EN | 90 holding | 0 | 5 |

- `eaton_pxm2000`: Modbus TCP only, from Eaton's register list (f/w 1.4). Register numbers are used as wire addresses, FC04 and high word first are assumed. On RS485 the PXM2000 shares the IQ250/260 map (IB02601006E), so use `eaton_iq250_iq260` there. Timestamps, events, limits and I/O card registers are omitted.
- `eaton_pxm4000`: Manual numbers are one-based (wire = number - 1). The manual's text calls real energy kWh while its standard table says Wh; kWh is used. Only the lower 32 bits of each 64-bit energy register are read. The manual calls these "swapped long" integers, but its word-order setting says high word first; if energy looks wrong, that is the first thing to check. Reactive and apparent energy units (kvarh, kVAh) follow the extended tables. Present demand units are unconfirmed.
- `eaton_pxm3000`: Unchanged preview map. Eaton's PXM 3000 manual MN150012EN places data at 4000H and up, which does not match the preview addresses. Its data table was not extracted (only search excerpts were seen), so no rows were replaced. The excerpts suggest a layout close to `eaton_power_xpert_meter_pxm_1000`.
- `eaton_iq_dp_4000`: Unchanged preview map. No IQ DP 4000 register document was found. Eleven of its 12 preview addresses (all but 6218) match registers in the PXM2000 TCP list; the preview reads them without an address change, the same as `eaton_pxm2000`. Not merged pending a decision.
- `eaton_93pm` and `eaton_bladeups` use the PXGX UPS card layout (Modbus TCP, FC04 and FC02). That these UPS models carry this card is assumed. They differ only in unverified preview rows: 93PM 3000, 6202, 17016, 17027; BladeUPS 1670, 1675, 3003, 18489.
- The Eaton Industrial Gateway (INDGW) card uses a different register layout ([UID 245 map](https://www.eaton.com/content/dam/eaton/products/backup-power-ups-surge-it-power-distribution/power-management-software-connectivity/eaton-INDGW-modbus-map-UID245.pdf)) that lists both models. These maps do not fit that card.
- `eaton_em20`: Demand and energy are floating-point preview rows (0, 42-66), unverified and not shown in the EM20 M document. Per-phase kVA and kvar, kvar demand and setup are integer rows from Eaton's document and are raw. If the floating-point reads fail on your meter, Eaton documents integer energy at 514 and demand at 4608-4613. The preview listed two peak demand rows at 58; only the watts row is kept.
- Northern Design's Multicube Modbus manual was checked for floating-point registers. It lists integers only and its setup layout differs, so nothing was taken from it.
- `eaton_em19_m`: Unchanged. No EM19 M register document was found. The EM20 M excerpts show a similar layout with addresses one lower than the preview (current demand period 3593 against 3594).
- `eaton_em22_din`: Unchanged. Two web searches found no EM22-DIN register document.
- `eaton_em22_din`: The preview list is treated as 1-based (offset = number - 1).

---

## 2. Connection Settings

| Setting | Value |
| --- | --- |
| Interface | RS485; `eaton_93pm`, `eaton_bladeups` (PXGX card) and `eaton_pxm2000` use Modbus TCP (port 502) |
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

- Eaton, Power Xpert Gateway PXGX UPS Card User's Guide 164000972 Rev 1 (opened): <https://www.eaton.com/content/dam/eaton/products/backup-power-ups-surge-it-power-distribution/power-management-software-connectivity/power-xpert-gateway-ups-card/eaton-pxgx-ups-card-user-guide-164202123.pdf>
- Eaton, Industrial Gateway Modbus map UID 245 (opened in part, not mapped): <https://www.eaton.com/content/dam/eaton/products/backup-power-ups-surge-it-power-distribution/power-management-software-connectivity/eaton-INDGW-modbus-map-UID245.pdf>
- Eaton, EM20 M/MH Modbus communication (excerpts opened): <https://pdf.directindustry.com/pdf/eaton/em20-modbus-communication/5067-952809.html>
- qbs-attribution:eaton_93pm Register preview from Quantum Bit Solutions 'Modbus Device Maps' (eaton/93pm), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:eaton_93pm -->
- qbs-attribution:eaton_bladeups Register preview from Quantum Bit Solutions 'Modbus Device Maps' (eaton/bladeups), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:eaton_bladeups -->
- qbs-attribution:eaton_em19_m Register preview from Quantum Bit Solutions 'Modbus Device Maps' (eaton/em19-m), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:eaton_em19_m -->
- qbs-attribution:eaton_em22_din Register preview from Quantum Bit Solutions 'Modbus Device Maps' (eaton/em22-din), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:eaton_em22_din -->
- qbs-attribution:eaton_iq_dp_4000 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (eaton/iq-dp-4000), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:eaton_iq_dp_4000 -->
- qbs-attribution:eaton_pxm3000 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (eaton/pxm3000), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:eaton_pxm3000 -->
- Eaton, Power Xpert Meter 2000 Modbus TCP Register List, f/w 1.4, 2/3/2010 (opened): <https://www.eaton.com/content/dam/eaton/products/low-voltage-power-distribution-controls-systems/power-energy-meters/power-xpert-meter-2000-series/pxm2k-modbus-tcp-register-list.pdf>
- Eaton, IB150014EN, Modbus Register Map for Power Xpert Meter 4000/6000/8000, March 2017 (opened): <https://www.eaton.com/content/dam/eaton/products/low-voltage-power-distribution-controls-systems/power-energy-meters/power-xpert-4000-6000-8000/pxm468k-modbus-register-map-ib150014en.pdf>
- Eaton, MN150012EN, PXM 3000 User Manual, March 2020 (search excerpts only): <https://www.eaton.com/content/dam/eaton/products/low-voltage-power-distribution-controls-systems/power-energy-meters/power-xpert-meter-3000/pxm-3000-user-manual-mn150012en.pdf>
- `protocols/eaton/eaton_93pm.json` and its CSV map(s)
- `protocols/eaton/eaton_bladeups.json` and its CSV map(s)
- `protocols/eaton/eaton_em19_m.json` and its CSV map(s)
- `protocols/eaton/eaton_em20.json` and its CSV map(s)
- `protocols/eaton/eaton_em22_din.json` and its CSV map(s)
- `protocols/eaton/eaton_iq100.json` and its CSV map(s)
- `protocols/eaton/eaton_iq250_iq260.json` and its CSV map(s)
- `protocols/eaton/eaton_iq_dp_4000.json` and its CSV map(s)
- `protocols/eaton/eaton_power_xpert_meter_pxm_1000.json` and its CSV map(s)
- `protocols/eaton/eaton_pxm2000.json` and its CSV map(s)
- `protocols/eaton/eaton_pxm3000.json` and its CSV map(s)
- `protocols/eaton/eaton_pxm4000.json` and its CSV map(s)
