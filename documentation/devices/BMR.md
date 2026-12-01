# BMR PLA33RX Network Analyzer - MQTT Integration Guide

> **Supported Models:** BMR PLA33RX and PLA33RX E DL (`bmr_pla33`), firmware 1.00.00 and newer
> **Protocol:** Modbus RTU over RS485 (the E DL also speaks Modbus TCP and Modbus RTU over TCP)
> **Status:** Protocol available in MPG. The map follows BMR's own register document and has **not** been confirmed on hardware

---

## 1. Overview

The PLA33RX is a DIN-rail or panel universal network analyzer (Rychnov nad Kněžnou, Czech Republic) with four tariff energy counters, optional digital I/O and optional 1 GB flash logging. Everything is read with **FC03 (holding registers)**.

---

## 2. Connection Settings

| Setting | Value |
| --- | --- |
| Interface | RS485 (galvanically isolated), or Ethernet on the E DL |
| Serial | 9600 baud in the protocol file; the manufacturer's document does not state a default |
| Function codes | 03, 16 and 23 |
| Data format | Big-endian |

Change the Modbus settings with BMR's PMS software. The settings registers are available from BMR on request and are not mapped.

---

## 3. What the Map Publishes

| Registers | Value | Read by default |
| --- | --- | --- |
| `30000`-`30176` | Live values: power factors, powers, voltages, currents, THD, frequency, deviations, unbalance, K-factor, distortion power, temperature, angles, TDD | Yes |
| `37000`-`37096` | Four tariffs of consumed and distributed active, inductive and capacitive energy, and the active tariff | Yes |
| `30200`-`30364` | Maximum block | No (read disabled) |
| `30400`-`30564` | Minimum block | No (read disabled) |
| `30600`-`30776` | Average block | No (read disabled) |
| `36000`-`36026` | Digital inputs, pulse inputs, output states | No (optional hardware, read disabled) |

---

## 4. Word Order and Scaling

- Live values are IEEE 754 floats and are published as received.
- Energies are **signed 64-bit counters in 0.1 kWh** (kvarh for reactive energy). The document's example is 10001 meaning 1000.1 kWh, so MPG publishes them as kWh and kvarh.
- The document says the data is big-endian but does not state the word order of 32- and 64-bit values. The map assumes high word first, so no endian adjustment is used. If a value looks scrambled, report it.
- Addresses are used as printed (for example `30000`). If every read is off by one register, the document's numbers are 1-based for your firmware.
- The six reactive energies per tariff have one row each. Two rows per tariff are unnamed in the document's table, and their names follow its footnote list, so confirm them against the display.

---

## 5. Startup (Static) Registers

The document lists no serial number, firmware version or settings registers, so there are **no startup rows**.

---

## 6. MPG Configuration

Follow the MultiProtocolGateway configuration guide:
<https://github.com/BuxtonCalvin/MultiProtocolGateway/wiki/Configuration-Examples>

``` ini
[transport.bmr]
transport = modbus_rtu
protocol_version = bmr_pla33
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = BMR
device_model = PLA33RX
```

---

## 7. Verification Status

The addresses, types and the energy scaling come straight from BMR's document (PLA33RX Modbus registers, file version 1.4). Nothing has been confirmed on hardware, and the word order and default serial settings are not stated in the document.

---

## 8. Not Mapped

- The 40-order voltage and current harmonic blocks (instantaneous, maximum and average, absolute and percent, about 3,000 floats from `30800`)
- The flash-memory file interface (`42500`-`43005`)
- The output control registers (`36100`-`36106`) and every settings register
- Older PLA33 models whose firmware predates the PLA33RX document

Use the Analyze page to map the harmonics if you need them.

---

## 9. Source Documents

- BMR, *Modbus registers PLA33RX and PLA33RXDL* (Czech edition, FW 1.00.00 and newer, file version 1.4; English edition 1.2 on bmr-trading.com)
- `protocols/bmr/bmr_pla33.json`
- `protocols/bmr/bmr_pla33.holding_registry_map.csv`
