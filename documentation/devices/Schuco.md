# Schüco — MQTT Integration Guide

> **Supported Models:** Schüco SGI string inverters (rebadged), Schüco-branded SMA and IPE inverters  
> **Protocol:** No public Modbus register map exists for the Schüco-branded inverters  
> **Status:** Stub protocol only — **no register map is available**

---

## Why there is no register map

Schüco is a building-envelope company (windows, façades, solar mounting). Its inverters are rebadged or built on other manufacturers' platforms, and Schüco never published a register table of its own. Searches of Schüco's documentation, installer guides, data-logger compatibility lists and community forums found no Modbus register list for any Schüco inverter. MPG therefore does not guess at addresses, scaling or data types.

The `transport`, `baud` and `batch_size` values in `schuco_whitelabeled.json` are placeholders from when the stub was created. They have not been confirmed against any Schüco hardware.

## What is publicly known

Third-party data-logger guides group Schüco inverters into three families, and each one points to the real manufacturer:

| Schüco name | Underlying family | How data loggers connect it |
| --- | --- | --- |
| SGI (Solar Grid Inverter) | Kaco | Serial RS485, handled by the logger's Kaco serial driver |
| SMA | SMA | Handled by the logger's SMA driver |
| IPE | Bonfiglioli Vectron / Refusol | Serial RS485, USS protocol |

- **SGI models listed by Schüco's manual archive:** SGI 2000 plus, 2500 plus, 4500 plus, 9k, 10k, 12k, 15k-T, 25k, 25k-02 Home, 30k and 33k. The 13.5k-T / 15k-T manual describes an RS485 port with a termination DIP switch, an Ethernet port, a USB port, an S0 output and a fault-relay output. None of the material found lists registers.
- **SGI RS485 wiring:** the smart-dog.eu guide describes an integrated RS485 interface on the underside of the inverter (two RJ45 sockets), two-wire cabling and a bus address that must be assigned on the inverter. Schüco's launch press release describes the matching "Sunalyzer" data logger with one RS-232, two RS-485 and one USB interface.
- **SGI protocol:** the loggers treat the SGI as a Kaco serial device, not a Modbus device. That points to a proprietary serial protocol, but no protocol document was found, so this is an inference from the logger compatibility lists and not a statement from Schüco or Kaco.
- **IPE:** the smart-dog.eu guide lists the IPE family with a bus speed of 57600 baud and the USS protocol (protocol setting 1). A separate parameter block in the same guide (parameter 10 set to 4 for 19200 baud, parameter 395 set to 2 for Modbus RTU, parameter 1376 or d76 for the bus address, parameter 34 set to 123 to apply) appears to belong to the IPE drive platform. The guide does not link it to a register list.
- **Kaco's published Modbus note does not cover the SGI.** Kaco's application note for the Tx1 and Tx3 series (blueplanet TL1 / TL3 and Powador TL3) describes a SunSpec Modbus subset over RTU and TCP. It is written for Kaco-branded inverters, and nothing found ties it to the Schüco SGI models.

## Where to look instead

- **Schüco-branded SMA inverters:** these are SMA hardware. Use the SMA maps in `protocols/sma` (for example `sma_sunspec` or `sma_sunnyboy_tripower`) and see [SMA.md](SMA.md). Confirm the model against the SMA type label first.
- **Schüco SGI inverters:** no map is available. A map can only be built from a protocol document supplied by Schüco, Kaco or an installer, or from a capture taken against a real unit. To capture traffic, see the stub-protocol guide in `documentation/usage/Analyze.md`.
- **Newer Kaco inverters:** a blueplanet or Powador TL1 / TL3 / NX3 unit that really is Kaco-branded can follow Kaco's SunSpec note. That work belongs in a separate Kaco protocol and is not part of this stub.

## MPG Configuration (stub)

```ini
[transport.schuco]
transport = modbus_rtu
protocol_version = schuco_whitelabeled
port = /dev/ttyUSB0
baudrate = 9600
```

The stub reads no registers, and the SGI is not documented as a Modbus device, so a Modbus RTU transport may not get a valid reply.

## Sources

- smart-dog.eu, [Schüco connection guide](https://anleitung.smart-dog.eu/books/wechselrichter-einstellungen-und-anschluss/page/schuco)
- Solardatenlogger.de, [Schüco protocol and supported devices](https://www.solardatenlogger.de/protokolle/40-schueco)
- Solar-Log, [Components connection manual, Schüco chapter (SGI series, RS485)](https://www.solar-log.com/fileadmin/user_upload/documents/Handbuecher_und_Inlet/de_DE/SolarLog_Komponenten_Anschluss_Handbuch_V_4_x_5_x_DE.pdf)
- Elmoove, [SmartDog / PowerDog manual, Schüco SGI wiring](https://elmoove.ch/wp-content/uploads/2019/06/elmoove_PowerDog_Handbuch.pdf)
- PresseBox, [Schüco launches own range of inverters](https://www.pressebox.com/pressrelease/schueco-international-kg-0/The-better-way-to-invert/boxid/112757)
- ManualsLib, [Schüco SGI 9k manuals and related SGI models](https://www.manualslib.de/products/Schüco-Sgi-9K-1734667.html)
- Schüco, SGI 13.5k-T / SGI 15k-T operating manual (interfaces section)
- Kaco new energy, [Modbus protocol application note, Tx1 and Tx3 series](https://forum.iobroker.net/assets/uploads/files/1620202325160-apl_modbus-protocol_de_180730.pdf)
- `protocols/schuco/schuco_whitelabeled.json`
