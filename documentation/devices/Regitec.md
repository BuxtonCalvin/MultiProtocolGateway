# Regitec — MQTT Integration Guide

> **Supported Models:** Hybrid inverters  
> **Protocol:** `regitec_hybrid_inverter` (descriptor only)  
> **Status:** No register map: none has been published

---

## What was found

Eniris documents Regitec hybrid inverters on Modbus TCP and RTU at 9600 baud, without registers. The hybrid-inverter protocol documents the search returned are not identified as Regitec's, so none was copied into a map.

## How to help

If Analyze shows registers around 33000, compare them with the maps in [Solis.md](Solis.md) as a lead only, and keep writes disabled.

Run [Analyze](../usage/Analyze.md) against the device, and compare the results with its display before naming registers.

## Sources

- [Eniris: Regitec](https://docs.eniris.com/en/Controller/Devices/PV-hybrid-and-battery-inverters/Regitec)
