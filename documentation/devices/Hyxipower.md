# HYXiPower — MQTT Integration Guide

> **Supported Models:** HYX-H three-phase hybrid inverters (all-in-one ESS)  
> **Protocol:** Modbus RTU over RS485  
> **Status:** Community-derived map, not tested on hardware

---

## MPG Configuration

```ini
[transport.hyxipower]
transport = modbus_rtu
protocol_version = hyxipower_all_in_one_ess
port = /dev/ttyUSB0
baudrate = 115200
address = 1
```

## Wiring

Use the RS485 communication port: pin 5 is A and pin 6 is B.

## What the map covers

Input registers (FC04) hold measurements, BMS and meter data and energy counters. Holding registers (FC03) hold settings. 32-bit values are low word first. Versions, serial numbers and link settings are read once at connection.

- PV3 to PV10 energy counters are read disabled. Enable them if your inverter has those inputs.
- Time-of-use periods 2 to 7 are not mapped because their addresses are not published.
- Baud rate and Modbus address are read-only, because a wrong value ends communication.
- Several units and value tables are not published. The affected rows say so in their note.
- Check signs and scales against the inverter display before you automate anything or enable writes.


## Sources

- [MEOoms/Hyxi-all-in-one-HA-local-modbus-integration](https://github.com/MEOoms/Hyxi-all-in-one-HA-local-modbus-integration), which follows HYXiPower `RS485_MODBUS_Three-phase` V4.1
- [Eniris HYXiPower hybrid inverter page](https://docs.eniris.be/en/Controller/Devices/PV-hybrid-and-battery-inverters/HYXiPOWER/Hybrid%20Inverters)
