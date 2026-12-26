# Hypontech — MQTT Integration Guide

> **Supported Models:** HPK, HPS and HPT on-grid inverters  
> **Protocol:** Modbus RTU over RS485  
> **Status:** Read-only community map, not tested on hardware

---

## MPG Configuration

```ini
[transport.hypontech]
protocol_version = hypontech_pv_ongrid_inverter_1_phase
transport = modbus_rtu
port = /dev/ttyUSB0
baudrate = 9600
address = 1
```

Use the Modbus address set on your inverter.

## What the map covers

Identity, output power, energy, PV strings, grid values and fault codes, read with FC03. On a single-phase unit, expect the L2 and L3 rows to read zero. Power control is not mapped.

## Sources

- [ha-hypon-inverter](https://github.com/Szajerxyz/ha-hypon-inverter), which cites Hypontech Modbus protocol V1.5
