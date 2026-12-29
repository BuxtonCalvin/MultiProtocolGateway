# DENT Instruments - Scraper Setup Guide

> **Supported Models:** PowerScout 3037, PowerScout 3, PowerScout 18
> **Protocol:** Modbus RTU over RS485 (PowerScout 3037 also Modbus TCP)
> **Status:** Mapped from manufacturer manuals. Not confirmed on hardware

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
| `dent_powerscout_3037` | PowerScout 3037 | Manual and transcription (no +/- and net blocks) | 64 holding | 0 | 14 |
| `dent_powerscout_3_8_viewpoint` | PowerScout 3, 18 (ViewPoint) | Manufacturer manual | 57 holding | 0 | 7 |

---

## 2. Connection Settings

| Setting | Value |
| --- | --- |
| Interface | RS485 |
| Serial | 9600 8N1 |
| Unit ID | 1 (factory default); a PowerScout 18 uses one address per element |

---

## 3. Startup (Static) Registers

Model, serial, firmware, CT setup and the data scalar are read once per connection. Restart MPG after changing the data scalar.

---

## 4. MPG Configuration

``` ini
[transport.dent]
transport = modbus_rtu
protocol_version = dent_powerscout_3037
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = DENT Instruments
device_model = PowerScout 3037
```

---

## Accuracy and Limits

- **Nothing has been confirmed on hardware.**
- Power and energy (4000-4060) are scaled by the meter's data scalar register (0-6). Power factor is 0.01.
- 32-bit values are low word first. The earlier preview map assumed high word first.
- Line frequency is published raw because neither manual gives its scale.
- CT and volts/amps multipliers are shown as configured and are not applied by MPG.
- `dent_powerscout_3037` omits the positive, negative and net measurement blocks. Its registers 4028-4061 come from a third-party transcription and match DENT's PowerScout 3 manual.
- The two maps share 54 registers. They differ in setup registers: 4300-4302 (PowerScout 3/18) against 4510, 4601-4615 and 10099-10100 (3037).

---

## 6. Source Documents

- DENT Instruments, Operator's Guide: PowerScout 3037, January 14 2016 (opened in part): <https://manualmachine.com/aciautomationcomponents/powerscout3037powermeter/16918567-instruction-sheet>
- DENT Instruments, PowerScout 3 / PowerScout 18 User's Manual, October 25 2010 (opened): <https://www.dentinstruments.com/wp-content/uploads/2022/09/powerscout3-powerscout18-user-manual.pdf>
- AGG Software, PowerScout 3037 register transcription (opened; first 50 of 178 registers): <https://www.aggsoft.com/modbus-data-logging/dent-instruments.htm>
