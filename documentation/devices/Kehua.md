# Kehua — MQTT Integration Guide

> **Supported Models:** BCS1725K-B-HUD power conversion system  
> **Protocol:** Modbus RTU / TCP  
> **Status:** Stub protocol only — **no public register map was found**

---

## MPG Configuration

```ini
[transport.kehua]
transport = modbus_rtu
protocol_version = kehua_bcs1725k_b_hud
port = /dev/ttyUSB0
baudrate = 9600
address = 1
```

## What is known

A third-party compatibility list names Modbus RTU and TCP for the BCS1250K to BCS1725K-B-HUD range. It gives no registers. Eniris gives serial settings for Kehua string inverters, which may not apply to this product.

The stub reads no registers. Ask Kehua or your integrator for the PCS Modbus document, or see [Analyze](../usage/Analyze.md). Do not use a string inverter register list on this PCS.


## Sources

- [Elum compatibility list](https://3981853.fs1.hubspotusercontent-na1.net/hubfs/3981853/Website%20resources%20downloads/Elum_Compatibility-List_ENG_V05.04.2023.pdf)
- [Eniris Kehua page](https://docs.eniris.com/en/Controller/Devices/PV-hybrid-and-battery-inverters/Kehua)
