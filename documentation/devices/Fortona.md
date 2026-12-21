# Fortona 48TL200 (FZSoNick) Battery - MQTT Integration Guide

> **Supported Models:** Fortona FZSoNick 48TL200 sodium-nickel battery (`fortona_48tl200_fzsonick`)
> **Protocol:** Modbus RTU over the RJ45 RS485 port, input registers (function 04)
> **Status:** Protocol available in MPG with a **partial, community-derived map**. The vendor Modbus document is not public, and nothing has been run on a battery from this repository

---

## Table of Contents

1. [Overview](#1-overview)
2. [Connection Settings](#2-connection-settings)
3. [Wiring](#3-wiring)
4. [What the Map Publishes](#4-what-the-map-publishes)
5. [Startup (Static) Registers](#5-startup-static-registers)
6. [Scaling and Signs](#6-scaling-and-signs)
7. [MPG Configuration](#7-mpg-configuration)
8. [Verification Status](#8-verification-status)
9. [Troubleshooting](#9-troubleshooting)
10. [Not Mapped](#10-not-mapped)
11. [Source Documents](#11-source-documents)

---

## 1. Overview

The FZSoNick 48TL200 is a 48 V sodium-nickel ("salt") battery with a built-in BMS that Eniris lists under the Fortona name. Its internal temperature is hundreds of degrees; the thresholds in the Victron driver put the warning at 340 C and the alarm at 350 C. The battery has a USB service port and an RS485 Modbus port, with CAN or Ethernet as options.

The vendor's Modbus document (TB_48TL200_ModBus-protocol, Rev. 7) is not public. Victron ships a Venus OS driver, `dbus-fzsonick-48tl`, that reads the battery over RS485 and cites that document, and a copy of it is on GitHub. The MPG map follows the driver: 38 read-only rows, all input registers.

---

## 2. Connection Settings

| Setting | Value |
| --- | --- |
| Interface | RS485 on the RJ45 port on the front of the battery |
| Function code | 04 (input registers) |
| Baud | 115200, 8 data bits, no parity, **2 stop bits** (the Victron driver's settings) |
| Slave address | 2 is the factory default; the driver scans 2 to 11 |
| Addressing | 0-based, registers 999 to 1054 |
| Block size | The driver reads 56 registers in one frame, so `batch_size` is 56 |

The earlier stub used 9600 baud. The Eniris page does not state the serial settings in the part that could be read, so the 115200 8N2 settings come from the driver alone. The MPG transport needs `stopbits = 2` in its section.

---

## 3. Wiring

Per the 48TL200 manual, the RS485 port is an RJ45 socket: pin 6 is RS485 ground, pin 7 is D+ and pin 8 is D-. The same pins carry CAN on the optional CAN version. The battery has an output and an input RJ45 port so that several batteries can be daisy-chained on one RS485 bus.

| Battery | Eniris controller OM1 / IG8 | RS485-USB converter | RS485-Ethernet converter |
| --- | --- | --- | --- |
| RS485 D+ | RS485 A / RS485_POS | RS485 A | TX+ |
| RS485 D- | RS485 B / RS485_NEG | RS485 B | TX- |

Every battery on the bus needs its own address. The factory address is 0x02, which the manual says to keep for new modules, and the address is changed with the battery's configuration tool. Terminate the last device on the bus and use twisted pair.

---

## 4. What the Map Publishes

| Group | Registers | Notes |
| --- | --- | --- |
| Electrical | 999, 1000, 1001 | Battery voltage, battery current and DC bus voltage |
| Temperature and charge | 1003, 1053 | Internal temperature and state of charge |
| LEDs | 1004 | The green, amber, blue and red front LEDs, two bits each (off, on, blinking slowly, blinking fast) |
| I/O status | 1013 | Main switch closed, alarm output, internal fan, voltage measurement allowed, auxiliary relay, remote on/off, heater |
| Warnings | 1005 to 1007 | Eight warning bits (temperature, voltage, discharge and charge current, cell imbalance, low state of charge) |
| Alarms | 1007, 1009 to 1010 | Thirteen alarm and protection bits |
| Version | 1054 | Firmware version |

---

## 5. Startup (Static) Registers

One row is read once per connection: the firmware version (register 1054), shown as four hexadecimal digits. The hardware version and the capacity come from the Report Slave ID command (function 17) in the driver, which MPG does not use, so they are not published. Every other row is live data.

---

## 6. Scaling and Signs

- **Voltages** use a 0.01 V multiplier (raw 5123 reads 51.23 V).
- **State of charge** uses a 0.1 % multiplier (raw 855 reads 85.5 %).
- **Current** is `(signed raw - 10000) / 100` amperes. The battery stores integers signed and with an offset, so a raw 10000 is 0 A, 10250 is 2.5 A and 9750 is -2.5 A. The driver publishes it on the Victron DC current path, where positive means charging.
- **Temperature** is `(signed raw - 400) / 10` degrees C (raw 3400 reads 300 C).
- **Warning and alarm bits** come from two 64-bit fields held in four registers each. Bit number `n` of the warning flags is register `1005 + n / 16`, bit `n % 16`, and the alarm flags work the same way from register 1009. The `register` column of the map shows the register and bit directly, for example `1006.b10` for warning bit 26.
- **Battery power** is not a register. The driver multiplies voltage and current.

---

## 7. MPG Configuration

Follow the MultiProtocolGateway configuration guide:
<https://github.com/BuxtonCalvin/MultiProtocolGateway/wiki/Configuration-Examples>

``` ini
[transport.fortona]
transport = modbus_rtu
protocol_version = fortona_48tl200_fzsonick
port = /dev/serial/by-id/usb-1a86_USB_Serial-if00-port0
baudrate = 115200
stopbits = 2
address = 2
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Fortona
device_model = FZSoNick 48TL200
```

Use the `by-id` path of your own adapter so the port does not change on reboot. For several batteries, add one transport section for each address.

---

## 8. Verification Status

The Victron driver has run on real FZSoNick systems and publishes this data to Venus OS, so the registers, scales and offsets are likely right. The vendor document itself was not available, and no register has been read from a battery from this repository. Two details of the driver look inconsistent and are mapped as the driver reads them: the low state of charge alarm is read from the warning words (register 1007), and the hardware protection and low string voltage bits are read from the alarm words (register 1010).

---

## 9. Troubleshooting

| Symptom | Likely Cause | Resolution |
| --- | --- | --- |
| No response | Wrong baud, one stop bit instead of two, A and B swapped, or the wrong address | Use 115200 baud with `stopbits = 2`, swap A and B, try address 2 |
| Several batteries answer at once | Duplicate addresses on the bus | Give each battery its own address with the configuration tool |
| Current is about 100 A too low or too high | The offset is not applied | Keep the formula on the `battery_current` row |
| Temperature reads in the hundreds | Normal for a sodium-nickel battery | See the driver's 340 C and 350 C thresholds |

---

## 10. Not Mapped

- The hardware version and capacity (Report Slave ID, function 17)
- The Victron charge limits that the driver derives from the capacity and from fixed values
- Any register outside 999 to 1013, 1053 and 1054, and any warning or alarm bit that the driver does not decode
- Battery power, which is not a register
- Any writable register: none is known

---

## 11. Source Documents

- Victron Venus OS driver `dbus-fzsonick-48tl` (copy: [stanhausc/fzsonic-48tl](https://github.com/stanhausc/fzsonic-48tl), no licence file) for the registers, scales, offsets, serial settings and alarm bits, citing the FZSoNick Modbus protocol Rev. 7.1
- Victron community, [Integration between Victron and Sodium Battery 48TL200](https://community.victronenergy.com/t/integration-between-victron-and-sodium-battery-48tl200/6089) (the driver ships with Venus OS)
- FZSoNick 48TL200 Installation and Operating Instructions, July 2017 (default Modbus address 0x02, RJ45 pinout, daisy-chain wiring)
- Eniris controller documentation, [Fortona](https://docs2.eniris.com/en/Controller/Devices/PV-hybrid-and-battery-inverters/Fortona) (supported device, RS485 only, RJ45 wiring, unique addresses)
- `protocols/fortona/fortona_48tl200_fzsonick.json`
- `protocols/fortona/fortona_48tl200_fzsonick.input_registry_map.csv`
