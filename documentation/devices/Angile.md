# Angile — MQTT Integration Guide

> **Supported Models:** AE10K-H-T, AESCB20 and AES5.1-M (as listed by Eniris)  
> **Protocol:** RS485  
> **Status:** Stub only. **No public register map was found** (searched December 2026)

---

## What is known

Eniris lists RS485 support for these models and no Modbus TCP. Connect through the inverter's D-B/485 port: pin 5 is A and pin 4 is B. No registers are published.

The stub protocol is `angile_angile`.

## Contributing a map

Ask Angile for the Modbus protocol document, or see [Analyze](../usage/Analyze.md) and compare the values with the display.

## Sources

- [Eniris: Angile](https://docs.eniris.com/en/Controller/Devices/PV-hybrid-and-battery-inverters/Angile)
- [Angile Energy](https://www.angile-energy.com/products/single-phase-residential-hybrid-inverter.html)
