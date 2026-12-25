# MidTeQ Inverters - MQTT Integration Guide

> **Supported Models:** PrimePower Hybrid, 10 kW (`midteq_primepower_hybrid`)  
> **Protocol:** Modbus RTU / Modbus TCP  
> **Status:** Stub only. No public Modbus register map was found (searched December 2026)

---

## Table of Contents

1. [What Was Found](#1-what-was-found)
2. [Contributing a Map](#2-contributing-a-map)
3. [Source Documents](#3-source-documents)

---

## 1. What Was Found

| Setting | Value (Eniris) |
| --- | --- |
| Interfaces | RS485 and Ethernet |
| Modbus RTU address | 247 |
| Modbus TCP address | 255 (1, 8 and 247 are also seen); enabled by default |
| Nominal power | 10 kW regardless of battery capacity |

Baud rate and parity are not stated.

---

## 2. Contributing a Map

If you own one, follow [Analyze.md](../usage/Analyze.md): create a protocol and a scraper, run the Live Analysis tool, and compare the values with the device display. A vendor register document is welcome as a pull request.

---

## 3. Source Documents

- [Eniris, MidTeQ](https://docs2.eniris.com/en/Controller/Devices/PV-hybrid-and-battery-inverters/MidTeQ)
- `protocols/midteq/midteq_primepower_hybrid.json`
