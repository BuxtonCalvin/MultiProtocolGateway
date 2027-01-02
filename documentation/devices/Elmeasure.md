# Elmeasure - Scraper Setup Guide

> **Supported Models:** Basic meters (SLXX+, Alpha Plus, Omega), Energy Process Monitor, Little Genius Plus, MPS8000, MPU5110, Prepaid 1P and 3P
> **Protocol:** Modbus RTU over RS485
> **Status:** Not confirmed on hardware

## Protocols

| Protocol | Basis | Rows (holding) |
| --- | --- | --- |
| `elmeasure_basic` | Maker table (13 rows) plus third-party listing (6 rows) | 19 |
| `elmeasure_energy_process_monitor` | Third-party listing only | 39 |
| `elmeasure_little_genius_plus` | Maker table | 30 |
| `elmeasure_mps8000_mpu5110` | Third-party listing only, 50 of 58 | 50 |
| `elmeasure_prepaid_1p_prepaid_3p` | Maker manual | 27 |

## Connection Settings

The prepaid meter manual gives factory settings of 9600 baud, even parity, 1 stop bit and ID 1. For the other models, 9600 baud and ID 1 are assumed; check the meter's setup menu.

## MPG Configuration

``` ini
[transport.elmeasure]
transport = modbus_rtu
protocol_version = elmeasure_little_genius_plus
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Elmeasure
device_model = LG+
```

For a prepaid meter, use its protocol name and add `parity = E`.

## Notes and Limits

- Wire address is the 4xxxx number minus 40001, read with FC03.
- The maker does not state the word order. High word first follows the third-party listing. If floats look wrong, try word-swapped.
- Energy multipliers are not published, so energy rows have no unit.
- Not every model answers every row. Disable rows that return errors.
- The maker's basic-meter table does not name Alpha Plus or Omega. Treat their coverage as unconfirmed.
- MPS8000/MPU5110: 8 registers counted by the third-party page are not shown on it.
- Basic and Little Genius Plus rows all appear in the MPS8000 map. Prepaid rows all appear in the Energy Process Monitor map. They are kept separate for now.

## Source Documents

All were opened.

- Elmeasure, Modbus Register Map, Basic meters SLXX+ (SLXX+ 1124). <https://elmeasure-website.s3.ap-south-1.amazonaws.com/MODBUS_REGISTER_MAP_Basic_meters_1_d9be2570c2.pdf>
- Elmeasure, Modbus Register Map, Multifunction Meters - Little Genius Plus (ELM/MOD-R/MFM/V1.0-1117). <https://elmeasure-website.s3.ap-south-1.amazonaws.com/elmeasure_multifunction_meter_modbus_register_356700b02c.pdf>
- Elmeasure, prepaid meter user manual UM/SWHM/V3/0115. <https://elmeasure-website.s3.ap-south-1.amazonaws.com/elmeasure_prepaid_postpaid_meter_ppm_programming_guide_5e1cc5b59a.pdf>
- AGG Software, Elmeasure register listings. <https://www.aggsoft.com/modbus-data-logging/elmeasure.htm>
