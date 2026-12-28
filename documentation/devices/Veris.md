# Veris - Scraper Setup Guide

> **Supported Models:** E23, E34, E50, E51, H8035,H8036
> **Protocol:** Modbus RTU over RS485 (assumed; check your model)
> **Status:** E50, E51 and H8035/H8036 mapped from Veris documents; E23 has **unconfirmed addresses**; E34 is a **partial map**. Nothing is confirmed on hardware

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
| `veris_e23` | E23 | Supplied register list, unconfirmed | 50 holding | 0 | 0 |
| `veris_e34` | E34 | Supplied register list (partial) | 50 input | 0 | 0 |
| `veris_e50` | E50C2, E50C3 | Veris installation guide | 64 input | 0 | 17 |
| `veris_e51` | E51C2, E51C3 | Veris point map | 98 input | 0 | 21 |
| `veris_h8035_h8036` | H8035, H8036 | Veris point map and guide | 26 holding | 0 | 0 |

### E23 and E34

- Both come from register lists that are not Veris documents. Wire address = listed number minus 1, which is **not confirmed**. If readings look scrambled, add 1 to every address.
- E23: the supplied list uses FC03 and AGG lists FC04. It prints kWh for per-phase reactive and apparent energy; kvarh and kVAh are used.
- E34: 50 of 75 listed rows. The blocks at 10301 and 10501 are unidentified (probably phases), and no other meter or panel block is mapped.
- Not opened: Veris's E23 register spreadsheet and E34 point map. Either one would settle the addresses.

### E50 and E51

- Float registers are read, so no CT-dependent multiplier is needed. Values are already primary-side: enter CT and PT ratios on the meter.
- `max_system_power` is scaled by the meter's power scale-factor register (register 140).
- Unsupported values for the configured system type read as NaN.
- Not mapped: integer copies of the float data, the command register (129) and the data log of the C3 models. The E50B1 has no RS485 port.
- E50 firmware 1.018 and earlier has no pulse counters or per-phase energy (registers 337 to 346). Set those rows to `RD` there.
- E50: the manual lists registers 257 and 259 under the same name; both are mapped (`energy_real`, `energy_real_2`).
- E51: the point map prints "Phase A" on all three rows of per-phase power and power factor (365 to 388). A, B, C order follows the integer block and is **not confirmed**.
- E51: pulse counter 2 is called export *reactive* energy in the float table and export *real* energy in the integer table.
- E51: the SunSpec common block (manufacturer, model, firmware, serial) is read at startup. The SunSpec meter model repeats the native values and is not mapped.

### H8035 and H8036

- The H8035 reports only energy and real power. Set the other rows to `RD`.
- Only floats are mapped. The integer registers are low word first and need multipliers that depend on the CT size.
- The point map gives reactive and apparent units as VAR and VA; the installation guide gives kVAR and kVA, including in its multiplier table. kvar and kVA are used.
- `veris_h8035_h8036` and `veris_e50` share the same addresses and quantities from register 259 to 304 and differ after that. They are kept separate.

---

## 2. Connection Settings

| Setting | E50 | E51 | H8035/H8036 | E23, E34 |
| --- | --- | --- | --- | --- |
| Interface | RS485 | RS485 | RS485 | RS485 (assumed) |
| Baud | 19200 (factory) | 19200 (assumed) | 9600 (documented) | 9600 (assumed) |
| Parity | None (factory) | None (assumed) | None (documented) | None (assumed) |
| Unit ID | 1 (factory) | 1 (assumed) | DIP switches, 1 to 63 | 1 (assumed) |
| Function code | 04 | 04 | 03 | E23: 03, E34: 04 |

---

## 3. Startup (Static) Registers

Identity and transformer-ratio rows are marked `startup` and read once per connection. The table above counts them; `0` means the source lists none.

---

## 4. MPG Configuration

``` ini
[transport.veris]
transport = modbus_rtu
protocol_version = veris_e50
port = /dev/ttyUSB0
baudrate = 19200
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Veris
device_model = E50
```

---

## Accuracy and Limits

- **No map here has been confirmed on hardware.**
- `veris_e23` and `veris_e34` are not checked against a Veris document.

---

## 6. Source Documents

| Title | Number / revision | Used for | Opened |
| --- | --- | --- | --- |
| [E50B1, E50C2, E50C3 Installation Guide](https://www.veris.com/ASSETS/DOCUMENTS/ITEMS/EN/e50b1_cx_full_i0d2.pdf) | ZL0103-0D, 2018 | E50 map | Yes |
| [E51 Modbus Point Map](https://www.veris.com/ASSETS/DOCUMENTS/ITEMS/EN/E51_pm_01111.pdf) | 01111, 2011 | E51 map | Yes |
| [H8035/8036 Modbus Point Map](https://www.veris.com/ASSETS/DOCUMENTS/CMS/EN/Static_Documents/H8035-8036_pm_10101.pdf) | 10101, 2010 | H803x map | Yes |
| [Enercept H8035/H8036 Installation Guide](https://www.powermeterstore.com/pdfs/cache/www.powermeterstore.com/h8035-8036-series/manual/h8035-8036-series-manual.pdf) | Reseller copy, no number seen | H803x units, models, baud | Yes |
| [AGG Software Veris register page](https://www.aggsoft.com/modbus-data-logging/veris.htm) | Third party | E23 and E34 | Yes |
| [E34 Series Installation Guide](https://iportal.se.com/Contents/docs/E34_FULL%20INSTALLATION%20GUIDE_Z207251-0B.PDF) | Z207251-0B, 2017 | E34 serial settings | Yes |

- qbs-attribution:veris_e23 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (veris/e23), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:veris_e23 -->
- qbs-attribution:veris_e34 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (veris/e34), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:veris_e34 -->
- `protocols/veris/veris_e23.json` and its CSV map(s)
- `protocols/veris/veris_e34.json` and its CSV map(s)
- `protocols/veris/veris_e50.json` and its CSV map(s)
- `protocols/veris/veris_e51.json` and its CSV map(s)
- `protocols/veris/veris_h8035_h8036.json` and its CSV map(s)
