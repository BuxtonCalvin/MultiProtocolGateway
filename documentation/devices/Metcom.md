# Metcom Meters - MQTT Integration Guide

> **Supported Models:** MCS301 (`metcom_mcs301`)  
> **Protocol:** DLMS/COSEM natively; Modbus through the COM350 or COM450 module  
> **Status:** Stub only. No public Modbus register map was found (searched December 2026)

---

## Table of Contents

1. [What Was Found](#1-what-was-found)
2. [Contributing a Map](#2-contributing-a-map)
3. [Source Documents](#3-source-documents)

---

## 1. What Was Found

- The MCS301 product manual lists OBIS codes, not Modbus registers.
- Modbus TCP needs the COM350 module; Modbus RTU needs the COM450 module (Teleport installation guide).
- The OBIS codes cannot be turned into Modbus addresses without the module's mapping document.

---

## 2. Contributing a Map

If you own one, follow [Analyze.md](../usage/Analyze.md): create a protocol and a scraper, run the Live Analysis tool, and compare the values with the device display. A vendor register document is welcome as a pull request.

---

## 3. Source Documents

- [MCS301 product manual V2.5](http://www.energyms.it/assets/pdf/MCS301_Manual_EN_V25.pdf)
- [Teleport installation guide, Metcom](https://teleport.withthegrid.com/installation-guide/asset-library/metering/metcom/)
- `protocols/metcom/metcom_mcs301.json`
