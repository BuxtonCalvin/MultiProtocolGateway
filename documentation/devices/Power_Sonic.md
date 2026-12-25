# Power-Sonic — MQTT Integration Guide

> **Supported Models:** PSL-CP, PSL-ES and PSL-HV lithium batteries  
> **Protocol:** `power_sonic` (descriptor only)  
> **Status:** No register map: none has been published

---

## What was found

Power-Sonic states that its communications-protocol ranges report voltage, current, temperature and state of charge to external systems. No public protocol document or register table was found.

## How to help

Ask Power-Sonic for the protocol document of your exact model. PSL-BT models use Bluetooth, which may or may not match an existing BLE transport.

Run [Analyze](../usage/Analyze.md) against the device, and compare the results with its display before naming registers.

## Sources

- [Power-Sonic PSL series](https://www.power-sonic.com/batteries/psl-series/)
- [PSL-ES-511000](https://www.power-sonic.com/product/psl-es-511000/)
