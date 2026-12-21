# KDK Dornscheidt PRO380 - MQTT Integration Guide

> **Supported Models:** KDK3D-100AM43 (PRO380 Modbus, 100 A direct) and KDK3D-06AM43 (PRO380 Modbus, CT) three-phase DIN-rail energy meters (`dornscheidt_pro380`)
> **Protocol:** Modbus RTU over RS485
> **Status:** Protocol available in MPG. The map follows the manufacturer's manual and has **not** been confirmed on hardware

---

## 1. Overview

KDK Dornscheidt sells the Inepro Metering PRO380 under its own order numbers (4205100PRO-Modbus for the direct version, 420506PRO-Modbus for the CT version). Solar-Log resells the same hardware as the Solar-Log PRO380. The register map is therefore the Inepro one, with the same two protocol files in separate folders:

| Protocol | Folder | Same map as |
| --- | --- | --- |
| `dornscheidt_pro380` | `protocols/dornscheidt` | `inepro_inepro_pro380` |

Everything in [Inepro.md](Inepro.md) applies: serial settings, the startup read, the three read-disabled "PRO1 only" rows, units (kW, kvar, kVA, kWh, kvarh) and the verification status.

---

## 2. Settings to Remember

- 9600 baud, 8 data bits, **even parity**, 1 stop bit, address 1. Set `parity = E` in the transport section; parity is not part of the protocol file.
- Only the Modbus version (order numbers ending in `-Modbus`) has an RS485 port. The S and Mbus versions do not.
- The CT version needs its CT ratio set once at installation, after which values are primary-side.

---

## 3. MPG Configuration

Follow the MultiProtocolGateway configuration guide:
<https://github.com/BuxtonCalvin/MultiProtocolGateway/wiki/Configuration-Examples>

``` ini
[transport.dornscheidt]
transport = modbus_rtu
protocol_version = dornscheidt_pro380
port = /dev/ttyUSB0
baudrate = 9600
parity = E
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = KDK Dornscheidt
device_model = PRO380 Modbus
```

---

## 4. Source Documents

- Inepro PRO380 Series user manual v2.18-6, Appendix 3: <https://www.hw-group.com/files/pro380-user-manual-v2.18v6.pdf>
- KDK Dornscheidt PRO380 quick guide (KDK3D-100AM43 / KDK3D-06AM43): <https://cdn.shopify.com/s/files/1/0435/3399/2089/files/4205100PRO-Beiblatt.pdf>
- Solar-Log PRO380 quick start guide: <https://www.solar-log.com/fileadmin/user_upload/documents/Handbuecher_und_Inlet/en_GB/SolarLog_Quick_Start_Guide_Kurzanleitung_Solar_Log_PRO380_EN.pdf>
