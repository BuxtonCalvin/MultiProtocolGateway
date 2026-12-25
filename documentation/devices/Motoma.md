# Motoma Inverters - MQTT Integration Guide

> **Supported Models:** Motoma Elite 8 kW / 12 kW, Axpert-based inverters (`motoma_elite_inverter`)  
> **Protocol:** Modbus RTU through the optional Voltronic Modbus Card  
> **Status:** Stub only. No public Modbus register map was found (searched December 2026)

---

## Table of Contents

1. [What Was Found](#1-what-was-found)
2. [Motoma Batteries](#2-motoma-batteries)
3. [Contributing a Map](#3-contributing-a-map)
4. [Source Documents](#4-source-documents)

---

## 1. What Was Found

- Motoma's own manuals cover rebadged Voltronic products (Axpert MAX Twin, InfiniSolar V IV WP Elite, InfiniSolar WP II).
- Eniris lists the Elite inverter with RS485 and says a Modbus Card in the intelligent slot is required.
- Voltronic describes the Modbus Card as Modbus RTU with read and write holding registers, 2400 to 19200 baud and selectable parity. No register table is published with it.
- The RS485 pins on the inverter's BMS port are for the battery, not for monitoring.

---

## 2. Motoma Batteries

The InfiniSolar Elite manual has the inverter talk to the battery as `LIB` (the vendor's RS485 protocol) or `PYL` (Pylontech). If you want battery data, see [Voltronic.md](Voltronic.md) and [Pylon.md](Pylon.md) and confirm which protocol your pack uses.

---

## 3. Contributing a Map

If you own one, follow [Analyze.md](../usage/Analyze.md): create a protocol and a scraper, run the Live Analysis tool, and compare the values with the device display. A vendor register document is welcome as a pull request.

---

## 4. Source Documents

- [Motoma InfiniSolar V IV WP Elite manual](https://motoma.cn/wp-content/uploads/2025/10/MOTOMA-Infinisolar-V-IV-WP-ELITE.pdf)
- [Eniris, Motoma](https://docs.eniris.com/en/Controller/Devices/PV-hybrid-and-battery-inverters/Motoma)
- [Voltronic Power Modbus Card](https://voltronicpower.com/en-US/Product/Detail/Modbus-Card)
- `protocols/motoma/motoma_elite_inverter.json`
