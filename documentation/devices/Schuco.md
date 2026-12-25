# Schüco — MQTT Integration Guide

> **Supported Models:** Schüco SGI string inverters that answer the Kaco standard RS485 protocol  
> **Protocol:** `schuco_whitelabeled` (Kaco standard protocol, series "00", ASCII, 9600 8N1)  
> **Transport:** `serial_kaco` (RS485) or `serial_network_kaco` (serial server)  
> **Status:** Read-only. Built from Kaco documentation and captures of Kaco units; **not yet tested on a Schüco inverter**

---

## Which Schüco inverter do you have?

Schüco is a building-envelope company (windows, façades, solar mounting). Its inverters are built on other manufacturers' platforms. Data-logger guides group them into three families:

| Schüco name | Underlying family | What to use in MPG |
| --- | --- | --- |
| SGI (Solar Grid Inverter) | Kaco | `schuco_whitelabeled` with `serial_kaco` (this page) |
| SMA | SMA | The SMA maps in `protocols/sma`; see [SMA.md](SMA.md). Check the model against the SMA type label first |
| IPE | Bonfiglioli Vectron / Refusol | No map. Loggers use the USS protocol (the smart-dog.eu guide lists 57600 baud) |

SolarView's installation guide states that Schüco SGI inverters are built like Kaco inverters and differ only in the RS485 connector. Solar-Log and smart-dog.eu also list the SGI as a serial (not Modbus) device.

The SGI range is not uniform. The manual archive lists SGI 2000 plus, 2500 plus, 4500 plus, 9k, 10k, 12k, 15k-T, 25k, 25k-02 Home, 30k and 33k, and nothing found confirms that every one of them speaks this protocol. The Solar-Log manual also describes SGI units where a protocol parameter must be set on the display. A three-phase or multi-tracker unit that replies in another layout produces no data; MPG logs the raw reply rather than guessing at it.

## Wiring

The SGI has two RJ45 RS485 sockets on the underside. SolarView connects the converter to the first inverter as follows:

| SGI RJ45 pin | RS485 adapter |
| --- | --- |
| 3 | A (labeled D- on the EX-9132 converter) |
| 6 | B (labeled D+ on the EX-9132 converter) |

Further inverters are chained with network cables, and the last one is terminated. Adapter A/B labels are not consistent between vendors: if nothing answers, swap the two wires.

On the inverter, give each unit its own RS485 address (1-32). If the display has a setting for the COM protocol, select the Solar-Log / RS485 data protocol named in the operating manual. An RS485 bus takes one master, so disconnect any other data logger.

## MPG configuration

```ini
[transport.schuco]
transport = serial_kaco
protocol_version = schuco_whitelabeled
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 15
bridge = transport.mqtt
```

See [Serial Kaco](../usage/transports.md#serial-kaco-schüco-sgi) for every setting.

### Through a serial server

A transparent Wi-Fi or Ethernet serial server on the RS485 bus is read with `serial_network_kaco`. Configure 9600 8N1 on the module. The port below is a common module default; use the one you set.

```ini
[transport.schuco]
transport = serial_network_kaco
protocol_version = schuco_whitelabeled
host = 192.168.1.50
port = 8899
address = 1
read_interval = 15
bridge = transport.mqtt
```

## Values

| Variable | Kaco command | Unit | Read |
| --- | --- | --- | --- |
| `inverter_type` | 9 | | once per connection |
| `firmware_version` | 8 | | once per connection |
| `status`, `status_desc` | 0 | | every cycle |
| `pv1_voltage`, `pv1_current`, `pv1_power` | 0 | V, A, W | every cycle |
| `grid_voltage`, `grid_current`, `ac_power` | 0 | V, A, W | every cycle |
| `inverter_temperature` | 0 | °C | every cycle |
| `daily_energy` | 0 | Wh | every cycle |
| `daily_peak_power` | 3 | W | every cycle |
| `total_energy` | 3 | kWh | every cycle |
| `daily_operating_time`, `total_operating_time` | 3 | hours:minutes | every cycle |

## What to check on a real unit

- Compare `total_energy` with the display. Kaco's xi units report kWh; some newer Kaco documents give Wh.
- The status labels are Kaco's code table. Compare a code with the Schüco manual if its label looks wrong.
- The inverter is powered from the PV side and does not answer at night.
- If a reply is rejected, set `log_level = DEBUG` and include the raw reply shown in the log in a bug report.

The protocol also has commands that clear energy counters and, on newer Kaco units, set power limits. MPG does not send them.

## Sources

- Kaco new energy, [RS485 communication protocol application note](https://kaco-newenergy.com/index.php?eID=dumpFile&t=f&f=11246&token=7c75a7e19943c2fe893fd31154fe42a2654536fa) (consulted through search excerpts; the site blocked a full download)
- g4bri3lDev, [kaco-serial / kaco-rs485](https://pypi.org/project/kaco-serial/) (Apache-2.0): frame offsets, checksum, captured replies, status codes
- SolarView, [kaco-fb installation guide](http://solarview.info/KACO_fuer_solarview_Installieren.pdf): SGI equivalence and pinout
- smart-dog.eu, [Schüco connection guide](https://anleitung.smart-dog.eu/books/wechselrichter-einstellungen-und-anschluss/page/schuco)
- Solar-Log, [Components connection manual](https://www.solar-log.com/fileadmin/user_upload/documents/Handbuecher_und_Inlet/de_DE/SolarLog_Komponenten_Anschluss_Handbuch_V_4_x_5_x_DE.pdf)
