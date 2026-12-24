# Hager (EC Series Energy Meters) — MQTT Integration Guide

> **Supported Models:** ECR / ECA energy meters (ECR140D, ECR18x, ECR31x, ECR38x, ECR30x and their ECA RJ45 versions)  
> **Protocol:** Modbus RTU over RS485 (`hager_ec_series`)  
> **Status:** Register map built from Hager's published Modbus table. **Not yet tested on hardware.**

---

## Models

| Family | References | RS485 |
| --- | --- | --- |
| Single-phase 40 A | ECR140D | Screw terminals |
| Single-phase 80 A | ECR180D, ECR181D, ECA180D, ECA181D | Screw or RJ45 |
| Three-phase 80 A direct | ECR380D, ECR381D, ECR382D, ECA380D, ECA381D, ECA382D | Screw or RJ45 |
| Three-phase 125 A direct | ECR310D, ECR311D, ECR312D, ECA310D, ECA311D, ECA312D | Screw or RJ45 |
| Three-phase CT (/5 A) | ECR300C, ECR301C, ECR302C, ECA300C, ECA301C, ECA302C | Screw or RJ45 |
| Triple single-phase | ECR180T, ECA180T, ECR300T, ECA300T | Screw or RJ45 |

References ending in 1 have no reactive energy display (Swiss market). References ending in 2 add up three-phase energy by vector (net) instead of by magnitude.

## Wiring and serial settings

Connect the adapter to the meter's `+`, `-` and `0` terminals (Hager recommends its HTG485H cable) and terminate both ends of the bus with 120 Ω.

| Setting | Values |
| --- | --- |
| Baud rate | 1200 to 57600 |
| Parity / stop bits | None, even or odd / 1 or 2 |
| Address | 1 to 247 |

The documents used here state **no factory default** for baud rate or parity. The protocol file assumes 9600 baud. Read the values from the meter's configuration menu and match them.

## MPG configuration

```ini
[transport.hager]
transport = modbus_rtu
protocol_version = hager_ec_series
port = /dev/ttyUSB0
baudrate = 9600
address = 1
```

## Register map notes

- All registers are holding registers (function 0x03). Writes use function 0x06.
- Addresses are the zero-based values from Hager's table (`0xB000` is sent as 45056).
- 32-bit values are sent high word first.
- Identity, network, tariff-mode and communication settings are read once at startup.
- One map covers every model. A measurement a meter does not have reads as all ones (`65535`, `4294967295`, `32767` or `2147483647`, before scaling). Hide those variables with the [variable screen](../../README.md#blocklist-variable_screen_transport_nametxt).
- With CT meters, the main currents, powers and energies are referred to the primary side.

### Rows that are read disabled

Enable these in the protocol editor if your meter has them.

| Rows | Applies to |
| --- | --- |
| `*_wh`, `*_net_method*` | Firmware 1.2 or later on some models. Older firmware answers with an exception |
| `m1_*`, `m2_*`, `m3_*` | Triple single-phase meters |
| `secondary_*` | CT meters (values on the secondary side) |
| `partial_*_t1` to `partial_*_t8` | Resettable per-tariff counters |

The `import_active_energy` (total) rows read as all ones on triple single-phase meters. Use the `m1`, `m2` and `m3` rows there.

### Writable registers

`set_tariff` and the `reset_partial_energy*` rows are write-only commands. A reset cannot be undone. `set_tariff` only takes effect when `tariff_mode` is `Modbus`, which is set on the meter keypad. The meter's address and baud rate are deliberately read-only in MPG.

## Sources

- Hager, [Modbus Tables Summary rev. 1.14](https://assets.hager.com/step-content/P/HA_46515737/Document/std.lang.all/Modbus_table_Summary_V1_14.pdf) (October 2022)
- Hager, [ECR380D user instructions 6LE005392B](https://assets.hager.com/step-content/P/HA_46384112/Document/std.lang.all/6LE005392B_Inst_ECR380D_DE_EN.pdf)
- PLCTalk, [Modbus Meter Hager ECR380D](https://www.plctalk.net/forums/threads/modbus-meter-hager-ecr380d.139512/) (confirms zero-based addressing)
