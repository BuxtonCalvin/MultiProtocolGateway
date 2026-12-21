# Enerlution HYTH - MQTT Integration Guide

> **Supported Models:** Enerlution HYTH 5-15 kW hybrid inverter (`enerlution_hyth`)
> **Protocol:** Modbus RTU over RS485 (per the Eniris documentation)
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

Enerlution is listed by Eniris with one device type, the HYTH 5-15 kW. The Eniris and Sofar EMS documentation says it is read over RS485 only, with no Modbus TCP and no curtailment. No register document, manual or datasheet was found, and no community project that reads an HYTH was found either. The stub's 9600 baud is kept as a placeholder that no source confirms.

---

## 2. Connection Settings

| Setting | Value |
| --- | --- |
| Modbus TCP (Ethernet) | Not supported, per the Eniris documentation |
| RS485 | Supported, per the Eniris documentation |
| Curtailment | Not supported, per the Eniris documentation |
| Baud, parity, stop bits, slave ID | Not published. The protocol file carries 9600 baud as a placeholder that no source confirms |

Eniris gives no serial settings or register addresses for the HYTH. Read the baud rate, parity and address from the inverter display or app before polling. Eniris advises keeping the factory defaults and a unique RS485 address for each device, starting at 1.

There is no common industry convention for naming RS485 A and B, so if the unit does not answer over RS485, swap the two data wires before changing any other setting (see the [A/B wire reversal](Readme.md#ab-wire-reversal) section of the device index).

---

## 3. Why There Is No Register Map

No public register document exists for this device. The searches covered the manufacturer, the Eniris and Sofar EMS controller documentation, community forums and general Modbus map repositories. The Eniris pages are written for installers and give no register addresses (see [Eniris.md](Eniris.md)). MPG does not guess at a layout.

---

## 4. Building a Map

1. Ask the manufacturer or your installer for the Modbus point table for the exact model and firmware.
2. Configure the interface as above and add a `enerlution_hyth` transport with the settings that answer.
3. Use the [Live Analysis tool](../../README.md#live-device-analysis) to scan the holding and input registers and compare the values with the vendor app or portal (state of charge, power, voltage and status).
4. When you have a register document, the map belongs in `protocols/enerlution/` as `enerlution_hyth.holding_registry_map.csv` (and an input map if the document uses input registers). Keep read-only status rows separate from writable setpoints.

---

## 5. Source Documents

- Eniris controller documentation, [Enerlution Inverters](https://docs.eniris.be/en/Controller/Devices/PV-hybrid-and-battery-inverters/Enerlution) (supported device, RS485-only wiring)
- Sofar EMS manual, [Enerlution Inverters](https://manual-sofar.eniris.be/en/Controller/Devices/PV-hybrid-and-battery-inverters/Enerlution) (the same device list, with no Modbus TCP, no curtailment and no reactive power control)
- `protocols/enerlution/enerlution_hyth.json`
