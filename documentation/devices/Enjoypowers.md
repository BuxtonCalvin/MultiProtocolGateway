# EnjoyPowers PCS - MQTT Integration Guide

> **Supported Models:** EnjoyPowers PCS cabinet (`enjoypowers_pcs`)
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

EnjoyPowers is listed by Eniris with one device type, a PCS (power conversion system) cabinet for battery storage. The Eniris page supports Modbus TCP, RS485 and curtailment, shows a warning for use together with a Poweroad BMS, and tells the installer to put the cabinet in remote control mode. The text of the warning and the remaining configuration steps were not available in the pages that could be read. No register document, manual or datasheet was found.

---

## 2. Connection Settings

| Setting | Value |
| --- | --- |
| Modbus TCP (Ethernet) | Supported, per the Eniris documentation |
| RS485 | Supported, per the Eniris documentation |
| Curtailment | Supported, per the Eniris documentation |
| Baud, parity, stop bits, slave ID | Not published. The protocol file carries 9600 baud as a placeholder that no source confirms |

Eniris gives no serial settings, Modbus TCP port, unit ID or register addresses. Put the cabinet in remote control mode before expecting any control, and check the Eniris page for the Poweroad BMS warning before pairing the PCS with that BMS.

There is no common industry convention for naming RS485 A and B, so if the unit does not answer over RS485, swap the two data wires before changing any other setting (see the [A/B wire reversal](Readme.md#ab-wire-reversal) section of the device index).

---

## 3. Why There Is No Register Map

No public register document exists for this device. The searches covered the manufacturer, the Eniris and Sofar EMS controller documentation, community forums and general Modbus map repositories. The Eniris pages are written for installers and give no register addresses (see [Eniris.md](Eniris.md)). MPG does not guess at a layout.

---

## 4. Building a Map

1. Ask the manufacturer or your installer for the Modbus point table for the exact model and firmware.
2. Configure the interface as above and add a `enjoypowers_pcs` transport with the settings that answer.
3. Use the [Live Analysis tool](../../README.md#live-device-analysis) to scan the holding and input registers and compare the values with the vendor app or portal (state of charge, power, voltage and status).
4. When you have a register document, the map belongs in `protocols/enjoypowers/` as `enjoypowers_pcs.holding_registry_map.csv` (and an input map if the document uses input registers). Keep read-only status rows separate from writable setpoints.

---

## 5. Source Documents

- Eniris controller documentation, [EnjoyPowers](https://docs.eniris.be/en/Controller/Devices/PV-hybrid-and-battery-inverters/EnjoyPowers) (supported device, interfaces, curtailment, remote control mode, the Poweroad BMS warning)
- `protocols/enjoypowers/enjoypowers_pcs.json`
