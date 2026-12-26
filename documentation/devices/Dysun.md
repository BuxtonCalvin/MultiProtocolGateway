# Dysun (Hybrid inverter) — MQTT Integration Guide

> **Supported Models:** Dysun Hybrid inverters (`dysun_hybrid_inverter`) and FlexAmp One (`dyson_flex_amp_one`)  
> **Protocol:** Modbus RTU over RS485 or Modbus TCP, as reported by integrators; the register layout is not public  
> **Status:** Stub protocol only — **no register map is available**

---

## Why there is no register map

No Dysun protocol document is published. The Eniris integration guide, which is the only public technical page found for these inverters, gives wiring and serial settings and a short description of the control modes, but no register addresses, data types or units. No Dysun manual, community map or forum post with a register table was found either.

Many Chinese hybrid inverters share a generic OEM Modbus document, but nothing found ties Dysun to any one of them, and the layouts differ from brand to brand. A register table borrowed from the wrong one would publish wrong values, so MPG does not guess. A map can be built from a protocol document supplied by Dysun or your installer, or from register dumps taken from a real inverter with the [Live Analysis tool](../usage/Analyze.md).

## What is publicly known

| Item | Value |
| --- | --- |
| Dysun Hybrid interfaces | Modbus TCP and RS485 |
| Modbus TCP | Port 502, unit ID 1-247 (default 1), inverter LAN port |
| RS485 serial settings | 9600 baud by default or as set in the inverter menu, 8 data bits, no parity, 1 stop bit |
| RS485 address | 1-247, set in the inverter menu; every device on the bus needs a unique address |
| Hybrid battery control | Charge mode takes a charge current in amperes; discharge mode takes a discharge power as a percentage; with control disabled the inverter returns to autonomous operation |
| Control status | Eniris marks the Dysun Hybrid control features as experimental and not validated on live hardware |
| PV curtailment | Not available on the Dysun Hybrid |
| FlexAmp One 3.6K, 5K, 8K, 10K, 12K | RS485 only, 9600 baud, 8N1, with PV curtailment in 1 W steps; a separate series with its own stub, `dyson_flex_amp_one` |

All of this comes from Eniris; none of it has been tested with MPG.

## FlexAmp One (`dyson_flex_amp_one`)

A second search (December 2026) found no register table, vendor manual or community map for the FlexAmp One 3.6K to 12K. It is RS485 only, 9600 8N1, address 1-247. The protocol file is named `dyson_flex_amp_one`; use that name in `protocol_version`.

## MPG Configuration (stub)

```ini
[transport.dysun]
transport = modbus_rtu
protocol_version = dysun_hybrid_inverter
port = /dev/ttyUSB0
baudrate = 9600
address = 1
```

The stub reads no registers, so the transport will connect but publish nothing. Set the address and baud rate to match the inverter menu. To capture traffic against a real unit, see the stub-protocol guide in `documentation/usage/Analyze.md`.

## Sources

- Eniris, [Dysun Energy](https://docs.eniris.com/en/Controller/Devices/PV-hybrid-and-battery-inverters/Dysun)
- `protocols/dysun/dysun_hybrid_inverter.json`
- `protocols/dysun/dyson_flex_amp_one.json`
