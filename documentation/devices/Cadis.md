# Cadis — MQTT Integration Guide

> **Supported Models:** AquaVision Control water monitoring module  
> **Protocol:** Modbus RTU (RS485) and Modbus TCP  
> **Status:** Stub only. The manufacturer's register document needs an email address to download

---

## What is known

The module reads up to 5 pulse water meters and controls 3 valves. Its Modbus RTU address is fixed at 1. For RS485, terminal D29 is A and D30 is B.

The stub protocol is `cadis_aquavision`.

## Getting the register map

Cadis offers `Modbus v1.4.0` on its product page in exchange for an email address. It was not requested for MPG. Download it, then contribute the map.

## Sources

- [Cadis AquaVision Control](https://www.cadis.eu/en/product/cadis-aquavision-control/)
- [Eniris: Cadis](https://docs.eniris.be/da/Controller/Devices/Water-meter/Cadis)
