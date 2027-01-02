# Electropribor - Scraper Setup Guide

> **Supported Models:** Shch02, Shch72, Shch96, Shch120 DC ammeters and voltmeters (listed as SHCH 02,72,96,120)
> **Protocol:** Modbus RTU over RS485
> **Status:** Built from the maker's manual. Not confirmed on hardware

## Protocols

| Protocol | Basis | Rows | Startup |
| --- | --- | --- | --- |
| `electropribor_shch_02_72_96_120` | Maker manual | 20 input, 2 coil | 2 |

## Connection Settings

The manual gives factory settings of 9600 baud, 8 data bits, 1 stop bit, no parity and address 1. FC03 and FC04 read the same registers.

## MPG Configuration

``` ini
[transport.electropribor]
transport = modbus_rtu
protocol_version = electropribor_shch_02_72_96_120
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Electropribor
device_model = Shch96
```

## Notes and Limits

- Addresses are the manual's DEC values, used as wire addresses. This assumption needs a hardware check.
- The measurement has no fixed unit. It follows the input range the meter was ordered with.
- `result_integer` is divided by `result_divisor`, read at startup.
- Register 5 is reserved and registers 12-15 are not listed, but block reads span them. If the meter answers with exception 2, lower `batch_size` or disable rows.
- A third-party listing (and the earlier preview) places other values at registers 9-15, such as frequencies and PWM. The manual does not, so they are not mapped.
- The Shch**ch** frequency meters are a different series (manual 0PCh.140.325 RE) with their own layout. This protocol is not for them.

## Source Documents

- OAO Elektropribor, operating manual 0PCh.140.343 RE (2017), appendix Zh.1. Opened. <https://www.elpribor.ru/upload/iblock/f87/frthawz4ec3fq5fkgbt7uywos915pkft/RE_Pribory_SHCH02_SHCH72_SHCH96_SHCH120.pdf>
- OAO Elektropribor, frequency meter manual 0PCh.140.325 RE (2017). Opened, to tell the two series apart. <https://kipteh.ru/doc/dokument/E81.pdf>
- AGG Software, Electropribor register listing. Opened. <https://www.aggsoft.com/modbus-data-logging/electropribor.htm>
