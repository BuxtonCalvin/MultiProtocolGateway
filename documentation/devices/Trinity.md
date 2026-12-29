# Trinity - Scraper Setup Guide

> **Supported Models:** EM9400, Goblin, Infinity, NF29, PowerPro, Xpert
> **Protocol:** Modbus RTU over RS485
> **Status:** Not confirmed on hardware. EM9400 and Goblin maps are incomplete.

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
| `trinity_em9400` | EM9400 (Empower Plus) | Secondary source, incomplete (50 of 175) | 50 holding | 0 |
| `trinity_goblin` | Goblin | Secondary source, incomplete (50 of 86) | 50 holding | 0 |
| `trinity_infinity` | Infinity | Maker's manual | 12 holding | 0 |
| `trinity_nf29` | NF29 | Maker's protocol sheet | 32 holding | 0 |
| `trinity_powerpro` | PowerPro | Secondary source | 31 holding | 0 |
| `trinity_xpert` | Xpert (XPERT-PRO) | Maker's manual | 88 holding | 0 |

---

## 2. Connection Settings

| Protocol | Serial | Registers per request (`batch_size`) |
| --- | --- | --- |
| `trinity_em9400` | 9600 8N1 (secondary source) | 40 (254-byte limit, secondary source) |
| `trinity_goblin` | 9600 (assumed) | 16 (assumed) |
| `trinity_infinity` | 9600 (assumed) | 16 (32-byte limit, maker) |
| `trinity_nf29` | 9600 8N1 (maker) | 16 (32-byte limit, maker) |
| `trinity_powerpro` | 9600 (assumed) | 64 (the source says one query reads the table) |
| `trinity_xpert` | 4800, 9600 or 19200 8N1 (maker); 9600 set | 40 (254-byte limit, maker) |

Unit ID 1 is assumed for all. Read the unit ID and baud rate from the meter.

---

## 3. Startup (Static) Registers

None of the sources lists identity or transformer-ratio registers.

---

## 4. MPG Configuration

``` ini
[transport.trinity]
transport = modbus_rtu
protocol_version = trinity_nf29
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Trinity
device_model = NF29
```

---

## Accuracy and Limits

- **No map here has been confirmed on hardware.** All rows are read only.
- **Address base:** wire address = the decimal address in Trinity's documents minus 1. The NF29, Xpert and Infinity documents do not say whether they count from 0 or 1. The subtraction follows the secondary register lists. If every request is rejected, or values look shifted, add 1 to every address.
- **Word order:** high word first. The maker's documents read here do not state it; aggsoft lists the data as big-endian.
- **Power factor** (NF29, Xpert): the meter adds 1000 for a leading power factor. MPG publishes leading values as negative.
- **Goblin and Xpert** use signed or unsigned types as their own sources state. Only the Goblin list marks power factor and system kvar as signed.
- **Dual source:** `eb_` rows are mains energy and `dg_` rows are generator energy.
- **NF29:** `kvar_b` is at manual address 3014, as printed, although 3136 would fit the pattern. The `kw_r` table header says x1000 while the text says x100; x100 is used. The second block at 200-263 repeats the same quantities and is not mapped.
- **Xpert:** names follow the 3P4W column. In 3P3W and 1P2W several addresses are reserved or change meaning. aggsoft lists x0.1 for harmonics; the maker's x100 is used.
- **Infinity:** only the energy type selected on the display (KWh or KVAh) is available over RS485, so the other block may be rejected.
- **PowerPro:** no scale is published for `demand` and `max_demand`, so they are raw.
- **EM9400:** only `voltage_r_n` and `voltage_yb` have a published scale. All other values are **raw**. Trinity's other meters use x100 (x1000 for power factor), but no source states that for the EM9400.
- **Goblin:** addresses from 309 (the rest of the harmonics) are not published. Source labels for some harmonic orders are wrong (for example "8th"); names follow the odd 3rd to 15th order given in the brochure.
- Partial overlaps between maps: Goblin and Xpert share most addresses; EM9400 shares the first block with both but differs from address 229.

---

## 6. Source Documents

| Source | Revision | Used for | Opened |
| --- | --- | --- | --- |
| [Protocol details for NF29](https://www.daleeltrading.com/assets/images/dal/pdfs/SMF-300.pdf) (Trinity sheet inside the Stefan Electric SMF-300 certificate) | Undated | NF29 | Yes |
| [Empower Operational Manual](https://trinityenergy.co.in/downloads/EMPOWER.pdf) | 1.0 | NF29 block cross-check | Yes |
| [XPERT-PRO Operational Manual](https://trinityenergy.co.in/downloads/XPERT_PRO1.pdf) | 1.0, 05/12/2019 | Xpert | Yes |
| Infinity Operational Manual, ManualsLib [page 26](https://www.manualslib.com/manual/2464892/Trinity-Infinity.html?page=26), [27](https://www.manualslib.com/manual/2464892/Trinity-Infinity.html?page=27), [28](https://www.manualslib.com/manual/2464892/Trinity-Infinity.html?page=28) | Not seen | Infinity | Yes (those pages) |
| [aggsoft register list: EM9400, Goblin, Infinity, NF29](https://www.aggsoft.com/modbus-data-logging/trinity.htm) | Web page | EM9400, Goblin; checks Infinity and NF29 | Yes |
| [aggsoft register list: PowerPro, Xpert](https://www.aggsoft.ru/modbus-data-logging/trinity-1.htm) | Web page | PowerPro; checks Xpert | Yes |
| [Goblin brochure](https://5.imimg.com/data5/CR/FS/OM/SELLER-2565520/goblin-demand-controller-electrical-load-manager-trinity.pdf) | TESPL/CAT/GOBLIN/0804-1 | Features only, no registers | Yes |
| [EM9400 brochure](https://trinityenergy.co.in/downloads/Empower_Plus.pdf) | Not stated | Features only, no registers | Yes |

aggsoft's row names closely match the earlier public preview, so the two are probably not independent. Goblin Plus is a different product and its manual was not used.
