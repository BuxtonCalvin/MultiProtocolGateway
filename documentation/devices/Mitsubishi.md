# Mitsubishi Electric

| Protocol | Model | Transport | Rows | Startup |
|---|---|---|---|---|
| `mitsubishi_9900a` | 9900A UPS | Modbus TCP | 44 holding | 4 |

Not tested on hardware.

## Source

Mitsubishi Electric Power Products, *9900 ModbusTCP Register List*, AE-ENS00013, 6/24/09 (manufacturer).

## Limits

- The list calls the data holding registers but numbers them `3x`, which usually means input registers. The map uses FC03. If reads fail, try FC04.
- The address base is not stated. The map reads wire address = number minus 1. Check `bypass_frequency` against the front panel.
- Signedness is not stated. A discharging battery current may need to be read as signed.
- Battery voltage is printed as VAC; it is most likely DC.
- The ten alarm registers report an alarm number, decoded from the manual's table.
- Set the host and unit ID for your UPS.
