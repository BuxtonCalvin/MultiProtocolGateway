# Gotion (ESC-R100-211-CE) — MQTT Integration Guide

> **Supported Models:** ESC-R100-211-CE commercial and industrial storage cabinet (100 kW / 211 kWh, LFP)  
> **Protocol:** Modbus RTU over RS485 or Modbus TCP over Ethernet  
> **Status:** Stub protocol only — **no public register map was found**

---

## Why there is no register map

Gotion's product literature names Modbus as a communication protocol but does not publish register addresses. Third-party energy management vendors support the cabinet, but their public pages give no addresses either. MPG therefore does not guess. A map needs the Modbus document from Gotion or your installer.

## What is publicly known

| Item | Value | Source |
| --- | --- | --- |
| Interfaces | RS485, Ethernet, optional 4G | Gotion datasheet |
| Protocols | Modbus, MQTT | Gotion datasheet |
| Modbus address | 1 | Teleport guide, from the battery manual |
| Serial settings | 9600 baud, 8 data bits, 1 stop bit (parity not stated) | Teleport guide, from the battery manual |
| Cells | LFP 300 Ah, 600 to 803 V DC | Gotion datasheet |

To allow Modbus control, the Teleport guide says to open **Configurate → Basic settings** on the cabinet and set networking mode to `Slave`, load following to `Disable` and control mode to `Remote control`. These settings hand control of the cabinet to the Modbus master. MPG only needs to read, so ask your installer before changing them.

The Teleport guide also mentions the Gotion BMS used with a Sinexcel or Delta PCS. That does not show that the cabinet's external interface uses either vendor's registers.

## MPG Configuration (stub)

```ini
[transport.gotion]
transport = modbus_rtu
protocol_version = gotion_esc_r100_211_ce
port = /dev/ttyUSB0
baudrate = 9600
address = 1
```

The stub reads no registers. To investigate a real unit, see `documentation/usage/Analyze.md`.

## Sources

- Gotion, [ESC-R100-211-CE series datasheet](https://pimassetsprdst.blob.core.windows.net/assets/apc_Original/30/71/113353071.pdf)
- Gotion, [ESC-R100-211-CE product page](https://gotion.asia/product/esc-r100-211-ce/)
- Teleport, [Gotion installation guide](https://teleport.withthegrid.com/installation-guide/asset-library/battery/gotion/)
- Eniris, [Gotion PCS cabinets](https://docs2.eniris.com/en/Controller/Devices/PV-hybrid-and-battery-inverters/Gotion)
- `protocols/gotion/gotion_esc_r100_211_ce.json`
