# Electrex - Scraper Setup Guide

> **Supported Models:** Est, Exa / Femto, Flash 96, Plus
> **Protocol:** Modbus RTU over RS485
> **Status:** Exa and Flash 96 are mapped from the maker's documents; Est and Plus are **partial maps only**. Nothing is confirmed on hardware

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

| Protocol | Model | Basis | Rows | Startup |
| --- | --- | --- | --- | --- |
| `electrex_est` | Est | Preview only (partial) | 12 input | 0 |
| `electrex_exa` | Exa / Femto | Maker's published register table | 55 input | 0 |
| `electrex_flash_96` | Flash 96 | Maker's Flash D manual | 80 input, 6 holding | 6 |
| `electrex_plus` | Plus | Preview only (partial) | 12 input | 0 |

---

## 2. Connection Settings

| Setting | Exa | Flash 96 | Est / Plus |
| --- | --- | --- | --- |
| Baud | 38400 (factory) | 38400 (assumed) | 9600 (assumed) |
| Frame | 8N2 (factory) | 8N2 (assumed) | 8N1 (assumed) |
| Unit ID | 27 (factory) | 27 (assumed) | 1 (assumed) |

---

## 3. Startup (Static) Registers

Flash 96 reads the word order flags, network type, CT and VT settings once per connection. They are informational; no ratio is applied to readings. The other maps have no startup rows.

---

## 4. MPG Configuration

``` ini
[transport.electrex]
transport = modbus_rtu
protocol_version = electrex_exa
port = /dev/ttyUSB0
baudrate = 38400
stopbits = 2
address = 27
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Electrex
device_model = Exa
```

---

## Accuracy and Limits

- **No map here has been confirmed on hardware.**
- **Exa:** the installation guides print only part of the register table and say the full list is available from the maker. Energy counters are not in it. The guides call the registers input registers (FC04); the earlier public preview read them as holding registers (FC03). They give no data type or word order, so IEEE float with the high word first is taken from the Flash D manual. The two pulse counter types are assumed.
- **Flash 96:** the map comes from the Flash D manual, whose addresses match the Flash 96 preview and Aggsoft's list. The Flash 96 extended manual was not opened. Energy counters are in tenths of kWh, kvarh or kVAh.
- **Exa and Flash 96 use different layouts.** For example, 206 is a phase to phase voltage THD on the Exa and a current THD on the Flash 96.
- **Est and Plus (unchanged):** searched electrex.it manuals, the Flash D manual and Aggsoft's register lists. The Flash D manual has a "backward compatibility area" of input registers (from page 77), which may describe this older layout, but the copy retrieved stopped before it. Aggsoft lists the same addresses with a "double" data type and no scale, which suggests these are two-register values and that the preview's 16-bit rows may show only the high word.
- **Est and Plus overlap:** both have rows at 0, 2, 4, 10, 20 and 23. Only Est has 6, 8, 12, 16, 18 and 46; only Plus has 28 to 38.

---

## 6. Source Documents

Opened:

- Electrex, *Flash D Electric Energy Analyzer User Manual*, version 8 (November 2005): <https://www.electrex.it/en/download/Manuals/User_manual_(extended)_Flash_D.pdf> (retrieved text ends at page 76)
- Electrex, *EXA D6 Installation Guide*, ENG0027 (2015-04-24): <https://www.electrex.it/en/download/Installation_Instructions/Installation_instructions_Exa_D6.pdf>
- Electrex, *EXA 96 Installation Guide*, ENG0263 (2019-01-28): <https://www.electrex.it/en/wp-content/uploads/2022/06/ENG0263_20190128_Installation_instructions_EXA_96_230_240V.pdf>

Seen only as search excerpts:

- Aggsoft, Electrex register lists: <https://www.aggsoft.com/modbus-data-logging/electrex.htm>

Preview data:

- qbs-attribution:electrex_est Register preview from Quantum Bit Solutions 'Modbus Device Maps' (electrex/est), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:electrex_est -->
- qbs-attribution:electrex_plus Register preview from Quantum Bit Solutions 'Modbus Device Maps' (electrex/plus), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:electrex_plus -->
