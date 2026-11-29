# Ampowr — MQTT Integration Guide

> **Supported Models:** AmpiHome (single-phase, three-phase and hybrid)  
> **Protocol:** Modbus RTU over RS485 (hybrid also Modbus TCP)  
> **Status:** Stub protocol only — **no register map is available**

---

## Why there is no register map

Ampowr does not publish a Modbus register map for the AmpiHome. Public searches found only marketing material and a datasheet, and no community project (evcc, Home Assistant, ioBroker) has one. Ampowr's API appears to be under NDA and tightly controlled, so a map can only be built from a document supplied by Ampowr or an installer.

The Eniris documentation lists the AmpiHome next to Sofar hybrids, which suggests a Sofar-based design, but no source confirms that the register layouts match, so MPG does not reuse a Sofar map.

## Default bus addresses

| Interface | Default address | Where it lives in `ampowr_ampihome.json` |
| --- | --- | --- |
| Modbus RTU (RS485) | 247 | The `address` setting |
| Modbus TCP | 255 | The `note` text |

The `address` value is informational for now: the Modbus transports take the unit address from `config.cfg`, so set `address = 247` in your transport section.

## Connecting a unit

Eniris documents this for the single-phase AmpiHome. In the ESS Link app open My, My Device, the device's Comm No. and Parameter Settings, set Working Mode to "Timed Charge Mode (C&D)", then under Advanced set "BMS1 RS485 Multiplexing" to "Slave Secondary Port". Give every device on the RS485 bus a unique address and keep the factory baud rate, parity and stop bits.

## MPG Configuration (stub)

```ini
[transport.ampowr]
transport = modbus_rtu
protocol_version = ampowr_ampihome
port = /dev/ttyUSB0
baudrate = 9600
address = 247
```

The stub reads no registers. To use the Analyze page against a real unit, see the stub-protocol guide in `documentation/usage/Analyze.md`.

## Sources

- Eniris, [Ampowr inverters](https://docs.eniris.be/Devices/PV-hybrid-and-battery-inverters/Ampowr/)
- `protocols/ampowr/ampowr_ampihome.json`
