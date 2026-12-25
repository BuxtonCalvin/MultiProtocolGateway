# Legrand — MQTT Integration Guide

> **Supported Models:** EMDX3 multifunction meter Cat. No. 146 69  
> **Protocol:** Modbus RTU over RS485  
> **Status:** Map from the manufacturer's table, not tested on hardware

---

## MPG Configuration

```ini
[transport.legrand]
transport = modbus_rtu
protocol_version = legrand_emdx3
port = /dev/ttyUSB0
baudrate = 9600
address = 1
```

## Before you start

Set baud rate, parity and address on the meter, and use the same values in MPG. The DIN energy meters (4 120 xx) use different tables, so this map does not apply to them.

## What the map covers

Voltages, currents, frequency, powers, power factor, energy counters, THD, module temperature and transformer settings. All rows are read-only. Event logs, histories, harmonics and output settings are not mapped. A value that is not available reads as all ones.


## Sources

- Legrand, [EMDX3 146 69 Modbus table v1.01](https://assets.legrand.com/pim/NP-FT-GT/146%2069%20-%20ModbusTable%20LGR%20EN%20v1.01.pdf)
