# Autarco — MQTT Integration Guide

> **Supported Models:** OX-series on-grid inverters; S2 hybrid inverters (S2.MH3600, S2.LH6000, S2.LH6000-MII, S2.LH10000-MI, S2.LQH15000, S2.LQH20000)  
> **Protocol:** Modbus RTU over RS485 (hybrids also Modbus TCP through the Autarco LAN stick)  
> **Status:** Stub protocol only — **no Autarco-published register map is available**

---

## Why there is no register map

Autarco does not publish a Modbus register map, and no community project documents an Autarco-specific one. Public sources instead report that the inverters are Solis (Ginlong) designs sold under the Autarco name:

- A Dutch distributor told a Home Assistant user that an Autarco inverter "is simply a Solis inverter" and pointed to the Solis Modbus register documentation. A second user confirmed the unit appears to be a rebadged Solis with a standard Modbus interface.
- A public bridge project reads an Autarco-branded inverter over RS485 using Solis register 3004 (active power) and describes it as speaking Solis/Ginlong Modbus RTU.
- Eniris lists the Autarco grid-tie meter beside the Solis one.

None of this comes from Autarco, and it has not been checked model by model. MPG therefore does not copy a Solis map into the Autarco folder yet. MPG already ships `solis_string` and `solis_hybrid` maps (see [Solis.md](Solis.md)); a first reading of an Autarco unit with the Analyze page would show whether either one matches.

## Bus settings

| Item | Value | Source |
| --- | --- | --- |
| Interface | RS485, Modbus RTU | Eniris |
| Default address | 1 (changeable on the inverter display) | Eniris |
| Factory baud rate | 9600 bps | Solar-Log |
| OX-series ports | COM2 and COM3 behind the cover: two RJ45 sockets and one RS485 terminal block | Eniris |
| Hybrid Modbus TCP | Needs the S2.LAN.STICK.D with firmware 100101B0 | Eniris |

One user reports that the single proprietary 4-pin COM port on an older unit is shared with the WiFi stick, so the stick must be removed to free it (RS485 A and B on pins 3 and 4, ground on pin 2). Give every device on the bus a unique address and keep the factory baud rate, parity and stop bits.

## MPG Configuration (stub)

```ini
[transport.autarco]
transport = modbus_rtu
protocol_version = autarco_s2_mh3600
port = /dev/ttyUSB0
baudrate = 9600
address = 1
```

The stub reads no registers. To compare an Autarco unit against the Solis maps, see the stub-protocol guide in `documentation/usage/Analyze.md`.

## Sources

- Eniris, [Autarco OX-series RS485 wiring](https://docs.eniris.com/en/Controller/Devices/PV-hybrid-and-battery-inverters/Autarco/On-grid/OX-series)
- Eniris, [Autarco Hybrid Inverters](https://docs.eniris.be/en/Controller/Devices/PV-hybrid-and-battery-inverters/Autarco/Hybrid)
- Eniris, [Solis Grid-Tied Energy Meter](https://docs.eniris.com/en/Controller/Devices/Energy-meter/Solis/grid%20tie)
- Home Assistant Community, [Extract data from Autarco Solar panels](https://community.home-assistant.io/t/extract-data-from-autarco-solar-panels/326955?page=4)
- spacebabies, [lametric-autarco-bridge](https://github.com/spacebabies/lametric-autarco-bridge)
- Solar-Log, [Components Connection Manual FW6.x](http://components.solar-log.com/api/documents/EN/SolarLog_Components_connection_manual.pdf), Autarco section
- `protocols/autarco/autarco_s2_mh3600.json`
