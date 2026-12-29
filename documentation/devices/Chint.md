# Chint DDSU666 Energy Meter - Scraper Setup Guide

> **Supported Models:** Chint DDSU666 and DDSU666-CT single-phase DIN-rail meters (`chint_ddsu666`)
> **Protocol:** Modbus RTU over RS485
> **Status:** Protocol available in MPG. The map follows Chint's manual and a working community integration and has **not** been confirmed on hardware

---

## 1. Overview

The DDSU666 is a single-phase DIN-rail meter that measures voltage, current, power, power factor, frequency and forward and reverse active energy. It is also sold under the CHNT name and fitted next to many solar inverters.

---

## 2. Connection Settings

| Setting | Value |
| --- | --- |
| Interface | RS485 |
| Address | 1-99 from the meter's buttons (the bus allows 1-247) |
| Baud | 1200 to 9600; the protocol file uses 9600 |
| Protocol | Modbus-RTU (the meter can also run DL/T 645-2007; long-press the button to switch) |
| Function code | 03 (the meter also accepts 10 for writes, which MPG does not use) |

---

## 3. What the Map Publishes

| Register | Value | Read |
| --- | --- | --- |
| `0x2000` | Voltage (V) | Yes |
| `0x2002` | Current (A) | Yes |
| `0x2004` | Active power (kW, signed) | Yes |
| `0x2006` | Reactive power (kvar) | Yes |
| `0x200A` | Power factor | Yes |
| `0x200E` | Frequency (Hz) | Yes |
| `0x4000` | Forward active energy (kWh) | Yes |
| `0x400A` | Reverse active energy (kWh) | Yes |
| `0x2008` | Apparent power (kVA) | **No** (read disabled, unconfirmed) |
| `0x0001`, `0x0005`, `0x0006`, `0x000B`, `0x000C` | Version, protocol, address, meter type, baud rate | Once per connection |

---

## 4. Word Order, Addressing and Batching

- Values are IEEE float32, **high word first**, so no endian adjustment is used.
- The printed hex address is the address on the wire (`0x2000` is 8192). One web article claims the meter wants `0x2001`; the manual's own examples and the working Home Assistant integration both use the printed address.
- Power is in **kW** and **kvar**, energy in **kWh**, exactly as the manual prints them.
- Power is signed (the manual says to take the physical sign as standard), so negative means exporting.
- The manual lists energy only at `0x4000` and `0x400A`, with nothing documented between them. The protocol file sets `batch_size` to 2, so each value is its own two-register read and MPG never reads across undocumented registers.

---

## 5. Startup (Static) Registers

Revision, protocol, address, meter type and baud rate are read once per connection. They are read-only here: changing the protocol, address or baud rate drops the link.

---

## 6. MPG Configuration

Follow the MultiProtocolGateway configuration guide:
<https://github.com/BuxtonCalvin/MultiProtocolGateway/wiki/Configuration-Examples>

``` ini
[transport.chint]
transport = modbus_rtu
protocol_version = chint_ddsu666
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Chint
device_model = DDSU666
```

---

## 7. Verification Status

The registers, types and units come from Chint's operation manual (ZTY0.464.1224, August 2020) and agree with the `helixzz/ha-modbus-powermeter` integration. **Nothing has been run on a meter.** The word order is not stated in the manual; it comes from the working integration.

---

## 8. Not Mapped

- The **DDSU666-H** variant used with some inverters has a different table (meter status at `0x07D1`, active power at `0x2006`, power factor at `0x2018`, frequency at `0x2020`, import energy at `0x400A`, export at `0x4014`). It is not covered here.
- The three-phase DTSU666, which has its own map from `0x2000` in different units.
- The programming password (`0x0000`), the energy-clear register (`0x0002`) and every write.
- A displayed combined energy total, which has no register.

---

## 9. Source Documents

- Chint, *DDSU666 Single phase Smart Meter Operation Manual*, ZTY0.464.1224, August 2020
- [helixzz/ha-modbus-powermeter](https://github.com/helixzz/ha-modbus-powermeter) (Home Assistant integration for the DDSU666)
- `protocols/chint/chint_ddsu666.json`
- `protocols/chint/chint_ddsu666.holding_registry_map.csv`

---

## Additional Chint Protocols From Public Previews

| Protocol | Model | Basis | Rows | Read disabled | Startup |
| --- | --- | --- | --- | --- | --- |
| `chint_cps` | CPS | Third-party transcription | 25 input | 0 | 0 |
| `chint_ddsu666_h` | DDSU666-H | Preview only (partial) | 12 input | 1 | 1 |
| `chint_dtsu666` | DSU666,DTSU666 | Secondary-source block | 30 holding | 1 | 5 |

- `chint_dtsu666`: Register addresses and scaling: the open-source mbmd meter driver (github.com/volkszaehler/mbmd, BSD-3-Clause), which names the manufacturer manual it was written from (dtsu666.go). Transformer-ratio formulas: Chint's DTSU666 manual convention (UrAt is stored times 10).

Configuration follows the usual form; change `protocol_version` to the protocol you need.

``` ini
[transport.chint]
transport = modbus_rtu
protocol_version = chint_cps
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Chint
device_model = CPS
```

### CPS notes

`chint_cps` holds all 25 registers from the AGG Software table, with its scales. It has not been checked against Chint Power's manual. MPPT 2 voltage (register 39) has no scale in the source, so it is raw.

### DDSU666-H preview warning

**Do not rely on `chint_ddsu666_h`.** Its rows are not the meter's own registers. They match Huawei SUN2000 inverter registers with the leading digit removed (the DDSU666-H is sold with Huawei inverters):

| Preview row | Huawei register | Quantity |
| --- | --- | --- |
| 15 | 30015 | Serial number |
| 71, 73, 75, 77 | 30071-30077 | String count and ratings |
| 2000, 2016 | 32000, 32016 | Inverter state, PV voltage |
| 2085, 2087, 2106 | 32085, 32087, 32106 | Frequency, temperature, total yield |
| 7117 | 37117 | Meter power factor |
| 10000 | 40000 | System time |

The addresses in the map are therefore wrong for either device. Use `huawei_sun2000` for the inverter. The map is left unchanged until it is decided whether to remove it. Sources opened: <https://www.aggsoft.com/modbus-data-logging/chint-instrument.htm>.

### Accuracy and Limits

- **No map here has been confirmed on hardware.**
- A *preview only* map holds just the representative registers that a public device preview publishes (usually 12). It is a starting point, not a complete map. Integer values are published raw, without units, because the preview gives no scale.
- A *secondary-source block* map covers a core measurement block taken from an open-source driver, a shared MPG layout or a layout match. See the notes for each protocol.
- The preview does not state word order, baud rate or unit ID. High word first, 9600 baud and unit ID 1 are assumptions.
- If every value reads one register off, or floats look scrambled, adjust the CSV. The [Live Analysis tool](../../README.md#live-device-analysis) helps.
- The manufacturer's own register manual was not reviewed for these maps unless the notes say so. Request it from the maker to finish a map.

### Sources for These Protocols

- AGG Software, *Chint Power (CPS) - MODBUS Measurements*: <https://www.aggsoft.com/modbus-data-logging/chint-power.htm> (opened)
- qbs-attribution:chint_ddsu666_h Register preview from Quantum Bit Solutions 'Modbus Device Maps' (chint-instrument/ddsu666-h), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:chint_ddsu666_h -->
- qbs-attribution:chint_dtsu666 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (chint-instrument/dsu666-dtsu666), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:chint_dtsu666 -->
- `protocols/chint/chint_cps.json` and its CSV map(s)
- `protocols/chint/chint_ddsu666_h.json` and its CSV map(s)
- `protocols/chint/chint_dtsu666.json` and its CSV map(s)
