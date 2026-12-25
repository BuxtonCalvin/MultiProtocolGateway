# Janitza — MQTT Integration Guide

> **Supported Models:** RMU 301-CBM (UMG 103-CBM address list)  
> **Protocol:** Modbus RTU over RS485, 8N2  
> **Status:** Map from the manufacturer's address list, not tested on hardware

---

## MPG Configuration

```ini
[transport.janitza]
transport = modbus_rtu
protocol_version = janitza_rmu_301_cbm
port = /dev/ttyUSB0
baudrate = 9600
address = 1
stopbits = 2
```

## What the map covers

Voltages, currents, powers, power factor, frequency, THD, energy counters, transformer ratings and device identity. Float values already include the transformer ratios.

The distributor fortop publishes the Janitza UMG 103-CBM address list as the list for the RMU 301-CBM. Confirm a few readings against the meter display. Mean, minimum, maximum and harmonic tables are not mapped.


## Sources

- Janitza, [UMG 103-CBM Modbus address list 2.057.005.1.e](https://shop.fortop.nl/files/janitza-mal-umg103cbm-en_4413764469834.pdf)
- fortop, [RMU 301-CBM product page](https://shop.fortop.nl/nl/en/janitza-rmu-301-cbm-ja500191-universal-measuring-device-with-communication-5228002.html)
