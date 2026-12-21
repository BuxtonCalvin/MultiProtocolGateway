# EnBrilion KorONE 233 - MQTT Integration Guide

> **Supported Models:** EnBrilion KorONE 233 all-in-one liquid-cooled commercial and industrial energy storage cabinet (`enbrilion_korone_233`, stub)
> **Protocol:** Modbus RTU over RS485 or Modbus TCP over Ethernet (per the Eniris documentation)
> **Status:** **Stub only.** No register map is included yet: EnBrilion does not publish one. This page records what is publicly known so the device can be probed and a map built

---

## Table of Contents

1. [Overview](#1-overview)
2. [Connection Settings](#2-connection-settings)
3. [Wiring](#3-wiring)
4. [Why There Is No Register Map](#4-why-there-is-no-register-map)
5. [Building a Map](#5-building-a-map)
6. [Source Documents](#6-source-documents)

---

## 1. Overview

EnBrilion AB is a Swedish company based in Stockholm that builds battery energy storage systems for industry and critical infrastructure. The KorONE 233 is an all-in-one cabinet that combines the following parts in one enclosure:

| Part | Detail |
| --- | --- |
| PCS | One 120 kW power conversion system |
| Battery | One cluster of five packs, 233 kWh |
| Control | An ECU (the EMS) and a BMS |
| Support systems | Liquid thermal management and a fire-fighting system with pack-level suppression |

The KorONE 233 is a single-PCS unit; the sister model KorONE 466 doubles the PCS and battery cluster. Up to ten PCS modules can be paralleled, which gives a stated maximum of 1.2 MW and 2.3 MWh per site. The unit also has a cloud server with an app and web portal.

Eniris and the Sofar EMS manual list the KorONE 233 under "PV hybrid and battery inverters". The product is an energy storage cabinet, so the stub name `enbrilion_korone_233` and the Eniris wording both refer to the cabinet's PCS and EMS interface.

EnBrilion's 2025 product catalogue no longer lists the KorONE name. It lists the EnFlow and EnAqua 130 kW / 261 kWh cabinets, which have a similar layout, and the catalogue gives their communication protocols as IEC 61850, Modbus and TCP. Whether those are renamed successors to the KorONE 233 is not stated anywhere, so MPG does not assume that their register layout is the same.

---

## 2. Connection Settings

| Setting | Value |
| --- | --- |
| Interfaces | Modbus TCP (Ethernet) and RS485, per the Eniris documentation |
| Curtailment | Supported, per the Eniris documentation. The Sofar EMS manual shows no support for reactive power control |
| Baud | Not published. The protocol file carries 9600 as a placeholder that no source confirms |
| Data bits, parity, stop bits | Not published |
| Slave ID | Not published |

Eniris advises keeping the factory-default baud rate, parity and stop bits, and giving every device on the RS485 bus a unique address, starting at 1. Because none of these values is published for the KorONE, read them from the unit's display or commissioning tool before polling. If the first combination gets no reply, try 9600, 19200 and 115200 baud with each parity setting.

---

## 3. Wiring

Eniris documents a three-wire RS485 connection to its controller:

| Device terminal | Role |
| --- | --- |
| A | RS485 A (TX+ on an RS485-Ethernet converter) |
| B | RS485 B (TX- on an RS485-Ethernet converter) |
| G | Signal ground (RS GND on the controller). A USB converter has no ground terminal, so nothing is connected there |

There is no common industry convention for naming RS485 A and B, so if the unit does not answer, swap the two data wires before changing any other setting (see the [A/B wire reversal](Readme.md#ab-wire-reversal) section of the device index). For Ethernet, connect the unit to the same network as the gateway and use Modbus TCP, which needs no serial settings.

---

## 4. Why There Is No Register Map

No public register document exists for the KorONE. The searches covered EnBrilion's own site, its 2025 catalogue and 2025 KorONE brochure, the Eniris and Sofar EMS controller documentation, community forums and general Modbus map repositories. Every source confirms that Modbus is available, and none lists a register address, data type, scale or access mode. The Eniris pages are written for installers and do not give register addresses either (see [Eniris.md](Eniris.md)).

MPG does not guess at a layout. The register map has to come from a document supplied by EnBrilion or the installer (EnBrilion's published contact is `info@enbrilion.com`), or from a scan of a real unit.

---

## 5. Building a Map

1. Ask EnBrilion or your installer for the Modbus point table for the KorONE ECU (EMS), the PCS and the BMS. A cabinet like this may expose the EMS, PCS and BMS under different unit IDs, so ask which unit ID serves which part.
2. Wire and configure the port as above, then add an `enbrilion_korone_233` transport with the connection settings that answer.
3. Use the [Live Analysis tool](../../README.md#live-device-analysis) to scan the holding and input registers and compare the values with the vendor portal (state of charge, battery voltage and current, AC power, PCS status and alarms).
4. When you have a register document, the map belongs in `protocols/enbrilion/` as `enbrilion_korone_233.holding_registry_map.csv` (and an input map if the document uses input registers). Keep read-only status rows separate from writable setpoints, and do not enable writes to charge or discharge power until you have confirmed the control mode that the unit expects.

---

## 6. Source Documents

- Eniris (SmartgridOne) controller documentation, [Enbrilion Inverters](https://docs.eniris.io/en/Controller/Devices/PV-hybrid-and-battery-inverters/Enbrilion) (supported interfaces, curtailment, RS485 wiring)
- Sofar EMS manual, [Enbrilion Inverters](https://manual-sofar.eniris.be/en/Controller/Devices/PV-hybrid-and-battery-inverters/Enbrilion) (the same device list, with reactive power control shown as not supported and the RS485 addressing advice)
- EnBrilion, [KorONE 233 / 466 brochure](https://easyfairsassets.com/sites/139/2025/01/EnBrilion-KorONE233-466-final.pdf) (system architecture, 120 kW PCS, 233 kWh cluster, scalability)
- EnBrilion, [Product catalogue 2025](https://www.enbrilion.com/_files/ugd/2c4e33_baf030b536bd48ef921bcc97b158e2b5.pdf?index=true) (current cabinets and their communication protocols)
- EnBrilion, [Energy Storage Systems](https://www.enbrilion.com/products/energystoragesystems) (company and product overview)
- `protocols/enbrilion/enbrilion_korone_233.json`
