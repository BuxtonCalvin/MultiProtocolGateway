# Allen-Bradley - Scraper Setup Guide

> **Supported Models:** PowerMonitor 3000
> **Protocol:** Modbus RTU over RS485 (assumed; check your model)
> **Status:** **Partial map only.** Not confirmed on hardware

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
| `allen_bradley_powermonitor_3000` | PowerMonitor 3000 | Maker's manual and preview (partial) | 17 input | 0 | 0 |

---

## 2. Connection Settings

| Setting | Value |
| --- | --- |
| Interface | RS485 (some models also offer Modbus TCP) |
| Baud | 9600 (the manual's default), no parity |
| Unit ID | The protocol file uses 1. The manual's default is the Unit ID on the nameplate |

---

## 3. Startup (Static) Registers

Identity and transformer-ratio rows are marked `startup` and read once per connection. The table above counts them; `0` means the source lists none.

---

## 4. MPG Configuration

``` ini
[transport.allen_bradley]
transport = modbus_rtu
protocol_version = allen_bradley_powermonitor_3000
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Allen-Bradley
device_model = PowerMonitor 3000
```

---

## Accuracy and Limits

- **Not confirmed on hardware.** The map is partial.
- Rows 100-124 (currents, voltages, last-cycle frequency) are elements 0-12 of the table at 30101, read as 32-bit floats with function 04. The manual returns 999 for a line-to-neutral voltage above 347 V or a frequency above 75 Hz, and 0 for line-to-neutral voltages in delta wiring.
- Rows 126, 300, 408 and 506 come only from the public preview. Their meaning is **unconfirmed**, and `FLOAT32` is assumed.
- **Disagreement:** the preview puts the metering iteration at 126 (element 13 of a 14-element table), while a parameter list in the manual's Appendix A numbers L4 current as 13. Check this row against the meter.
- Not mapped: L4 current, sequence components, unbalance, power, energy and demand tables. They need Appendix A of the manual.

---

## 6. Source Documents

- qbs-attribution:allen_bradley_powermonitor_3000 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (allen-bradley/powermonitor-3000), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:allen_bradley_powermonitor_3000 -->
- Rockwell Automation, *Powermonitor 3000 User Manual*, publication 1404-UM001F-EN-P (November 2009), <https://literature.rockwellautomation.com/idc/groups/literature/documents/um/1404-um001_-en-p.pdf>. Chapters 1-3 and the start of chapter 4 were opened. Appendix A (data tables) was **seen only as search excerpts**, including one from <https://idoc.pub/documents/allen-bradley-power-monitor-3000-manualpdf-1d47mrwj1d42>.
- `protocols/allen_bradley/allen_bradley_powermonitor_3000.json` and its CSV map(s)
