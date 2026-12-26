# Chisage — MQTT Integration Guide

> **Supported Models:** JUP hybrid inverters  
> **Protocol:** Modbus RTU over RS485, 8N1  
> **Status:** Read-only map from the vendor's register list, not tested on hardware

---

## MPG Configuration

```ini
[transport.chisage]
protocol_version = chisage_jup
transport = modbus_rtu
port = /dev/ttyUSB0
baudrate = 9600
address = 1
```

## What the map covers

Real-time data, energy counters and main settings, read with FC03. Battery current and power are positive while discharging. Grid power is positive while buying.

Settings are read-only, because the vendor writes them through a separate 5000 block. Time-of-use tables, history and debug data are not mapped.

## Sources

- Chisage `Jup Modbus Protocol V1.0.5`, republished in [chisage-jup-esphome](https://github.com/SipT1k/chisage-jup-esphome)
