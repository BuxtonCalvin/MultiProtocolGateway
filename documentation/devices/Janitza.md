# Janitza — Scraper Setup Guide

> **Supported Models:** RMU 301-CBM (UMG 103-CBM address list)  
> **Protocol:** Modbus RTU over RS485, 8N2  
> **Status:** Map from the manufacturer's address list, not tested on hardware

---

## MPG Configuration

```ini
[transport.janitza]
transport = modbus_rtu
protocol_version = janitza_rmu_301_cbm
port = /dev/ttyUSB0
baudrate = 9600
address = 1
stopbits = 2
```

## What the map covers

Voltages, currents, powers, power factor, frequency, THD, energy counters, transformer ratings and device identity. Float values already include the transformer ratios.

The distributor fortop publishes the Janitza UMG 103-CBM address list as the list for the RMU 301-CBM. Confirm a few readings against the meter display. Mean, minimum, maximum and harmonic tables are not mapped.

## Sources

- Janitza, [UMG 103-CBM Modbus address list 2.057.005.1.e](https://shop.fortop.nl/files/janitza-mal-umg103cbm-en_4413764469834.pdf)
- fortop, [RMU 301-CBM product page](https://shop.fortop.nl/nl/en/janitza-rmu-301-cbm-ja500191-universal-measuring-device-with-communication-5228002.html)

---

## Additional Janitza Protocols From Public Previews

| Protocol | Model | Basis | Rows | Read disabled | Startup |
| --- | --- | --- | --- | --- | --- |
| `janitza_b2x` | B21,B23,B24 | Preview only (partial) | 3 holding, 9 input | 0 | 1 |

- `janitza_b2x`: Source conflict: mbmd lists its Janitza B23 driver at the 19000 block, while this preview lists addresses in other ranges. The preview is mapped; confirm on the meter.

Configuration follows the usual form; change `protocol_version` to the protocol you need.

``` ini
[transport.janitza]
transport = modbus_rtu
protocol_version = janitza_b2x
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Janitza
device_model = B21,B23,B24
```

### Accuracy and Limits

- **No map here has been confirmed on hardware.**
- A *preview only* map holds just the representative registers that a public device preview publishes (usually 12). It is a starting point, not a complete map. Integer values are published raw, without units, because the preview gives no scale.
- A *secondary-source block* map covers a core measurement block taken from an open-source driver, a shared MPG layout or a layout match. See the notes for each protocol.
- The preview does not state word order, baud rate or unit ID. High word first, 9600 baud and unit ID 1 are assumptions.
- If every value reads one register off, or floats look scrambled, adjust the CSV. The [Live Analysis tool](../../README.md#live-device-analysis) helps.
- The manufacturer's own register manual was not reviewed for these maps unless the notes say so. Request it from the maker to finish a map.

### Sources for These Protocols

- qbs-attribution:janitza_b2x Register preview from Quantum Bit Solutions 'Modbus Device Maps' (janitza/b21-b23-b24), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:janitza_b2x -->
- `protocols/janitza/janitza_b2x.json` and its CSV map(s)

### Covered by Existing Protocols

| Model | Use `protocol_version` | Note |
| --- | --- | --- |
| UMG96 | `janitza_rmu_301_cbm` | Same 19000 measured-value block. `weidmueller_energy_meter_610` also reads it. |
| UMG103 | `janitza_rmu_301_cbm` | Same 19000 measured-value block. `weidmueller_energy_meter_610` also reads it. |
| UMG104 | `janitza_rmu_301_cbm` | Same 19000 measured-value block. `weidmueller_energy_meter_610` also reads it. |
| UMG511 | `janitza_rmu_301_cbm` | Same 19000 measured-value block. `weidmueller_energy_meter_610` also reads it. |
| UMG604 | `janitza_rmu_301_cbm` | Same 19000 measured-value block. `weidmueller_energy_meter_610` also reads it. |
| UMG605 | `janitza_rmu_301_cbm` | Same 19000 measured-value block. `weidmueller_energy_meter_610` also reads it. |
| ECS | `janitza_rmu_301_cbm` | Same 19000 measured-value block. `weidmueller_energy_meter_610` also reads it. |
