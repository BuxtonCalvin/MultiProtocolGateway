# Dyness (EC100 cabinet) — MQTT Integration Guide

> **Supported Models:** EnerCore EC100 100 kWh commercial and industrial storage cabinet (`dyness_ec100`)  
> **Protocol:** Modbus RTU over RS485 or Modbus TCP, as reported by integrators; the register layout is not public  
> **Status:** Stub protocol only — **no register map is available**

---

## Why there is no register map

Dyness does not publish the Modbus register table for its commercial and industrial (C&I) storage cabinets. Integrators work from a Dyness document called the *EMS Quick Adaptation Manual - modbus protocol*, which is supplied on request and is not available on the web. The cabinet user manuals do not contain it either: the DH100F manual (version 1.1, September 2024) says only that the EMS "is adjustable to multiple protocol" and lists the ports, with no register addresses.

A register map written without that document would be guesswork, and the public fragments that do exist describe other cabinets and are not safe to reuse:

- Eniris lists the EC100 (100 kWh) as supported over Modbus TCP and RS485 with curtailment, but publishes no register addresses for it. Its port and serial table covers only the LS, HT-A and DH800Y models, and states that the cabinet models "are not interchangeable merely because both are Dyness systems".
- Eniris describes a custom V7.1 driver for the DH200Y. The only addresses it names are reserved holding registers 140, 706 and 707 and a cabinet on/off register at 700 that is never written, and it says operating mode 4 means Remote. It adds that the DH200Y C260 / DH261Y uses a different protocol. None of this is tied to the EC100.
- Teleport supports the DH200F, DH100F and DH200Y but not the EC100, and refers to the same unpublished manual.

MPG therefore does not guess. A map can be built from the Dyness EMS Modbus protocol document supplied by Dyness or your installer, or from register dumps taken from a real cabinet with the [Live Analysis tool](../usage/Analyze.md).

## What is publicly known

| Item | Value | Source |
| --- | --- | --- |
| Interfaces | Modbus TCP and RS485 | Eniris (EC100) |
| Remote control | Set Setting > EMS > RunSet > Control mode to **Remote**; the cabinet does not switch itself | Teleport, Eniris, DH100F manual |
| RS485 defaults on DH-series cabinets | Address 1, 8 data bits, 1 stop bit, no parity, **115200 bps** | Teleport (DH200F, DH100F, DH200Y) |
| Modbus TCP port | 502 on the DH800Y | Eniris |
| Active power setpoint resolution | 100 W | Teleport |
| Energy reporting | State of charge in percent; no available-energy value in kWh | Teleport |

These values come from other DH-series cabinets, not from an EC100. Check them on the cabinet's HMI before relying on them.

The stub's `baud` of 9600 is a placeholder and does not match the 115200 bps default reported for the cabinets. A Modbus RTU transport using the stub reads no registers.

## Related devices in MPG

- Dyness high-voltage batteries that speak the Pylon CAN protocol are covered by `pylon_hv_can`, see [Pylon.md](Pylon.md).
- The DH100F manual lists an optional anti-backflow meter, either an ADL400-C or an Acrel DTSD1352, wired to the cabinet's COM6 RS485 port. MPG has a map for the DTSD1352 (`acrel_dtsd1352_c`, see [Acrel.md](Acrel.md)), but that meter is on the cabinet's own RS485 bus, so do not add a second master to it.

## MPG Configuration (stub)

```ini
[transport.dyness]
transport = modbus_rtu
protocol_version = dyness_ec100
port = /dev/ttyUSB0
baudrate = 115200
address = 1
```

Adjust the baud rate and address to the values on the cabinet's HMI. To capture traffic against a real unit, see the stub-protocol guide in `documentation/usage/Analyze.md`.

## Sources

- Eniris, [Dyness](https://docs.eniris.com/en/Controller/Devices/PV-hybrid-and-battery-inverters/Dyness)
- Teleport, [Dyness](https://teleport.withthegrid.com/installation-guide/asset-library/battery/dyness/)
- Dyness, [DH100F User Manual V1.1](https://dyness.com/Public/Uploads/uploadfile/files/20241023/DynessDH100FUserManualV1.120240918EN.pdf)
- `protocols/dyness/dyness_ec100.json`
