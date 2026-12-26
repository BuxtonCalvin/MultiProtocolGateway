# Carlo Gavazzi Energy Meters - MQTT Integration Guide

> **Supported Models:** EM330, EM340, ET330, ET340 (`carlo_em300_et300`); EM24-DIN PFA / PFB / X with the IS RS-485 option (`carlo_em24_din`)
> **Protocol:** Modbus RTU (JBUS) over RS-485
> **Status:** Five maps. None has been confirmed on hardware

---

## 1. Why there are several protocols

Carlo Gavazzi does not use one Modbus layout across its meters. The EM330/EM340 and the EM24-DIN already differ (power factors start at register 46 versus 50, and import energy sits at 52 versus 62), so each family has its own protocol.

| Protocol | Models | Status |
| --- | --- | --- |
| `carlo_em300_et300` | EM330, EM340, ET330, ET340 (S1 / RS-485) | Map |
| `carlo_em24_din` | EM24-DIN PFA, PFB, X with IS RS-485 | Map |
| `carlo_em530_em540` | EM530, EM540 | Map |
| `carlo_em111_et112` | EM111, EM112, ET111, ET112 (single-phase) | Map |
| `carlo_em24_e1` | EM24 E1 (Ethernet, Modbus TCP) | Map |

Only meters with an RS-485 (S1 / IS) port speak Modbus. The M1 (M-Bus), O1 (pulse) and DP (Dupline) variants do not.

---

## 2. Connection Settings

| Setting | EM330 / EM340 / ET330 / ET340 | EM24-DIN |
| --- | --- | --- |
| Address | 1-247 | 1-247 |
| Baud | 9600 default; 19200, 38400, 57600, 115200 | 4800 or 9600, set on the meter |
| Parity | None (default) or even | Set on the meter |
| Function code | 04 (03 returns the same values) | 04 (03 returns the same values) |
| Maximum registers per request | 50 | **11** |
| MPG `batch_size` | 40 | **10** |

Wire the bus with a 120 Ω termination across A and B at the master, and link A- to T on the last meter. Wait 40 ms between requests; the meters answer within 500 ms.

---

## 3. Word Order, Scaling and Signs

- Addresses are zero-based, as sent on the bus (Voltage L1-N is register `0`).
- 32-bit values are **signed, least significant word first**, with the most significant byte first inside each word. MPG reads them as `N_N+1` with the `little_endian-CDAB` adjustment. The vendor's vector is raw 2300 = `0x000008FC`, sent as words `0x08FC`, `0x0000`, which reads 230.0 V.
- Power factor and frequency are single signed 16-bit registers, with no adjustment.
- Scales: voltage 0.1 V, current 0.001 A, power 0.1 W / VA / var, power factor 0.001, frequency 0.1 Hz, energy 0.1 kWh / kvarh.
- A high word of `0x7FFF` (EEE on the display) is an overflow and must be discarded.
- **Measurement mode matters.** In easy connection mode (measurement A or a PFA meter) every direction counts as imported energy and exported energy stays at zero. Use bidirectional mode (measurement B or PFB) for solar or any exporting circuit. Power and power factor read negative when exporting, in bidirectional mode only.

The EM24-DIN's batch size of 10 keeps every read to 11 registers or fewer and never splits a 32-bit value.

---

## 4. MPG Configuration

Follow the MultiProtocolGateway configuration guide:
<https://github.com/BuxtonCalvin/MultiProtocolGateway/wiki/Configuration-Examples>

``` ini
[transport.meter]
transport = modbus_rtu
protocol_version = carlo_em300_et300
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Carlo Gavazzi
device_model = EM340
```

Use `protocol_version = carlo_em24_din` for the EM24-DIN.

---

## 5. Verification Status

The EM300 and EM24 tables come from EpiSensor, which cites Carlo Gavazzi's protocol documents (EM300/ET300 version 2 revision 17; EM24-DIN version 4 revision 0), and the evcc templates agree. The manufacturer PDFs were not readable here. **Nothing has been run on a meter.** Compare a first reading with the display, as the vendor advises.

---

## 6. Not Mapped

- Meter identification and firmware registers. EpiSensor gives the EM300 identification register as `0x000B`, which overlaps Voltage L3-L1 (`0x000A`-`0x000B`) in the same table, so it is unresolved.
- The EM340's high-resolution energy registers from `0x0400` (0.001 kWh), demand and neutral values beyond those listed, and any write or reset command.
- THD, demand and settings not listed in the EM530/EM540, EM111/ET112 and EM24 E1 maps. Those maps are read-only.

---

## 7. Source Documents

- Carlo Gavazzi, *EM300 Series and ET300 Series communication protocol*, version 2 revision 17 (July 2021)
- Carlo Gavazzi, *EM24-DIN PFA, PFB & X models communication protocol*
- EpiSensor device directory: [EM330/EM340](https://episensor.com/devices/carlo-gavazzi-em330-em340), [EM24-DIN](https://episensor.com/devices/carlo-gavazzi-em24)
- evcc templates `cg-emt3xx`, `cg-em24`
- `protocols/carlo/`
- [EM100/ET100 Modbus protocol 4.0](https://www.gavazziautomation.com/fileadmin/images/PIM/OTHERSTUFF/COMPRO/EM100_ET100_Series_CPP.pdf)
- [EM530/EM540 Modbus protocol 1.3](https://api.gavazziautomation.com/fileadmin/images/PIM/OTHERSTUFF/COMPRO/EM500_CPP_Mod_V1.3_13022024.pdf)
- [EM24 E1 protocol 1.2](https://www.enika.cz/data/files/produkty/energy%20m/CP/em24%20ethernet%20cp.pdf)
