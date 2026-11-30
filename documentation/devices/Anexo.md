# Anexo (EMH Interface Module XC Modbus) - MQTT Integration Guide

> **Supported Models:** EMH LZQJ-XC and DMTZ-XC meters fitted with the Interface Module XC Modbus, as installed by Anexo (`anexo_energy_meter`)
> **Protocol:** Modbus RTU over RS485
> **Status:** Protocol available in MPG. The map follows the manufacturer's module manual and the Teleport asset library and has **not** been confirmed on hardware

---

## 1. Overview

Anexo is a Dutch metering company. Its real-time readout add-on is an EMH meter fitted with the **Interface Module XC Modbus** (Teleport's FAQ names this combination). So the Modbus map belongs to the module, not to Anexo.

The module republishes whatever the installer put in the meter's **service table**. The register order and resolution are therefore **per installation**. MPG ships the default order; a different service table needs a map override.

---

## 2. Connection Settings

| Setting | Value |
| --- | --- |
| Interface | RS485 on the Interface Module XC Modbus |
| Address | 1 by default |
| Serial | 9600 baud, 8 data bits, no parity, 1 stop bit |
| Baud rate setting | EMH COMBI-TOOL: Meter, Interfaces, Electrical supplement / additional interface (select a fixed baud rate) |
| Function code | 03 (holding registers) |

---

## 3. What the Map Publishes

| Registers | Value | Read by default |
| --- | --- | --- |
| `0` | Modbus address | Once per connection |
| `2`-`6` | Active, reactive and apparent power, total | Yes |
| `8`-`12` | Current L1-L3 | Yes |
| `14`-`18` | Phase voltage L1-L3 | Yes |
| `20`, `22` | Power factor, frequency | Yes |
| `24`, `26` | Total active energy, positive and negative | **No** (read disabled) |
| `28`-`32` | Line voltages L1-L2, L2-L3, L3-L1 | **No** (optional, read disabled) |

Every value is a **signed 32-bit** number across two registers, high word first, so no endian adjustment is used.

---

## 4. Scaling and Invalid Values

- The module removes the decimal point from the meter's OBIS value. The manual's example is 246.07 V stored as 24607, so the map scales volts, amps, hertz, power factor and power by 0.01.
- **Power resolution and the energy registers depend on the meter's OBIS format and are not documented.** That is why the energy registers are read disabled. Compare a reading with the meter display, adjust the unit if needed (an override), then enable them.
- A register that is not in the service table, or has no valid value, reads **-1** (`0xFFFFFFFF`), which shows as -0.01. Treat it as "not available".
- Active power is signed. Positive is normally import, which the sources do not confirm.

---

## 5. MPG Configuration

Follow the MultiProtocolGateway configuration guide:
<https://github.com/BuxtonCalvin/MultiProtocolGateway/wiki/Configuration-Examples>

``` ini
[transport.anexo]
transport = modbus_rtu
protocol_version = anexo_energy_meter
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = EMH
device_model = LZQJ-XC
```

Dutch metering companies usually restrict who may connect to the meter or the module. Ask Anexo before wiring anything to a billing meter.

---

## 6. Verification Status

Registers and defaults come from the Teleport EMH asset-library page, which says it follows the module manual. The encoding and the 0.01 scaling come from the manual's example. **No row has been confirmed on hardware.**

---

## 7. Not Mapped

- Any value not in the default service table (other OBIS values the installer adds, up to 125)
- Meter identification values (the manual's example puts them where Teleport puts the energy totals)
- Writes of any kind

---

## 8. Source Documents

- Bär, *Interface Module XC Modbus* user manual (EMH LZQJ-XC / DMTZ-XC)
- Teleport (Withthegrid), [EMH asset library](https://teleport.withthegrid.com/installation-guide/asset-library/metering/emh/) and [FAQ](https://teleport.withthegrid.com/faq/)
- `protocols/anexo/anexo_energy_meter.json`
- `protocols/anexo/anexo_energy_meter.holding_registry_map.csv`
