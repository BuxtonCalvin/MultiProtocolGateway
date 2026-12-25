# Pilot — MQTT Integration Guide

> **Supported Models:** SPM33 three-phase multifunction power meter  
> **Protocol:** `pilot_spm33` (Modbus RTU)  
> **Status:** Built from the manufacturer's manual; not yet tested on hardware

---

## Wiring and settings

RS485: terminal 13 is A(+), terminal 12 is B(-), terminal 14 is the shield. 8N1 at 4800, 9600 or 19200 baud, address 1-247. Match the baud rate to the meter; the manual's screens show 4800.

## MPG configuration

```ini
[transport.spm33]
transport = modbus_rtu
protocol_version = pilot_spm33
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
```

## Scaling

The CT ratio (register 40202) is read once per connection, and current and power rows are multiplied by it. Set it on the meter before connecting. Grid and generator energies are primary values. The manual does not say which side the total energy rows use, so compare them with the display when the CT ratio is not 1.

Demand and harmonic-order registers are not mapped. THD rows are read disabled. Relay control and energy clearing are not mapped.

## Sources

- Pilot, [SPM33 Installation and Operation Manual V2.0](https://www.manualslib.com/manual/1392351/Pilot-Communications-Spm33.html)
- [SPM33 manual V1.3](https://www.hrw.hk/upload/product/100/download/619b3958cafe9.pdf)
- [Pilot SPM32 offset list](https://www.aggsoft.com/modbus-data-logging/pilot.htm) (cross-check of addresses)
