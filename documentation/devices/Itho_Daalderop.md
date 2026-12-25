# Itho Daalderop — MQTT Integration Guide

> **Supported Models:** WPU heat pumps with the I²C Modbus Module (03-00638)  
> **Protocol:** Modbus RTU over RS485, 8E1  
> **Status:** Map from the manufacturer's manual, not tested on hardware

---

## MPG Configuration

```ini
[transport.itho]
transport = modbus_rtu
protocol_version = itho_daalderop
port = /dev/ttyUSB0
baudrate = 9600
address = 10
parity = E
stopbits = 1
```

## Wiring

Connect the module's service port to the heat pump with the supplied cable. Connect A, B and ground on the 4-pin connector. The module needs 12–24 V DC.

## What the map covers

Operating data (4000 to 4344), settings (read at 45xx, written at 60xx), external control (61xx) and counters (4901 to 4922).

- The manual does not name the function codes. The map assumes FC03 for reads and FC06 or FC16 for writes.
- External control rows are write-only. The heat pump returns to its own control after a timeout.
- Write 1 to `imm_control` if the module controls the heat pump.


## Sources

- Itho Daalderop, [I²C Modbus Module manual 01-05495-004](https://ithodaalderop.compano.com/Data/Environments/000001/Attachment/Bijlage/A07_Regelapparatuur/A07_01_02_01_Regelaars/B01_06_MTE/01-05495-004%20%20Handleiding%20I%C2%B2C%20Modbus%20Module%20(en).pdf)
