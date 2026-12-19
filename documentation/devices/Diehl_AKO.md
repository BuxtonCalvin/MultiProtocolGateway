# Diehl AKO (Platinum) — MQTT Integration Guide

> **Supported Models:** Platinum string inverters (formerly sold as Diehl AKO)  
> **Protocol:** Proprietary `DIEHL_AKO` serial protocol over RS485 — **not Modbus**  
> **Status:** Stub protocol only — **no register map is available**

---

## Why there is no register map

Diehl does not publish a protocol description for the Platinum inverters, and no open project documents one. Forum threads dating back to 2017 all ask for the same document and none received it. The inverters do not speak Modbus RTU or Modbus TCP, so a Modbus register table cannot exist for them. The `transport` value in `diehl_ako_platinum.json` is a placeholder from when the stub was created, and it is not correct for this hardware.

What is publicly known:

- Eniris states that Diehl AKO uses a non-Modbus protocol with automatic device recognition, so no per-inverter address is set. It lists RS485 and curtailment as supported, and Modbus TCP as not supported.
- Solar-Log lists the family as "Platinum (formerly Diehl Ako)" (firmware 3.1.2 and later) and notes that older inverters need a retrofit RS485 interface board.
- A user-supplied bus summary reports the protocol name `DIEHL_AKO`, 19200 bps, 8N1, default address 0 and a maximum of 31 devices per bus. This comes from a single forum post, not from Diehl.
- A 2026 reverse-engineering write-up of the Platinum 3100S captured the RS485 frames and could not crack the checksum (byte 15 of the response matches no standard sum, XOR or CRC). Its author concluded the protocol is deliberately obscure and fell back to the RS-232 service port, which an older community file (`RS_diehl.c`) describes. That file is a service-port decoder and is not a register table.
- A 2017 forum post mentions a Diehl-supplied "BusDLL" with Visual Basic source. No download location was found.

MPG therefore does not guess at frame layouts. A map (or a new serial transport for this protocol) can only be built from a document supplied by Diehl or an installer, or from the BusDLL source.

## Compatible models

The names below are the ones the public integration guides group under "Diehl AKO". None of them has been tested with MPG.

| Series | Models |
| --- | --- |
| Platinum S | 2100 S to 4601 S (including 3100 S) |
| Platinum TL / TLD | 3800 TLD, 3801 TLD, 4300 TL(D), 4800 TL(D), 5300 TL(D), 6300 TL(D), 7200 TL(D), 13000 TL(D), 16000 TL(D), 19000 TL(D), 22000 TL(D), 100 CTL, 125 CTL |
| Platinum TL3 | 11000 TL3, 13000 TL3, 17000 TL3, 22000 TL3 |
| Platinum R3-S | 5500 R3-S2B, 7000 R3-S2B, 8000 R3-S2B, 9000 R3-S2B |
| Platinum C | 100 CS, 100 CS-A 208, 100 CS-A 480 |

Diehl's own monitoring devices (PLATINUM PV Monitor, ViewMeter and WebMaster) connect to the same RS485 bus. Multi-inverter installations daisy-chain the inverters on RS485, with termination on the last unit.

## MPG Configuration (stub)

```ini
[transport.diehl_ako]
transport = modbus_rtu
protocol_version = diehl_ako_platinum
port = /dev/ttyUSB0
baudrate = 19200
```

The stub reads no registers, and a Modbus RTU transport will not get a valid reply from these inverters. To capture traffic against a real unit, see the stub-protocol guide in `documentation/usage/Analyze.md`.

## Sources

- Eniris, [Diehl-Ako](https://docs.eniris.com/en/Controller/Devices/PV-hybrid-and-battery-inverters/Diehl-Ako)
- Solar-Log, [Components Connection Manual FW6.x](http://components.solar-log.com/api/documents/EN/SolarLog_Components_connection_manual.pdf), Platinum (formerly Diehl Ako)
- steeman.be, [Reverse-Engineering the Platinum 3100S solar inverter's RS485 Protocol](https://www.steeman.be/posts/reverse-engineering-platinum-inverter-rs485/)
- Solaranzeige forum, [Diehl Platinum Wechselrichter](https://solaranzeige.de/phpBB3/viewtopic.php?t=1459)
- Photovoltaikforum, [Diehl Platinum RS485 - Daten auslesen (Protokoll)](https://www.photovoltaikforum.com/thread/119781-diehl-platinum-rs485-daten-auslesen-protokoll/)
- smart-dog.eu, [Diehl Ako connection guide](https://anleitung.smart-dog.eu/books/wechselrichter-einstellungen-und-anschluss/page/diehl-ako)
- `protocols/diehl_ako/diehl_ako_platinum.json`
