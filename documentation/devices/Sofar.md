# Sofar — MQTT Integration Guide

> **Supported Models:** G3 and HYD 5–20KTL three-phase hybrids, HYD 3000–6000-ES, EV11k-AC-02 charger  
> **Protocol:** Modbus RTU over RS485  
> **Status:** `sofar_g3` and `sofar_hyd3000` have read-only community maps; the charger is a stub

---

## MPG Configuration

```ini
[transport.sofar]
protocol_version = sofar_g3
transport = modbus_rtu
port = /dev/ttyUSB0
baudrate = 9600
address = 1
```

Use `sofar_hyd3000` for the HYD ES single-phase models.

## Before you rely on the values

The maps are converted from community definitions and are not tested on hardware by MPG. Compare signs and scales with the inverter display.

## EV charger

No register list was found for the EV11k-AC-02, so `sofar_sofar_ev11k_ac_02` remains a stub.

## Sources

- [sofar_g3hyd.yaml](https://github.com/StephanJoubert/home_assistant_solarman/blob/main/custom_components/solarman/inverter_definitions/sofar_g3hyd.yaml)
- [sofar_hyd3k-6k-es.yaml](https://github.com/StephanJoubert/home_assistant_solarman/blob/main/custom_components/solarman/inverter_definitions/sofar_hyd3k-6k-es.yaml)
