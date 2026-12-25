# Renon Power — MQTT Integration Guide

> **Supported Models:** Xcellent and Xtreme HV batteries  
> **Protocol:** `renon_hv` (descriptor only)  
> **Status:** No register map: none has been published

---

## What was found

Renon publishes user manuals for its Xcellent and Xtreme HV batteries, which talk to inverters over CAN or RS485. The searches found no published register table, and nothing confirming which existing battery protocol, if any, a given model speaks.

## How to help

Check your manual for the inverter protocol selected on the battery. If it is Pylontech CAN or RS485, try the maps in [Pylon.md](Pylon.md), read-only, and verify the values.

Run [Analyze](../usage/Analyze.md) against the device, and compare the results with its display before naming registers.

## Sources

- [Xcellent series user manual](https://www.renonpower.com/uploadfile/2024/0518/20240518065317898.pdf)
- [Xtreme HV series user manual](https://www.renonpower.com/uploadfile/2024/0730/20240730055532909.pdf)
