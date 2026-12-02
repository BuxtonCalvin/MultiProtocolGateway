# Sunwoda SunESS-H - MQTT Integration Guide

> **Supported Models:** Sunwoda SunESS-5H, 10H, 15H and 20H hybrid energy storage systems (`sunwoda_energy_meter`, stub)
> **Protocol:** Modbus RTU over RS485 (PCS communication port)
> **Status:** **Stub only.** No register map is included yet: Sunwoda does not publish one. This page records the connection settings so the device can be probed and a map built

---

## Table of Contents

1. [Overview](#1-overview)
2. [Connection Settings](#2-connection-settings)
3. [Wiring](#3-wiring)
4. [Inverter Configuration](#4-inverter-configuration)
5. [Why There Is No Register Map](#5-why-there-is-no-register-map)
6. [Building a Map](#6-building-a-map)
7. [Source Documents](#7-source-documents)

---

## 1. Overview

SunESS-H systems expose an external EMS port, the PCS communication port, that carries RS485 (Modbus RTU) and CAN. Up to three cabinets can be paralleled; only the master cabinet answers on the EMS port. The SunESS-H is a home energy storage system, not a standalone energy meter, so the stub name `sunwoda_energy_meter` does not describe the product that this port belongs to.

---

## 2. Connection Settings

| Setting | Value |
| --- | --- |
| Protocol | Modbus RTU |
| Baud | Sources disagree: 9600 or 19200 in one revision of the Eniris documentation, 57600 in another. The protocol file keeps 9600 |
| Data bits, parity, stop bits | 8, none, 1 |
| Slave ID | 1 |

Check the baud rate in the PowerLite app (PCS settings). Try the three values above if the first does not answer.

---

## 3. Wiring

The PCS port is an RJ45 on the right side of the SunESS Control Module, labeled "PCS Communication (RS485/CAN)". Only two pins carry RS485:

| Pin | Function |
| --- | --- |
| 1 | RS485 A |
| 2 | RS485 B |

Pins 4 and 5 are CAN, and 7 and 8 are wake-up. Use shielded twisted pair (24-18 AWG), ground the shield at one end only, and fit a 120 ohm termination resistor on COM1 of the master unit. In a parallel system, connect the EMS to the master cabinet only.

---

## 4. Inverter Configuration

In the PowerLite app (Bluetooth or Wi-Fi), open the device settings, then PCS Setting, and select the protocol **Default (INV-08)**. This enables the standard SunESS RS485/CAN protocol and is required for any EMS communication.

---

## 5. Why There Is No Register Map

The Eniris documentation states that the actual SunESS register maps are not included in the manufacturer manual and must be requested from Sunwoda or from the inverter or EMS vendor. I could not find a public register document, and the register layout is not guessed here.

---

## 6. Building a Map

1. Wire and configure the port as above, then add a `sunwoda_energy_meter` transport with the baud rate and slave ID that answer.
2. Use the [Live Analysis tool](../../README.md#live-device-analysis) to scan the holding and input registers and compare the values with the PowerLite app (state of charge, battery voltage and current, power).
3. If Sunwoda or your installer provides the register document, the map belongs in `protocols/sunwoda/` as `sunwoda_energy_meter.holding_registry_map.csv` (and an input map if the document uses input registers).

---

## 7. Source Documents

- Eniris (SmartgridOne) controller documentation, Sunwoda SunESS page (connection settings, RJ45 pinout, PCS protocol setting)
- `protocols/sunwoda/sunwoda_energy_meter.json`
