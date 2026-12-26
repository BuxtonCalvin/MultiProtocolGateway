# Angile Inverters - MQTT Integration Guide

> **Supported Models:** AE10K-H-T, AESCB20, AES5.1-M (`angile`)  
> **Protocol:** Modbus RTU over RS485  
> **Status:** Stub only. No public Modbus register map could be obtained (searched December 2026)

---

## Table of Contents

1. [What Was Found](#1-what-was-found)
2. [Contributing a Map](#2-contributing-a-map)
3. [Source Documents](#3-source-documents)

---

## 1. What Was Found

| Item | Value (Eniris) |
| --- | --- |
| Port | D-B/485 on the inverter |
| Pinout | Pin 5 (blue-white) A, pin 4 (blue) B |
| Modbus TCP | Not supported |

Eniris gives no baud rate, address or registers.

---

## 2. Contributing a Map

If you own one, follow [Analyze.md](../usage/Analyze.md): create a protocol and a scraper, run the Live Analysis tool, and compare the values with the device display. A vendor register document is welcome as a pull request.

---

## 3. Source Documents

- [Eniris: Angile](https://docs.eniris.com/en/Controller/Devices/PV-hybrid-and-battery-inverters/Angile)
- [Angile Energy](https://www.angile-energy.com/products/single-phase-residential-hybrid-inverter.html)
