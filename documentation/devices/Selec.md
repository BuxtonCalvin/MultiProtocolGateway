# Selec - Scraper Setup Guide

> **Supported Models:** EM2M-1P-C-100A, MFM383A-C
> **Protocol:** Modbus RTU over RS485
> **Status:** Maps follow Selec's operating instructions. Not confirmed on hardware

---

## Table of Contents

1. [Protocols](#1-protocols)
2. [Connection Settings](#2-connection-settings)
3. [MPG Configuration](#3-mpg-configuration)
4. [Notes and Limits](#4-notes-and-limits)
5. [Source Documents](#5-source-documents)

---

## 1. Protocols

| Protocol | Model | Basis | Input rows | Holding rows | Startup |
| --- | --- | --- | --- | --- | --- |
| `selec_em2m_1p` | EM2M-1P-C-100A | Operating instructions OP639-V03 | 24 | 3 | 3 |
| `selec_mfm383a` | MFM383A-C | Operating instructions OP624-V01 | 33 | 6 | 7 |

---

## 2. Connection Settings

| Setting | Factory value |
| --- | --- |
| Baud | 9600 |
| Parity | None |
| Stop bits | 1 |
| Slave ID | 1 |

---

## 3. MPG Configuration

``` ini
[transport.selec]
transport = modbus_rtu
protocol_version = selec_mfm383a
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Selec
device_model = MFM383A-C
```

---

## 4. Notes and Limits

- **Neither map has been confirmed on hardware.**
- Only the MFM383A-**C** versions have RS485.
- **Word order differs between the two meters.** The EM2M-1P-C-100A manual lists its floats as swapped, so its JSON sets `little_endian-CDAB`. The MFM383A is read high word first, which is the factory setting according to EpiSensor; the meter's manual text read here does not state it. If MFM383A values look scrambled, check the meter's word order setting.
- The EM2M-1P-C-100A-**MID** manual (OP799-V01) lists its floats without "swapped", and other EM2M-1P variants may differ. Do not assume this map fits them.
- SilTech's blog places EM2M import and export active energy at offsets 28 and 30. This map follows the order that the AGG Software listing and the earlier preview agree on (offsets 2 and 4, maximum demand at 28 to 32). Compare with the meter display.
- The AGG Software listing calls the EM2M rollover counters floats; Selec says integer, which is what the map uses.
- MFM383A values are published as reported; no CT or PT ratio is applied. The ratio settings are read once for reference.
- The MFM383A serial number is read as two registers shown as an unsigned number; the manual calls the data hex.
- Password, reset, communication and display registers are not mapped.

---

## 5. Source Documents

| Source | Document | Opened |
| --- | --- | --- |
| Selec, [MFM383A series operating instructions](https://media.automation24.com/manual/us/400299.pdf) | OP624-V01 | Yes |
| Selec, [EM2M-1P-C-100A operating instructions](https://www.selec.com/au/en/viewdocument/6d19c113404cee55b4036fce1a37c058) | OP639-V03 | Yes |
| AGG Software, [Selec register maps](https://www.aggsoft.com/modbus-data-logging/selec.htm) | Web page | Yes |
| EpiSensor, [Selec MFM383A-C](https://episensor.com/devices/selec-mfm383a-c) (cites OP623-V03) | Web page | Search excerpt only |
| SilTech, [Selec EM2M guide](https://siltech.in/blog/modbus-to-cloud-4g) | Blog | Search excerpt only |
