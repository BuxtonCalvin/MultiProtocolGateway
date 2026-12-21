# Energreen Stor - MQTT Integration Guide

> **Supported Models:** Energreen Stor (`energreen_stor`); the Eniris page also lists PV Max and Hybrid types, without interface ticks
> **Protocol:** Modbus TCP or RS485 (per the Eniris documentation)
> **Status:** **Stub only.** No register map is included yet: none is published. This page records what is publicly known so the device can be probed and a map built

---

## Table of Contents

1. [Overview](#1-overview)
2. [Connection Settings](#2-connection-settings)
3. [Why There Is No Register Map](#3-why-there-is-no-register-map)
4. [Building a Map](#4-building-a-map)
5. [Source Documents](#5-source-documents)

---

## 1. Overview

Energreen is listed by Eniris as a maker of PV hybrid and battery inverters with three device types: Stor, PV Max and Hybrid. Only Stor has its interfaces ticked (Modbus TCP, RS485 and curtailment); PV Max and Hybrid have no ticks. No register document, manual or datasheet for any of them turned up, and no vendor site with Modbus information was found, so the manufacturer behind the brand is not identified here. The Eniris wiring sentence on this page names Dyness inverters, which looks like a copy from the Dyness page, so it is not used.

---

## 2. Connection Settings

| Setting | Value |
| --- | --- |
| Modbus TCP (Ethernet) | Supported, per the Eniris documentation |
| RS485 | Supported, per the Eniris documentation |
| Curtailment | Supported, per the Eniris documentation |
| Baud, parity, stop bits, slave ID | Not published. The protocol file carries 9600 baud as a placeholder that no source confirms |

Eniris gives these settings for the Stor:

1. Device > Powerhouse Settings: enable "Modbus TCP Server Enable".
2. System > the three dots next to the installation namespace > System Settings > Operational Mode: select "Remote EMS Mode".
3. In the same System Settings, under Operational Parameters, disable "Export Limitation" and "Import Limitation" and set "Grid Connection Point Reserve Power Control Method" to "Power Per Phase".

The Modbus TCP port and unit ID are not given. The "Powerhouse" menu names suggest that the inverter exposes its Modbus TCP server through its own app or portal.

There is no common industry convention for naming RS485 A and B, so if the unit does not answer over RS485, swap the two data wires before changing any other setting (see the [A/B wire reversal](Readme.md#ab-wire-reversal) section of the device index).

---

## 3. Why There Is No Register Map

No public register document exists for this device. The searches covered the manufacturer, the Eniris and Sofar EMS controller documentation, community forums and general Modbus map repositories. The Eniris pages are written for installers and give no register addresses (see [Eniris.md](Eniris.md)). MPG does not guess at a layout.

---

## 4. Building a Map

1. Ask the manufacturer or your installer for the Modbus point table for the exact model and firmware.
2. Configure the interface as above and add a `energreen_stor` transport with the settings that answer.
3. Use the [Live Analysis tool](../../README.md#live-device-analysis) to scan the holding and input registers and compare the values with the vendor app or portal (state of charge, power, voltage and status).
4. When you have a register document, the map belongs in `protocols/energreen/` as `energreen_stor.holding_registry_map.csv` (and an input map if the document uses input registers). Keep read-only status rows separate from writable setpoints.

---

## 5. Source Documents

- Eniris controller documentation, [Energreen Inverters](https://docs.eniris.be/en/Controller/Devices/PV-hybrid-and-battery-inverters/Energreen) (supported device types, interfaces, curtailment, the Powerhouse and Remote EMS Mode settings)
- Sofar EMS manual, [Energreen](https://manual-sofar.eniris.be/en/Controller/Devices/PV-hybrid-and-battery-inverters/Energreen) (the same device list and settings)
- `protocols/energreen/energreen_stor.json`
