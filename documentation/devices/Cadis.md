# Cadis AquaVision - MQTT Integration Guide

> **Supported Models:** AquaVision Control water monitoring and leak detection module (`cadis_aquavision`)  
> **Protocol:** Modbus RTU / Modbus TCP  
> **Status:** Stub only. No public Modbus register map could be obtained (searched December 2026)

---

## Table of Contents

1. [What Was Found](#1-what-was-found)
2. [Next Step](#2-next-step)
3. [Source Documents](#3-source-documents)

---

## 1. What Was Found

- This is a water monitoring module, not an energy device. It reads up to 5 pulse water meters and controls 3 valves.
- Cadis publishes a "Modbus v.1.4.0" document on the product page, but downloading it requires submitting an e-mail address.
- Eniris states that the RTU address is fixed at 1, with Modbus A on terminal D29 and B on D30.

---

## 2. Next Step

Request the Modbus v1.4.0 document from the product page. With it, a register map can be written directly.

---

## 3. Source Documents

- [Cadis AquaVision Control](https://www.cadis.eu/en/product/cadis-aquavision-control/)
- [Eniris, Cadis](https://docs.eniris.be/da/Controller/Devices/Water-meter/Cadis)
