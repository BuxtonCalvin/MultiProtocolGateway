# Transports

A **transport** is MPG's fundamental unit of configuration. Every device you read from and every destination you write to is a transport. They are defined as named sections in `config.cfg` and managed through the web UI at `http://localhost:1717`.

## Table of Contents

- [Section Naming](#section-naming)
- [Scrapers and Bridges](#scrapers-and-bridges)
- [Universal Base Settings](#universal-base-settings)
- [Write Safety System](#write-safety-system)
- [Custom Transports](#custom-transports)
  - [Writing a New Serial Transport](#writing-a-new-serial-transport)
- [Scraper Transports](#scraper-transports)
  - [Modbus RTU](#modbus-rtu)
  - [Modbus TCP](#modbus-tcp)
  - [Modbus TLS](#modbus-tls)
  - [Modbus UDP](#modbus-udp)
  - [PACE 5048](#pace-5048)
  - [Serial Pylon](#serial-pylon)
  - [Serial VE.Bus](#serial-vebus)
  - [Serial Frame](#serial-frame)
  - [Serial Bluetooth](#serial-bluetooth)
  - [Serial Kaco (Schüco SGI)](#serial-kaco-schüco-sgi)
  - [Serial MaxComm (SolarMax)](#serial-maxcomm-solarmax)
  - [Serial HDLC](#serial-hdlc)
  - [Serial ComLynx](#serial-comlynx)
  - [Serial Network EtherLynx](#serial-network-etherlynx)
  - [Serial Delta](#serial-delta)
  - [Serial Network](#serial-network)
  - [CAN Bus](#can-bus)
  - [Enphase REST](#enphase-rest)
- [Bridge Transports](#bridge-transports)
  - [MQTT](#mqtt)
  - [TimescaleDB](#timescaledb)
  - [InfluxDB](#influxdb)
  - [JSON Output](#json-output)
- [Complete Configuration Examples](#complete-configuration-examples)

---

## Section Naming

Each transport is declared as an INI section with a name that begins with `transport.`:

```ini
[transport.0]
# minimal name — fine for simple setups

[transport.growatt]
# descriptive name — recommended for multi-device setups
```

The section name serves as the transport's identity throughout the system. It is the value you use in `bridge =` to link a scraper to a bridge, and it appears as the device label in the web UI. Choose names that are meaningful — changing a name after data has been written to a database will create a new device record.

---

## Scrapers and Bridges

MPG separates transports into two roles:

**Scrapers** read data from hardware. They actively poll a device on a schedule, parse the register values using a protocol map, and push the data downstream. Examples: `modbus_rtu`, `modbus_tcp`, `canbus`.

**Bridges** receive data from scrapers and write it somewhere. They are passive — they do not poll. Examples: `mqtt`, `timescaledb`, `influxdb_out`, `json_out`.

A scraper is linked to one or more bridges via the `bridge` setting. The bridge name is the section name of the destination transport. Multiple bridges can be comma-separated:

```ini
# Single bridge
bridge = transport.mqtt

# Multiple specific bridges
bridge = transport.mqtt, transport.timescaledb

```

---

## Universal Base Settings

These settings apply to every transport, scraper and bridge alike.

| Setting | Default | Description |
| --- | --- | --- |
| `transport` | *(inferred from section)* | Transport class to load. Required when the type cannot be inferred from the section name. E.g. `transport = mqtt` |
| `device_name` | `{manufacturer}_{serial_number}` | Unique friendly name for the device. Used as an identifier in MQTT topics, DB rows, and the web UI. |
| `device_manufacturer` | `MPG` | Device manufacturer. Passed through to MQTT discovery and DB metadata. |
| `device_model` | `MPG` | Device model number. |
| `device_serial_number` | *(empty)* | Serial number. If left blank, MPG will attempt to auto-fetch it from the device if the protocol supports it. |
| `device_location` | *(empty)* | Freeform location label. Passed through to all outputs as metadata. |
| `protocol_version` | *(required for Modbus/CAN)* | Protocol map to load from the `protocols/` directory. E.g. `protocol_version = growatt_v0.14`. Not required for bridge transports. |
| `bridge` | *(empty)* | Section name(s) of bridge transport(s) to forward data to. Comma-separated for multiple. |
| `read_interval` | `0` | Seconds between active polling cycles. Set to `0` to disable scheduled reads (event-driven only). Used by TimescaleDB as the flush interval. |
| `write_enabled` | `false` | Allow this transport to write data to the device. See [Write Safety System](#write-safety-system). |
| `max_precision` | `2` | Maximum decimal places for float values in all outputs. |
| `log_level` | `INFO` | Per-transport log verbosity. One of `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`. |

---

## Write Safety System

Writing to Modbus holding registers on a live inverter or BMS carries real risk. A wrong value can change a charge setpoint, disable a protection threshold, or cause equipment damage. MPG implements a layered write safety system.

### How Write Validation Works

Before enabling writes, MPG scores the loaded protocol map against the device's live register values. It reads the holding registers and checks how many documented values fall within the ranges specified in the protocol CSV. A score below 90% means the protocol map cannot be trusted for this device and writes are refused.

This validation runs automatically when `write_enabled = true` and a Modbus transport connects.

### Write Modes

The `write_enabled` setting accepts several values with escalating levels of trust:

| Value | Mode | Behavior |
| --- | --- | --- |
| `false` | **Read-only** | No writes. Default for all Modbus transports. |
| `true` | **Standard** | Writes enabled. Full protocol validation required (≥90% score). |
| `relaxed` | **Relaxed** ⚠️ | Writes enabled. Skips the bulk protocol validation score. Use only when you are certain you have the right protocol and the map is incomplete. |
| `unsafe` | **Unsafe** ☠️ | Writes enabled. All safety checks skipped. No validation whatsoever. |

### How Writes Are Triggered

MPG uses a deliberate inversion to make writeback safe and auditable. The MQTT bridge **subscribes** to write topics — it does not publish them. When a value arrives on a write topic, the MQTT bridge calls `write_data()` on its linked Modbus scraper, which executes the actual register write.

Write topics follow this pattern:

``` ini
{base_topic}/write/{variable_name}
```

During initialization, the MQTT bridge inspects the linked scraper's protocol map and subscribes only to variables that are marked as writable (`write_mode = RW` in the CSV and Write checked in the UI). Variables marked read-only are never subscribed.

---

## Custom Transports

Any transport class can be extended without risk of being overwritten on update by following the `.custom` naming convention.

To create a custom MQTT transport:

```bash
cp classes/transports/mqtt.py classes/transports/mqtt.custom.py
```

Then in your config:

```ini
[transport.my_mqtt]
transport = mqtt.custom
```

Files ending in `.custom.py` are ignored by git and will never be touched by `git pull` or package upgrades.

### Writing a New Serial Transport

Scraper transports for serial protocols (RS485, RS232, USB) subclass `serial_base` (`classes/transports/serial_base.py`), the serial counterpart of `modbus_base`. Like `modbus_base`, it provides everything that is not specific to one wire format and knows nothing about how a protocol delimits its messages:

- the `port`, `baudrate` and `address` settings (with `baud` and `unit_id` accepted as aliases), including hardware-ID port addressing
- one serial client per port, shared by every config section on that port, and a per-port lock so a request and its response are never interleaved with another device's. The split exists because several devices on one RS485 bus are several transports sharing one client
- a `scrape_target` (port, protocol and address), so the gateway schedules the transport in every `read_mode` and consolidates duplicate sections for the same device. A scraper without a `scrape_target` is treated as a bridge and is never polled
- `read_data()` for sequential and concurrent modes, and `read_data_iter()` for interleaved mode, which yields after every command and takes the gateway's bus lock only for one exchange at a time
- **adjustments**: every polled payload is decoded in one pass by `protocol_settings.process_registery`, so a row's `unit`, `Offset`, `High_Low`, `Register_Endian` and `Context` adjustments apply as for any transport. A `Context` formula, a `key`/`cases`/`range` choice or a protocol `context_variables` expression may use a variable decoded in the same cycle, a startup row (cached payloads decode every cycle) or a `static_values` entry; a variable that was not read leaves the row unscaled rather than guessed. For writes, `_to_device_value(entry, value)` reverses `unit_mod` and `Offset`, and raises `ValueError` for a row with a `High_Low` or `Context` adjustment, which cannot be reversed. (Modbus, CAN and serial writes all reverse values with this same rule, `DataAdjustments.encode_value`.)
- cycle completeness bookkeeping, so a poll where some commands got no answer is not written by bridges that require complete cycles
- **startup rows**: a command whose rows are all marked `startup` in the `read interval` column is read once per connection (the first successful read is kept in memory, cleared on every reconnect and when the port is released) and served from that memory on every later cycle, so the rows still decode and publish each cycle. A command shared with a polled row is read every cycle, the derived `_desc` row of an enum or flag row follows its base row, and a failed startup read is retried next cycle. A subclass can call `_invalidate_startup()` after it changes a value on the device. The remembered payloads are decoded together and published as `protocol_settings.static_values`, exactly where the Modbus startup routine puts its values, and removed again on reconnect, release or invalidation (only the names `serial_base` added; other static values are never touched). This applies to polled (command/response) transports, the same meaning as for [Modbus](../usage/protocols.md#startup-rows-read-once-per-connection); listen-only transports decode every frame they receive
- `cleanup()`, which closes the serial port (stopping any background reader) and removes the shared client from the registry. The gateway calls it on every transport before a web UI reload builds the replacements, so the new transports open the port afresh instead of reusing a closed client. This is the same contract as `modbus_base.cleanup()`

Framing is supplied by a **framing family**, an intermediate subclass that implements `_create_client()` and returns the object that owns the port. The families are:

``` ini
transport_base
  └─ serial_base                   port, sharing, locking, scheduling, lifecycle (no framing)
       └─ serial_frame_transport   SOI/EOI delimited frames, listen-only or command/response
            └─ serial_pylon        Pylon ASCII protocol, command/response
            └─ serial_maxcomm      SolarMax MaxComm text protocol over RS485, command/response (shares `serial_maxcomm_base`)
            └─ serial_mbus         M-Bus meters (Countis P M-BUS) over RS485 or an M-Bus level converter (shares `serial_mbus_base`)
       └─ serial_kaco              Kaco standard protocol, ASCII command/response (own wire layer, `serial_kaco_client`; shares `serial_kaco_base`)
       └─ serial_vebus             Victron MK2 length-framed binary protocol, command/response (own wire layer, `serial_mk2_client`)
       └─ serial_length_transport  length-prefixed frames, command/response (own wire layer, `serial_length_client`)
            └─ serial_jbd          JBD smart BMS
            └─ serial_jk           JK BMS
            └─ serial_delta        Delta Solivia / RPI solar inverters
       └─ serial_hdlc_transport    HDLC framing: 0x7E flags, 0x7D byte stuffing, PPP FCS-16, command/response (own wire layer, `serial_hdlc_client`)
            └─ serial_comlynx      Danfoss ComLynx solar inverters (TLX, FLX, SLX, UniLynx), one parameter per request
       └─ serial_network           Wi-Fi / Ethernet serial servers: TCP or UDP client, frame reassembly, reconnection (own wire layer, `serial_network_client`)
            └─ serial_network_modbus   Modbus RTU over a serial server (EG4, Daly, Renogy)
            ├─ serial_network_kaco     Kaco standard protocol over TCP or UDP (shares `serial_kaco_base`)
            └─ serial_network_maxcomm  SolarMax MaxComm text protocol over TCP (shares `serial_maxcomm_base`)
            └─ serial_network_mbus     M-Bus meters over TCP (shares `serial_mbus_base`)
            └─ serial_network_etherlynx  Danfoss EtherLynx solar inverters over UDP port 48004, no serial server
```

A protocol subclasses the family that matches its framing, so adding one never touches `serial_base` or the other protocols. There are three cases.

**1. A command/response protocol with start and end markers** (Pylon is one; others in the same style would follow). Subclass `serial_frame_transport` and set `LISTEN_ONLY = False`, `SOI` and `EOI`:

| Member | Purpose |
| --- | --- |
| `SOI`, `EOI` | Frame start and end markers (required, unless `_frame_markers()` is overridden). |
| `_frame_markers(settings)` | Optional. Return `(SOI, EOI)` from the config instead of class constants. Sections that share a port must agree on them. |
| `build_frame(command, info)` | Build a request frame without the markers. |
| `decode_frame(raw_frame)` | Validate and split a response; return `None` if it is invalid. |
| `_read_command(command)` | Send one registry command and return its payload as raw bytes for the protocol map, or `None`. |
| `_handshake()` | Optional. Negotiate a version or read a device name on connect; return `True` if the device answered. |
| `_prepare_client(client)` | Optional. Apply per-transport client settings (timeout, background reading) before the client starts. |
| `_serial_parameters()` | Optional. Override for anything other than 8N1 and an exclusive port lock. |
| `OPEN_ON_INIT` | Optional. `True` (default) opens the port when the transport is constructed, so a missing port stops start-up. `False` opens it in `connect()`, so a device that is not there yet is retried every cycle. |
| `MIN_ADDRESS`, `MAX_ADDRESS` | Optional. Valid range for `address` (default 0-255). |

A listen-only protocol has no commands to send, so it overrides `read_data()` and `read_data_iter()` instead of implementing `_read_command()`; `serial_frame_transport` is the reference for that. `serial_pylon` is the reference for command/response. Two things must be done by hand because the web UI reads each transport file with `ast` and does not follow Python inheritance:

1. Declare a literal `transport_type = "scraper"` in the subclass itself. An inherited value is not seen, and the UI would classify the transport as a general section.
2. Add an entry to `classes/WebServer/transport_defaults.json` that extends the shared serial template, plus a description for each new setting in `classes/WebServer/setting_descriptions.json`:

```json
"serial_jbd": {
  "$extends": "_serial_base",
  "my_new_setting": "false"
}
```

`pytests/test_serial_transport_webui.py` fails for any `serial_base` subclass that skips either step.

---

## Scraper Transports

### Modbus RTU

Reads a device connected via RS-232 or RS-485 serial port (USB adapter, built-in serial, or direct wiring).

```ini
[transport.inverter]
transport = modbus_rtu
protocol_version = growatt_v0.14
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 15
bridge = transport.mqtt
device_manufacturer = Growatt
device_model = SPF 12000T
```

| Setting | Default | Description |
| --- | --- | --- |
| `port` | `/dev/ttyUSB0` | Serial port path. On Linux: `/dev/ttyUSB0`, `/dev/ttyACM0`. On Windows: `COM3`, `COM11`, etc. |
| `baudrate` | `9600` | Baud rate. Must match the device. Common values: `9600`, `19200`, `115200`. |
| `address` | `0` | Modbus device address (unit ID). |
| `max_retries_per_block` | `3` | Retry attempts per register block before moving on. |
| `batch_delay` | `0.85` | Seconds between register block reads. Increase on slow or noisy lines. |
| `enable_register_failure_tracking` | `true` | Track registers that consistently fail and temporarily disable them. |
| `max_failures_before_disable` | `5` | Failure count before a register block is soft-disabled. |
| `disable_duration_hours` | `12` | Hours to skip a failed register block before retrying. |

#### Hardware ID Port Addressing

Serial port numbers (`/dev/ttyUSB0`, `COM3`) can change across reboots, especially when multiple USB devices are connected. MPG supports stable hardware-ID addressing that survives reboots:

```ini
port = [0x1a86:0x7523::1-4]
```

The format is `[vendor_id:product_id:serial_number:location]`. Omit fields you don't need. MPG prints the hardware IDs of all detected serial ports at startup — look for lines like:

``` ini
Serial Port : /dev/ttyUSB0 = [0x1a86:0x7523::1-4]
```

---

### Modbus TCP

Reads a device over an IP network. Supports devices with a built-in Ethernet port and RS-485-to-TCP converters.

```ini
[transport.inverter]
transport = modbus_tcp
protocol_version = eg4_18kpv
host = 192.168.1.100
port = 502
read_interval = 15
bridge = transport.timescaledb
device_manufacturer = EG4
device_model = 18KPV
device_serial_number = 4066670074
```

| Setting | Default | Description |
| --- | --- | --- |
| `host` | *(required)* | IP address or hostname of the Modbus TCP device. |
| `port` | `502` | TCP port. Standard Modbus port is 502. |
| `timeout` | `7` | Connection timeout in seconds. |
| `retries` | `3` | Reconnect attempts on connection failure. |

MPG caches and reuses the TCP client across multiple transports pointed at the same `host:port`. This means two transport sections connecting to the same device share a single underlying connection automatically.

---

### Modbus TLS

Reads a Modbus device over an encrypted TLS connection. Used for devices exposed across untrusted networks.

```ini
[transport.secure_inverter]
transport = modbus_tls
protocol_version = eg4_18kpv
host = 192.168.1.100
port = 502
certfile = client.crt
keyfile = client.key
hostname = inverter.local
read_interval = 30
bridge = transport.mqtt
```

| Setting | Default | Description |
| --- | --- | --- |
| `host` | *(required)* | IP address or hostname of the device. |
| `port` | `502` | TLS-wrapped Modbus port. |
| `certfile` | *(empty)* | Client certificate filename, relative to the `config/` directory. |
| `keyfile` | *(empty)* | Client private key filename, relative to the `config/` directory. |
| `hostname` | *(same as `host`)* | TLS SNI hostname, if different from `host`. |
| `timeout` | `7` | Connection timeout in seconds. |
| `retries` | `3` | Reconnect attempts on failure. |

---

### Modbus UDP

Reads a Modbus device over UDP. Uncommon but supported for devices or gateways that use UDP transport.

```ini
[transport.udp_device]
transport = modbus_udp
protocol_version = srne_v3.9
host = 192.168.1.50
port = 502
read_interval = 20
bridge = transport.mqtt
```

| Setting | Default | Description |
| --- | --- | --- |
| `host` | *(required)* | IP address of the UDP endpoint. |
| `port` | `502` | UDP port. |
| `timeout` | `7` | Read timeout in seconds. |
| `retries` | `3` | Retry attempts on no response. |

---

### PACE 5048

A read-only variant of [Modbus RTU](#modbus-rtu) for PACE 5048 devices. It takes the same settings, sends every read as Modbus function 03 (including registers a protocol map lists as input registers), skips coils and discrete inputs, and never writes.

```ini
[transport.pace]
transport = pace_5048
protocol_version = pace_bms_v1.3
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 15
bridge = transport.mqtt
```

### Serial Pylon

Reads a Pylontech (or Pylon-compatible) battery over RS485 using the Pylon ASCII command protocol. A command/response protocol built on `serial_frame_transport`, with fixed `~` and carriage-return frame markers; see [Pylon Batteries](../devices/Pylon.md) for wiring, addressing and troubleshooting.

```ini
[transport.pylon_battery_1]
transport = serial_pylon
protocol_version = pylon_rs485_v3.3
port = /dev/ttyUSB0
baudrate = 9600
address = 2
read_interval = 15
bridge = transport.mqtt

[transport.pylon_battery_2]
transport = serial_pylon
protocol_version = pylon_rs485_v3.3
port = /dev/ttyUSB0
baudrate = 9600
address = 3
read_interval = 15
bridge = transport.mqtt
```

| Setting | Default | Description |
| --- | --- | --- |
| `port` | `/dev/ttyUSB0` | Serial port path. Hardware-ID addressing works as described under [Modbus RTU](#modbus-rtu). |
| `baudrate` | `9600` | Baud rate. Must match the battery's DIP setting (`9600` or `115200`). Also accepted as `baud`. |
| `address` | `0` | Battery address, 0-255 (Pylon batteries usually start at 2). Also accepted as `unit_id`. |
| `ignore_checksum_errors` | `false` | Decode responses that fail the Pylon checksum instead of discarding them. Leave off unless the firmware is known to send bad checksums. |
| `command_info` | *(the address)* | The INFO byte, in hex, sent with the commands that take a battery number (analog, alarm, charge/discharge management, serial number, software version). `ff` asks for the totals of the whole battery stack. |
| `timeout` | `5.0` | Seconds to wait for each response. Accepted in the config, but not offered in the web UI. |

The port is opened when the gateway starts, so a missing adapter stops it early. Several batteries can share one port: add one section per address with the same `port` and `baudrate`. Each section is a separate device. On connect MPG asks the battery for its protocol version and uses it in later requests. Commands that get no valid response are skipped for that cycle, and bridges that require complete cycles will not write that poll.

---

### Serial VE.Bus

Reads a Victron VE.Bus device (Multi, MultiPlus, Quattro, Phoenix inverter) through an MK3-USB (or MK2 / MK2.2) interface, using Victron's MK2 serial protocol. **Read-only unless you turn writes on** (see [Writes](#serial-vebus-writes)). Built on `serial_base` with its own wire layer (`serial_mk2_client`), because MK2 frames are `<Length> 0xFF <Command> <Data...> <Checksum>` with no start marker. See [Victron](../devices/Victron.md#11-vebus-serial-access-via-mk3-usb) for wiring, what is published and what is verified.

```ini
[transport.vebus]
transport = serial_vebus
protocol_version = victron_mk3usb_vebus
port = /dev/ttyUSB0
baudrate = 2400
address = 0
read_interval = 15
bridge = transport.mqtt
```

| Setting | Default | Description |
| --- | --- | --- |
| `port` | `/dev/ttyUSB0` | Serial port path of the MK3-USB. Hardware-ID addressing works as described under [Modbus RTU](#modbus-rtu). |
| `baudrate` | `2400` | 2400 baud, 8N1 (MK2 protocol 3.1, which lists the MK3 USB). Also accepted as `baud`. |
| `address` | `0` | VE.Bus device address, 0 to 31 (`0x1F`). One section per device: a three-phase system is three devices, usually addresses 0, 1 and 2. |
| `timeout` | `1.0` | Seconds to wait for each response. Victron advises 500 ms, and more than 750 ms for the MasterMultiLED frame, so keep it above that. |
| `write_enabled` | `false` | Standard [write safety](#write-safety-system) switch. Does nothing on its own: see the two opt-ins below. `write_type = relaxed` / `unsafe` as usual. |
| `allow_panel_writes` | `false` | Allow the `S` remote-panel command: switch position and input current limit. |
| `allow_setting_writes` | `false` | Allow writing the settings the map marks `W` (EEPROM). |
| `write_min_interval` | `30` | Minimum seconds between two writes of the same target (the panel, or one setting). |

Devices on one MK3-USB share the port: add one section per address with the same `port`. The transport tells the interface which device to talk to (the `A` command) only when the address changes, and holds the bus for the whole address-then-command sequence, so devices read in parallel never get each other's answers. The first time a value is read the transport asks the device for its scale and offset, applies them, and caches them for the connection; the map therefore sees fixed units. Rows marked `startup` in the `read interval` column (versions, settings) are read once per connection by `serial_base` and republished each cycle from memory. A command the device reports as not supported is skipped and does not make the cycle incomplete. After three commands in a row get no answer the rest of the cycle is skipped and the transport reconnects on the next one. A full cycle is roughly twenty exchanges at 2400 baud, so a `read_interval` of 10 seconds or more is sensible.

#### Serial VE.Bus writes

Writing is off until the section sets `write_enabled = true` **and** at least one of `allow_panel_writes` / `allow_setting_writes`; the two are separate on purpose, so allowing the input current limit never allows EEPROM writes. Only rows marked `W` in the protocol map can be written (the shipped map marks the panel rows `switch_state` and `input_current_limit_control`, and the settings `setting_absorption_voltage`, `setting_float_voltage`, `setting_bulk_current`, `setting_input_current_limit_ac1` and `_ac2`); RAM variables and the flag settings can never be written.

```ini
[transport.vebus]
transport = serial_vebus
protocol_version = victron_mk3usb_vebus
port = /dev/ttyUSB0
address = 0
write_enabled = true
allow_panel_writes = true
allow_setting_writes = false
write_min_interval = 30
bridge = transport.mqtt
```

Every write passes these layers, in order: write mode, the opt-in, the `W` allow list, validation at connect (the panel frame reports its limits and a switch register, each writable setting is supported and holds a value inside the device's own limits; 90 % of the probes must pass, `relaxed` waives the score, `unsafe` skips everything below), the device's own limits (nothing is clamped silently, an input current limit of 0 is refused), read-before-write (a value already there is not written, a switch write re-sends the current limit and a limit write keeps the switch state), `write_min_interval`, read-back with a log line saying whether the device took it, and a log line for every write and every refusal. A range in the row's `values` column tightens the device's limits. See [Victron](../devices/Victron.md#vebus-writes) for the details and what is unverified.

The DC and AC info frames and the MasterMultiLED frame describe the whole VE.Bus system, not one device, so every section of a multi-device system publishes the same values for them; use `variable_mask` on the additional sections to publish them once.

---

### Serial Frame

A generic listen-only reader for devices that stream SOI/EOI framed messages over a serial port, and the framing family that command/response protocols such as [Serial Pylon](#serial-pylon) build on. Used directly it sends nothing: each read waits for one frame and decodes it through the protocol's input registry map, treating the frame as a flat array of bytes keyed by byte index. Without a protocol map the raw frame is returned as hex under `raw_frame`. Built on `serial_base`, and meant as a starting point: override `_decode_frame()` (and `_encode_frame()` for writes) in a subclass for a real protocol.

```ini
[transport.frame_listener]
transport = serial_frame_transport
port = /dev/ttyUSB0
baudrate = 9600
soi = 7E
eoi = 0D
timeout = 5.0
```

| Setting | Default | Description |
| --- | --- | --- |
| `port` | `/dev/ttyUSB0` | Serial port path. Hardware-ID addressing works as described under [Modbus RTU](#modbus-rtu). |
| `baudrate` | `9600` | Baud rate. Also accepted as `baud`, the name this transport used before it moved onto `serial_base`. |
| `soi` | `7E` | Start-of-information marker: hex (`7E` or `0x7E`) or literal characters. |
| `eoi` | `0D` | End-of-information marker, in the same format. |
| `timeout` | `5.0` | Seconds to wait for a frame. |
| `async_mode` | `false` | Read in a background thread and deliver each frame to the `on_message` callback. The port then belongs to this section; it cannot be shared. |

The port is opened when the transport first connects, so a device that is not plugged in yet does not stop the gateway: the open is retried on every cycle. Writing is only attempted when `write_type` is set to something other than `read`, and the default encoder is a placeholder, so a writing protocol needs its own `_encode_frame()`.

---

### Serial Bluetooth

Reads batteries (and other devices) that stream their data over Bluetooth Low Energy. `serial_bluetooth` is the framing family for them, built on `serial_base` like the other serial transports; each manufacturer has a transport of its own on top of it, because each speaks its own protocol. Install the `bleak` library (it is in `requirements.txt`), and close the manufacturer's phone app first: most batteries accept one connection at a time.

| Transport | Batteries | `protocol_version` |
| --- | --- | --- |
| `serial_bluetooth_jbd` | JBD / Xiaoxiang / Overkill Solar and white-labels | `jbd_bms` |
| `serial_bluetooth_eg4` | EG4 LL, LL-S, LifePower4 | `eg4_ll_s` |
| `serial_bluetooth_pace` | PACEEX smart BMS | `paceex_bms` |
| `serial_bluetooth_jk` | JK (Jikong) BMS, JK-PB series | `jk_bms_ble` |
| `serial_bluetooth_daly` | Daly smart BMS | `daly_bms_d2` or `daly_bms_x81` |
| `serial_bluetooth_renogy` | Renogy with a BT-1 / BT-2 module | `renogy_bms` |
| `serial_bluetooth_litime` | LiTime, Redodo, ECO-WORTHY T-series, Starry Sea | `litime_bms` |
| `serial_bluetooth_ant` | ANT BMS | `ant_bms` |
| `serial_bluetooth_seplos` | Seplos V2 BMS | `seplos_bms_v2` |

```ini
[transport.jk_battery]
transport = serial_bluetooth_jk
protocol_version = jk_bms_ble
bluetooth_address = C8:47:80:12:34:56
read_interval = 15
```

| Setting | Default | Description |
| --- | --- | --- |
| `bluetooth_address` | none (required) | The device's MAC address, the UUID macOS shows instead, or `name:<local name>`. `port` is accepted as an alias. |
| `adapter` | system default | Bluetooth adapter, such as `hci1` on Linux. |
| `timeout` | `5.0` | Seconds to wait for a response. |
| `scan_timeout` | `10.0` | Seconds to look for the device before giving up. |
| `connect_timeout` | `20.0` | Seconds to connect and discover services. |
| `service_uuid`, `notify_uuid`, `write_uuid` | the protocol's own | Override for a rebranded device that uses different characteristics. |
| `password` | empty | JBD and ANT only: the battery's connection password, for a locked battery. |
| `address` | `0` | EG4 only: the Modbus unit id (`1` to `247`; the battery answers on `1`). |

A device that is out of range when the gateway starts does not stop it: it is looked for again on every cycle, and a link that drops is rebuilt on the next read. See [Bluetooth Batteries](../devices/Bluetooth.md) for each protocol, troubleshooting and the known limits.

---

### Serial Kaco (Schüco SGI)

Reads Schüco SGI string inverters, which are built like Kaco inverters, with the **Kaco standard protocol** on RS485. The inverter has no registers: the gateway sends `#<address><command>` and the inverter answers with one line of ASCII values. The transport reads commands `0` (measurements), `3` (yield and operating hours), `8` (firmware) and `9` (type), and is read-only. The `register` column of the protocol map holds text keys: `0,2` is the second value of command `0` (see [Text Keys](protocols.md#text-keys-labels-and-obis-codes)).

```ini
[transport.schuco]
transport = serial_kaco
protocol_version = schuco_whitelabeled
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 15
bridge = transport.mqtt
```

| Setting | Default | Description |
| --- | --- | --- |
| `port` | `/dev/ttyUSB0` | Serial port path. Hardware-ID addressing works as described under [Modbus RTU](#modbus-rtu). |
| `baudrate` | `9600` | Also accepted as `baud`. |
| `address` | `1` | The inverter's RS485 address, 1-32. Also accepted as `unit_id`. |
| `timeout` | `3.0` | Seconds to wait for a reply. |
| `ignore_checksum_errors` | `false` | Decode a command `0` reply that fails its checksum instead of discarding it. |

The type and firmware are read once per connection. Each inverter on a shared bus gets its own section with the same `port` and its own `address`.

#### Through a serial server

`serial_network_kaco` reads the same protocol through a Wi-Fi or Ethernet serial server on the RS485 bus. Set the module to transparent mode (not Modbus conversion) with 9600 8N1.

```ini
[transport.schuco]
transport = serial_network_kaco
protocol_version = schuco_whitelabeled
host = 192.168.1.50
port = 8899
address = 1
read_interval = 15
bridge = transport.mqtt
```

| Setting | Default | Description |
| --- | --- | --- |
| `host` | | IP address or hostname of the serial server. Required. |
| `port` | `8899` | TCP or UDP port of the serial server. |
| `network_protocol` | `tcp` | `tcp` or `udp`. |
| `address` | `1` | The inverter's RS485 address, 1-32. Also accepted as `unit_id`. |
| `timeout` | `5.0` | Seconds to wait for a reply. |
| `connect_timeout` | `10.0` | Seconds the connection attempt may take. |
| `ignore_checksum_errors` | `false` | Decode a command `0` reply that fails its checksum instead of discarding it. See [Schüco](../devices/Schuco.md) for wiring and which models apply. |

---

### Serial MaxComm (SolarMax)

Reads SolarMax S, P and MT series inverters with the **MaxComm** text protocol, which the older SolarMax inverters speak on their RS485 port and, with a network card, on TCP port 12345. (The newer SMT and SP inverters also answer Modbus TCP: see [SolarMax](../devices/Solarmax.md) and the `solarmax` protocol.) The inverter has no registers: the gateway asks for a list of three or four letter keys (`PAC`, `UDC`, `KT0`) and the inverter returns each key's value in hexadecimal. A command/response protocol, so one master asks and the inverters answer; several inverters share a bus by their address.

The two transports differ only in the wire. `serial_maxcomm` opens an RS485 port (it is built on `serial_frame_transport`, with `{` and `}` as the frame markers). `serial_network_maxcomm` opens a TCP connection to an inverter's network card, or to a Wi-Fi or Ethernet serial server on the RS485 bus (it is built on `serial_network`). Both read the `solarmax_maxcomm` protocol, whose `register` column holds the MaxComm keys (see [Text Keys](protocols.md#text-keys-labels-and-obis-codes)) and are read-only.

```ini
[transport.solarmax_s6000]
transport = serial_maxcomm
protocol_version = solarmax_maxcomm
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 15
bridge = transport.mqtt

[transport.solarmax_network]
transport = serial_network_maxcomm
protocol_version = solarmax_maxcomm
host = 192.168.1.80
port = 12345
address = 1
read_interval = 15
bridge = transport.mqtt
```

| Setting | Default | Description |
| --- | --- | --- |
| `port` | `/dev/ttyUSB0` (RS485) or `12345` (network) | Serial port path, or the TCP port of the inverter's network card. Hardware-ID addressing works as described under [Modbus RTU](#modbus-rtu). |
| `host` | none (required for the network transport) | IP address or hostname of the inverter or the serial server. |
| `baudrate` | `9600` | RS485 only. Must match the inverter's setting. Also accepted as `baud`. |
| `address` | `0` | The inverter's address, 0-255 (an inverter's default is usually 1). The gateway writes it as two hexadecimal digits. Also accepted as `unit_id`. |
| `keys_per_query` | `16` | How many keys one request asks for, 1 to 40. An inverter answers only so many in one frame, so the keys are sent in batches. Lower it if replies are cut off. |
| `ignore_checksum_errors` | `false` | Decode replies that fail the MaxComm checksum or length check instead of discarding them. Leave off unless a link is known to reformat frames. |
| `timeout` | `5.0` | Seconds to wait for a reply. The RS485 client reads one byte at a time, so a reply of 150 characters takes about 1.5 s; do not set it lower than 3. |

The keys that are read once per connection (address, type, software version, build number, installed power) are queried first and then served from memory on later cycles; the rest are queried every cycle in batches. A key a model does not have is simply missing from its reply and produces no value. MaxComm is not publicly documented, and the keys and scales come from community reverse engineering (see the header of `protocols/solarmax/solarmax_maxcomm.holding_registry_map.csv`).

---

### Serial HDLC

The framing family for protocols that wrap each message in `0x7E` flags with `0x7D` byte stuffing and a 16-bit PPP frame check sequence, as [Serial ComLynx](#serial-comlynx) does. It is not meant to be configured directly: a protocol subclasses it and supplies `build_frame()` and `decode_frame()`. It is built on `serial_base`, with its own wire layer, `serial_hdlc_client`.

The client adds the flags, the byte stuffing and the FCS when it writes, and removes them when it reads, so a protocol only ever sees the message content. It discards a frame whose checksum is wrong, accepts a flag shared between two frames or doubled, and drops an incoming frame identical to the last message it wrote, which is the echo that many half-duplex RS485 adapters produce. This family exists because `serial_frame_transport` cannot frame messages whose start and end markers are the same byte.

| Setting | Default | Description |
| --- | --- | --- |
| `port` | `/dev/ttyUSB0` | Serial port path. Hardware-ID addressing works as described under [Modbus RTU](#modbus-rtu). |
| `baudrate` | `9600` | Baud rate. Also accepted as `baud`. A protocol sets its own default. |
| `timeout` | `5.0` | Seconds to wait for a valid frame. A protocol sets its own default. |

The port is opened when the transport first connects, so a device that is not there yet is retried every cycle.

---

### Serial ComLynx

Reads a Danfoss solar inverter over its RS485 ComLynx port. The transport works with any ComLynx node; three protocols cover the four families: `danfoss_tlx` (TripleLynx TLX, TLX Pro and TLX Pro+, and FLX, which has no map of its own), `danfoss_slx` (SLX) and `danfoss_ulx` (UniLynx ULX). **ComLynx is not Modbus**: the gateway asks the inverter for one parameter at a time and the inverter answers with that parameter, so each registry row is one request. Built on [Serial HDLC](#serial-hdlc). Read-only. See [Danfoss Inverters](../devices/Danfoss.md). Rows marked `RD` in the registry map are not requested.

```ini
[transport.danfoss_tlx]
transport = serial_comlynx
protocol_version = danfoss_tlx
port = /dev/ttyUSB0
baudrate = 19200
network = 1
subnet = 0
address = 3
read_interval = 10
bridge = transport.mqtt
```

| Setting | Default | Description |
| --- | --- | --- |
| `port` | `/dev/ttyUSB0` | Serial port path. Hardware-ID addressing works as described under [Modbus RTU](#modbus-rtu). |
| `baudrate` | `19200` | Baud rate. ComLynx runs at 19200 baud, 8N1. Also accepted as `baud`. |
| `address` | `0` | Node address of the inverter, 0-254. Also accepted as `unit_id`. |
| `network` | `1` | Network number of the inverter, 1-14. Decimal. |
| `subnet` | `0` | Subnet number of the inverter, 0-14. Decimal. |
| `master_address` | `2` | Node address MPG uses for itself, 0-254. The master is always network 0, subnet 0. |
| `timeout` | `1.0` | Seconds to wait for each reply. Inverters answer within 60 ms (UniLynx within 100 ms). |
| `scan` | `false` | Scan the RS485 network when first connecting and log every node found; if the configured node is not there and exactly one node is, that node is used. |
| `scan_timeout` | `0.2` | Seconds each scan ping waits for a reply. |

A ComLynx node is addressed by its network, subnet and node address. Tools such as evcc print it in hex (`c-6-b1`); in MPG each part is decimal (`network = 12`, `subnet = 6`, `address = 177`). Several inverters on one RS485 bus share a `port` and `baudrate`; add one section per inverter.

The registry map's `register` column is `0xMMIISS.N`: the destination module `MM` (8 is the TLX, FLX and SLX communication board; UniLynx uses 1-3 DC, 4 AC, 13 RS485 bridge and 14 display), the parameter index `II`, the sub-index `SS`, and `N` the byte offset within the four value bytes of the reply. The value bytes arrive least significant byte first, so the protocol file sets `byteorder` to `little_endian_byte_swap-DCBA`. The register `0x13` is the Get Node Information message, whose reply holds the product number (offset 0) and the serial number (offset 12).

With `scan = true` MPG first scans the bus as the guide describes (a broadcast ping to each network, then each subnet that answered, then each address, and Get Node Information from every node that replied); a subnet with a node on it takes about a minute. See [Danfoss](../devices/Danfoss.md#81-finding-the-node-on-the-rs485-bus). On connect MPG pings the inverter and logs its product and serial number. **Inverters sleep at night and do not answer** (a UniLynx powers down completely); that is not an error, and MPG stays disconnected without warnings and tries again every cycle. A parameter the inverter does not support is skipped quietly.

---

### Serial Network EtherLynx

Reads a Danfoss TLX Pro, TLX Pro+, FLX or SLX inverter over its Ethernet port with **EtherLynx**, the UDP version of ComLynx (UniLynx has no Ethernet port). It is built on `serial_network`, but needs no serial server: `host` is the inverter itself, `port` defaults to `48004` and `network_protocol` must be `udp`. It reads the same registry maps as [Serial ComLynx](#serial-comlynx), so `protocol_version` is `danfoss_tlx` or `danfoss_slx`. On connecting it pings the inverter and takes its serial number from the reply, which it needs to address the inverter. There is no product number (EtherLynx has no Get Node Information message). See [Danfoss](../devices/Danfoss.md#82-etherlynx-the-ethernet-port).

```ini
[transport.danfoss_tlx]
transport = serial_network_etherlynx
protocol_version = danfoss_tlx
host = 192.168.1.60
read_interval = 10
bridge = transport.mqtt
```

| Setting | Default | Description |
| --- | --- | --- |
| `host` | none (required) | IP address of the inverter. |
| `port` | `48004` | UDP port. |
| `timeout` | `3.0` | Seconds to wait for a reply; a request that gets none is sent once more with the same transaction number. |
| `scan` | `false` | On the first connection, broadcast one ping and log every inverter on the network with its IP address and serial number. |
| `scan_address` | `255.255.255.255` | Where the scan ping is sent; use the directed broadcast address (for example `192.168.1.255`) on a gateway with several network interfaces. |
| `scan_timeout` | `2.0` | Seconds the scan waits for answers. |

---

### Serial Delta

Reads a Delta Solivia or RPI solar inverter over its RS485 port with Delta's own public protocol. **It is not Modbus**: the gateway asks one inverter for a block of data and the inverter answers with the whole block, framed as `STX ENQ address length command sub-command data CRC ETX` with a CRC-16 checksum. Built on `serial_length_transport` and read-only. See [Delta RPI Solar Inverters](../devices/Delta.md). Inverters switched to SunSpec use a Modbus RTU transport and `delta_rpi_sunspec` instead, described on the same page.

```ini
[transport.delta]
transport = serial_delta
protocol_version = delta_rpi_m_series
port = /dev/ttyUSB0
baudrate = 19200
address = 1
read_interval = 10
bridge = transport.mqtt
```

| Setting | Default | Description |
| --- | --- | --- |
| `port` | `/dev/ttyUSB0` | Serial port path. Hardware-ID addressing works as described under [Modbus RTU](#modbus-rtu). |
| `baudrate` | `19200` | Baud rate. The protocol also allows 2400, 4800, 9600 and 38400. Also accepted as `baud`. |
| `address` | required | Inverter address, 1-254, set in the inverter's menu. Also accepted as `unit_id`. |
| `timeout` | `1.0` | Seconds to wait for a response. Inverters answer within milliseconds. |

The registry map's `register` column is `0xCCSS.N`: the guide's command and sub-command as one number (`0x6001` measurement data, `0x6002` setup data, `0x0000` identification, `0x0040` software version) and `N` the byte offset into the response. One request returns a whole block. Values are big-endian, so no row needs an adjustment, and sub-commands of `0x80` and above are writes, which this transport refuses.

The data block layout depends on the inverter variant. On connect MPG sends the identification request and compares the variant with the protocol file's `variants` list, and **warns if they differ**, because the values would be misread without any other error. After every exchange the transport waits the gap Delta's timing table asks for between frames (3 to 48 ms, depending on the baud rate).

**Inverters sleep at night and do not answer**; that is not an error, and MPG stays disconnected without warnings and tries again every cycle.

---

### Serial M-Bus

Reads **M-Bus** meters, the meter bus of EN 13757. The protocol shipped is `socomec_countis_p_mbus` for the Socomec Countis P06, P36 and P46, but the transport reads any meter that answers REQ_UD2 with variable-data telegrams. M-Bus is a master and slave bus: the gateway sends a short frame and the meter answers with a telegram of self-describing **data records** (a DIF, a VIF and a little-endian value). A meter that has more than one telegram marks the first with `1F`, and the gateway asks again with the frame count bit toggled until the last (`0F`). The Countis P has seven.

`serial_mbus` opens a serial port (an RS485 adapter or an M-Bus level converter) at **2400 baud, 8 data bits, even parity, 1 stop bit**. `serial_network_mbus` opens a TCP connection to an M-Bus gateway, or to a serial server on the level converter set to a transparent TCP server. Both are read-only, and both read the protocol's `register` column as the records' bytes (see [Text Keys](protocols.md#text-keys-labels-and-obis-codes)):

| Register | Meaning |
| --- | --- |
| `1:04 06` | Telegram 1, the record whose DIF is 04 and VIF is 06 |
| `3:04 86 FC 01` | Telegram 3, DIF 04 and the VIF and VIFE bytes 86 FC 01 |
| `1:04 06#2` | The second record in telegram 1 with those bytes (the meter repeats a DIF and VIF, and only the order tells the records apart) |

```ini
[transport.countis_p]
transport = serial_mbus
protocol_version = socomec_countis_p_mbus
port = /dev/ttyUSB0
address = 1
read_interval = 30
bridge = transport.mqtt

[transport.countis_p_network]
transport = serial_network_mbus
protocol_version = socomec_countis_p_mbus
host = 192.168.1.90
port = 10001
address = 1
read_interval = 30
bridge = transport.mqtt
```

| Setting | Default | Description |
| --- | --- | --- |
| `port` | `/dev/ttyUSB0` (RS485) or `10001` (network) | Serial port path, or the TCP port of the gateway. |
| `host` | none (required for the network transport) | IP address or hostname of the gateway. |
| `address` | `0` | The meter's primary address, 0 to 250. Several meters share a bus by address: give each its own section with the same port. |
| `send_nke` | `true` | Reset the link with SND_NKE before every read, so the meter always starts with its first telegram. |
| `max_telegrams` | `8` | The most telegrams one read collects, 1 to 32. A telegram cannot be skipped, so a read collects 1 to the highest telegram the protocol map needs, never more than this. |
| `ignore_checksum_errors` | `false` | Decode telegrams that fail their checksum or length check instead of discarding them. |
| `timeout` | `5.0` | Seconds to wait for each telegram. A telegram of 230 bytes takes about a second at 2400 baud. |

M-Bus is slow, so keep `read_interval` at 30 seconds or more. The records that are read once per connection (the meter's information telegram, number 7) are read only on the first cycle, and an enabled row in a higher telegram makes every cycle collect the telegrams before it. A value the meter marks not available (7F, 7FFF or 7FFFFFFF, such as the second and third phase of a single-phase meter) is left out.

---

### Serial Network

Reads batteries (and other devices) whose serial port is on the Wi-Fi or Ethernet network, through a serial server: a module with a UART on one side and a TCP or UDP socket on the other. `serial_network` is the framing family for them, built on `serial_base` like the other serial transports; each manufacturer has a transport of its own on top of it, because each speaks its own protocol. It uses only Python's standard library. The serial server must be transparent (raw bytes in both directions) and must be the only client of its socket: most modules accept one TCP client at a time, so close any vendor tool first. A module set to convert to Modbus TCP is read by [Modbus TCP](#modbus-tcp) instead.

| Transport | Batteries | `protocol_version` |
| --- | --- | --- |
| `serial_network_jbd` | JBD / Xiaoxiang / Overkill Solar and white-labels | `jbd_bms` |
| `serial_network_eg4` | EG4 LL, LL-S, LifePower4 | `eg4_ll_s` |
| `serial_network_pace` | PACEEX smart BMS | `paceex_bms` |
| `serial_network_jk` | JK (Jikong) BMS, JK-PB series (UART protocol `000`) | `jk_bms_4g_gps_serial` |
| `serial_network_daly` | Daly smart BMS | `daly_bms_d2` or `daly_bms_x81` |
| `serial_network_renogy` | Renogy Smart Lithium | `renogy_bms` |
| `serial_network_seplos` | Seplos V2 BMS | `seplos_bms_v2` |
| `serial_network_kaco` | Schüco SGI string inverters (Kaco standard protocol) through a serial server | `schuco_whitelabeled` |
| `serial_network_maxcomm` | SolarMax S / P / MT inverters (MaxComm, TCP port 12345) | `solarmax_maxcomm` |
| `serial_network_mbus` | Socomec Countis P M-BUS meters through an M-Bus gateway | `socomec_countis_p_mbus` |
| `serial_network_etherlynx` | Danfoss TLX Pro, FLX and SLX inverters on their Ethernet port (UDP 48004, no serial server); see [Serial Network EtherLynx](#serial-network-etherlynx) | `danfoss_tlx` or `danfoss_slx` |

```ini
[transport.jbd_battery]
transport = serial_network_jbd
protocol_version = jbd_bms
host = 192.168.1.50
port = 8899
read_interval = 15
```

| Setting | Default | Description |
| --- | --- | --- |
| `host` | none (required) | IP address or hostname of the serial server. |
| `port` | `8899` | TCP or UDP port of the serial server (the factory default of several common modules, not a standard). |
| `network_protocol` | `tcp` | `tcp`, or `udp` for a module that exchanges datagrams. |
| `timeout` | `5.0` | Seconds to wait for a response. |
| `connect_timeout` | `10.0` | Seconds to allow for opening the connection. |
| `address` | `0` | EG4: the Modbus unit id (`1` to `247`). JK: the terminal number. The other protocols have no address. |

There is no `baudrate`: the serial settings belong to the module and must match the battery. A module that is off the network when the gateway starts does not stop it: it is tried again on every cycle, a connection the module closed while idle is reopened before the next request, and any other failure is recovered on the next cycle. See [Wi-Fi and Ethernet Batteries](../devices/Network.md) for module setup, each protocol, troubleshooting and the known limits.

---

### CAN Bus

Reads a device connected via CAN bus. CAN bus is a passive broadcast protocol — MPG listens to the bus and caches all messages, then processes them against the protocol map at the configured read interval.

```ini
[transport.bms]
transport = canbus
protocol_version = pylon_can
port = can0
interface = socketcan
baudrate = 500000
read_interval = 5
bridge = transport.mqtt
```

| Setting | Default | Description |
| --- | --- | --- |
| `port` | *(required)* | CAN interface name. For socketcan: `can0`, `can1`. For slcan: serial port path. Also accepts `channel`. |
| `interface` | `socketcan` | CAN adapter mode. `socketcan` for candlelight/gs_usb adapters; `slcan` for serial CAN adapters. |
| `baudrate` | `500000` | CAN bus bitrate. Common values: `250000`, `500000`. Overridden by protocol defaults if set in the protocol JSON. |
| `cache_timeout` | `120` | Seconds to retain a CAN message in cache before expiring it. |
| `serial_number` | *(autodetect)* | Device serial number. Leave unset and MPG picks the frame that looks most like a serial number and logs its CAN ID. |
| `serial_number_can_id` | *(autodetect)* | CAN ID known to carry the serial number (decimal or hex). Skips the autodetect. |
| `address` | `0` | Device address added to the CAN ID of every row, for protocols that number their devices that way (the Pylontech high-voltage protocol: 0-15). One section per device, all on the same `channel`. Ignored with a warning by every other protocol, and refused if outside the protocol's range. |
| `poll_frames` | *(the protocol's)* | Request frames to transmit so a device answers, as `ID:HEXDATA` separated by semicolons (for example `0x4200:0000000000000000;0x4200:0200000000000000`). A value here replaces the protocol's own; `none` turns them off. IDs above `0x7FF` are sent as extended frames. Only the Pylontech high-voltage protocol asks for any by default. |
| `poll_interval` | `5` | Seconds between transmissions of the `poll_frames`. |
| `write_enabled` / `write_type` | off | Allow MPG to transmit. See [Writing to a CAN device](#writing-to-a-can-device). |

#### Writing to a CAN device

CAN is passive by default. With `write_enabled = true` (or `write_type = relaxed` / `unsafe`) MPG can transmit a frame for each protocol row marked `W` or `WO` in the `writable` column. **None of the shipped CAN protocols mark a row writable**, so nothing is sent unless you add such a row yourself; transmitting to a battery or inverter can change its behavior, so test carefully.

- On startup MPG refuses to enable writing unless the CAN interface is open, at least one row is writable and frames are being received. `write_type = relaxed` waives the traffic check; `write_type = unsafe` skips validation and the per-value range check.
- A value is converted with the row's unit multiplier and placed at the row's byte offset in the frame, big-endian unless the row sets another byte order. Supported types: `BYTE`, `USHORT`, `SHORT`, `UINT`, `INT`. Bytes outside the field come from the last frame MPG sent with that ID, else the last frame seen on the bus, else zeros.
- IDs above `0x7FF` are sent as extended (29-bit) frames. A frame carries at most 8 bytes.

#### CAN Bus Adapter Setup

The primary adapter used to develop and test MPG is the [FYSETC UCAN](https://www.fysetc.com/products/fysetc-ucan-board), a CANable v1.0-compatible USB adapter. These are widely available. Most ship with candlelight firmware (socketcan) by default. slcan firmware is also available at [canable.io](https://canable.io/updater/canable1.html).

**Candlelight / socketcan** adapters appear as a `gs_usb` device. The CAN interface appears as a network interface — check with `ip link show` and bring it up with:

```bash
sudo ip link set can0 type can bitrate 500000
sudo ip link set can0 up
```

**slcan** adapters appear as a serial device. Set `interface = slcan` and `port` to the serial path.

CAN bus support is primarily developed and tested on Linux. USB CAN adapters on Windows require additional driver work; Linux is strongly recommended.

---

### Enphase REST

Reads an Enphase IQ Gateway (Envoy) over its local HTTPS REST API. A single transport polls several JSON endpoints and decodes the fields the protocol map names; see [Enphase](../devices/Enphase.md) for the endpoints, getting a token and known limitations.

```ini
[transport.enphase]
transport = enphase_rest
protocol_version = enphase_iq_gateway_rest
host = 192.168.1.50
token = eyJraWQiOi...
read_interval = 15
bridge = transport.mqtt
```

To have MPG fetch and renew the token itself, give it the Enlighten account instead of `token`. The gateway serial number is read from the gateway, or set `device_serial_number`:

```ini
enlighten_username = me@example.com
enlighten_password = your-password
```

| Setting | Default | Description |
| --- | --- | --- |
| `host` | *(required)* | Gateway hostname or IP address. Use a DHCP reservation or static IP. |
| `port` | `443` | TCP port. `80` is the default when `use_https = false`. |
| `use_https` | `true` | Firmware 7.x and later serves HTTPS only. Set `false` for older firmware, which uses plain HTTP. |
| `verify_tls` | `false` | The gateway has a self-signed certificate, so verification is off by default. |
| `ca_cert` | *(empty)* | CA bundle or certificate to verify the gateway against; setting it turns verification on. The certificate must match the name or address in `host`. |
| `auth_type` | `bearer` | `bearer` (JWT, firmware 7.x+), `digest` (older firmware) or `none`. |
| `token` | *(empty)* | The JWT, valid for a year. |
| `token_file` | *(empty)* | File holding the JWT, used when `token` is empty. Keeps the secret out of `config.cfg`. |
| `enlighten_username`, `enlighten_password` | *(empty)* | Enphase account used only to fetch and renew the JWT from Enphase, never sent to the gateway. A token missing or within `token_refresh_days` of expiry is renewed when the transport connects, and again after a `401`. A failed renewal is retried after 15 minutes. The renewed token is held in memory and is not written to `config.cfg`, so a restart fetches a new one. |
| `token_refresh_days` | `14` | Renew the token this many days before it expires. |
| `username`, `password` | `envoy`, *(empty)* | Digest authentication only. The password defaults to the last six digits of the gateway serial number. |
| `timeout` | `10.0` | Seconds to wait for each response. |
| `request_delay` | `0.5` | Seconds between requests within one cycle. The gateway throttles rapid-fire requests. |
| `read_interval` | `15` | Seconds between cycles. Do not go below 10. |

**Protocol maps for REST.** The gateway has no registers. A REST protocol is [text-keyed](protocols.md#text-keys-labels-and-obis-codes) and its `register` column is `<endpoint>#<json path>[|<aggregate>]`:

| `register` cell | Reads |
| --- | --- |
| `/api/v1/production#wattsNow` | the `wattsNow` field of that endpoint |
| `/ivp/livedata/status#meters.pv.agg_p_mw` | a nested field; path segments are separated by `.` |
| `/ivp/meters/readings#0.activePower` | list elements by index (negative counts from the end) |
| `/api/v1/production/inverters#*.lastReportWatts\|sum` | `*` walks every list element, and the aggregate (`sum`, `avg`, `min`, `max` or `count`) reduces them. A path with `*` needs an aggregate. |
| `/api/v1/production/inverters#\|count` | the number of elements in the list |

(In a real CSV cell the aggregate is a plain `|`; the backslash above only stops the table breaking.)

Each endpoint is requested once per cycle however many rows read from it, and only when one of its rows is due, so a row with `read_interval` of `300s` keeps a slow endpoint off the gateway most cycles. A value missing from the response (no battery, no consumption meter) is left out and reported once in the log. JSON numbers are decoded through the row's `data_type`, `unit` multiplier and adjustments exactly as Modbus values are: use `float64` for fractional values, since whole-number types round, and note that bit-field types and word-order adjustments do not apply. Strings decode as `string`.

The `enphase_iq_gateway_rest` protocol ships with production, live power flow, battery and microinverter rows. Edit or copy `protocols/enphase/enphase_iq_gateway_rest.registry_map.csv` to add fields. The transport is read-only; `write_enabled` is ignored.

Connection errors mark the transport disconnected and the gateway reconnects on the next cycle. A `401` that renewing the token does not fix does the same, and is logged. HTTP errors such as `503` from a busy gateway skip that endpoint for the cycle, and bridges that require complete cycles will not write that poll.

---

## Bridge Transports

### MQTT

Publishes register values to an MQTT broker. Supports Home Assistant auto-discovery, per-register topics, JSON payloads, and bidirectional write-back to Modbus.

```ini
[transport.mqtt_out]
transport = mqtt
host = 192.168.1.10
port = 1883
username = mpg
password = your_password
base_topic = home/inverter
discovery_enabled = true
discovery_topic = homeassistant
json = false
```

| Setting | Default | Description |
| --- | --- | --- |
| `host` | *(required)* | MQTT broker IP address or hostname. |
| `port` | `1883` | MQTT broker port. Use `8883` for TLS. |
| `username` | *(empty)* | MQTT username. |
| `password` | *(empty)* | MQTT password. |
| `base_topic` | `home/device` | Root topic prefix. Device identifier is appended automatically. |
| `error_topic` | `/error` | Topic suffix for error messages. |
| `discovery_enabled` | `false` | Enable Home Assistant MQTT discovery. Publishes device config payloads so entities appear automatically in HA. |
| `discovery_topic` | `homeassistant` | Home Assistant discovery prefix. Must match the value configured in your HA MQTT integration. |
| `discovery_entity_types` | `auto` | `auto` publishes native Home Assistant `sensor`, `binary_sensor`, `number`, `select` and `switch` entities. `sensor` publishes everything as a read-only sensor (behavior before this option existed). See the [MQTT bridge guide](../bridges/MQTT/MQTT_bridge.md#home-assistant-discovery). |
| `discovery_expire_after` | `0` | Seconds after which Home Assistant marks a sensor unavailable if no value arrives. `0` = off. |
| `json` | `false` | When `true`, publish all register values as a single JSON payload per cycle instead of individual topics. |
| `holding_register_prefix` | *(empty)* | Optional prefix appended to holding register topic names. |
| `input_register_prefix` | *(empty)* | Optional prefix appended to input register topic names. |
| `reconnect_delay` | `7` | Seconds between reconnect attempts on broker disconnect. Minimum: 1. |
| `reconnect_attempts` | `21` | Maximum number of reconnect attempts before giving up. Set to `0` for unlimited. |

#### MQTT Topic Structure

Each register value is published as:

``` ini
{base_topic}/{device_identifier}/{variable_name}
```

Availability is published at:

``` ini
{base_topic}/{device_identifier}/availability    → "online" / "offline"
```

Write-enabled registers are subscribed at:

``` ini
{base_topic}/write/{variable_name}
```

Values published to a write topic are forwarded to the linked Modbus scraper and written to the device's holding register.

---

### TimescaleDB

Writes register values to a [TimescaleDB](https://www.timescale.com/) hypertable (PostgreSQL extension). This is the highest-fidelity bridge — it creates a wide-format hypertable per device with one column per register, plus automatic continuous aggregates (hourly, daily, weekly, monthly rollups) for fast historical queries.

```ini
[transport.timescaledb]
transport = timescaledb
host = localhost
port = 5432
database = solar
username = mpg
password = your_password
```

| Setting | Default | Description |
| --- | --- | --- |
| `host` | `localhost` | TimescaleDB server hostname or IP. |
| `port` | `5432` | PostgreSQL port. |
| `database` | `solar` | Database name. Created automatically if it does not exist. |
| `username` | *(required)* | PostgreSQL user. |
| `password` | *(required)* | PostgreSQL password. |
| `pool_size` | `5` | SQLAlchemy connection pool size. |
| `max_overflow` | `10` | Maximum connections above `pool_size` allowed under load. |
| `pool_recycle` | `3600` | Seconds before idle connections are recycled. |
| `force_float` | `true` | Cast all numeric values to float. Prevents type-mismatch errors when a register occasionally returns an integer where a float is expected. |
| `read_interval` | *(from scraper)* | Used as the flush interval (seconds between DB writes). Inherited from the linked scraper's `read_interval` if not set. |
| `write_requires_complete_cycle` | `false` | When `true`, only flush to the DB after a scraper cycle completes all register blocks without error. Prevents partial rows. |
| `stale_data_timeout` | `300` | Minutes before a stale (non-updating) register value is excluded from writes. |

#### Schema Management

TimescaleDB manages its own schema. On first connection MPG will:

1. Create the target database if it does not exist
2. Create a `device_info` table tracking all connected scrapers
3. If the chosen amount of metrics is less than 200, create a `device_metrics_wide` hypertable with one column per register in the protocol map
4. Always creates a `device_metrics_narrow` hypertable for arbitrary key-value queries
5. Configure hypertable compression
6. Create continuous aggregate views: `hourly_rollup`, `daily_rollup`, `weekly_rollup`, `monthly_rollup`

New registers added to the protocol map are automatically added as new columns on the next connection.

#### Hypertable & Rollup Options

| Setting | Default | Description |
| --- | --- | --- |
| `auto_update_extensions` | `true` | At startup, run `ALTER EXTENSION UPDATE` for TimescaleDB and its Toolkit when the server provides newer versions than the database has installed (typical after a Docker image upgrade). Needs a superuser database user; back up first. |
| `enable_compression` | `true` | Enable TimescaleDB native compression on the hypertable. |
| `enable_dynamic_chunk_sizing` | `true` | Enable dynamic compression to calculate exact compression settings. |
| `enable_rollups` | `true` | Create continuous aggregate rollup views. |
| `enable_auto_refresh` | `true` | Automatically refresh rollup aggregates on a schedule. |
| `auto_refresh_interval` | `21600` | Seconds between rollup refreshes (default: 6 hours). |
| `full_refresh_on_startup` | `false` | Always fully refresh every rollup at startup, in the background. When `false`, only rollups whose views were just created or rebuilt are fully refreshed. |
| `migrate_data` | `true` | Rebuild rollup views when rollup settings change. |
| `drop_after` | `1 year` | Hypertable data retention period. Older chunks are dropped automatically. |

#### Persistent Backlog InfluxDB

If the database is unavailable, MPG buffers data points to disk and replays them when connectivity is restored.

| Setting | Default | Description |
| --- | --- | --- |
| `enable_persistent_storage` | `true` | Enable disk backlog on DB disconnect. |
| `backlog_storage_path` | `timescaledb_backlog` | Directory for backlog files, relative to the working directory. |
| `backlog_file_name` | `no_connect_timescale_backlog` | Backlog filename prefix. |
| `max_backlog_size` | `10000` | Maximum data points to store in the backlog before dropping oldest. |
| `max_backlog_age` | `86400` | Maximum backlog age in seconds (default: 24 hours). Older points are discarded on reconnect. |

#### Connection Resilience InfluxDB

| Setting | Default | Description |
| --- | --- | --- |
| `reconnect_attempts` | `5` | Maximum reconnect attempts before backing off. |
| `reconnect_delay` | `5` | Minutes between reconnect attempts. |
| `use_exponential_backoff` | `true` | Increase reconnect delay exponentially on repeated failure. |
| `max_reconnect_delay` | `300` | Maximum reconnect delay in minutes (default: 5 hours). |

#### Pushover Notifications

TimescaleDB can send a Pushover push notification when the bridge loses or restores database connectivity.

| Setting | Default | Description |
| --- | --- | --- |
| `enable_pushover` | `false` | Enable Pushover notifications for connection events. |
| `pushover_token` | *(empty)* | Pushover application API token. |
| `pushover_user` | *(empty)* | Pushover user key. |

---

#### Telegram Notifications

TimescaleDB can send a Telegram push notification when the bridge loses or restores database connectivity.

| Setting | Default | Description |
| --- | --- | --- |
| `enable_telegram` | `false` | Enable Telegram notifications for connection events. |
| `telegram_bot_token` | *(empty)* | Telegram application bot token. |
| `telegram_chat_ids` | *(empty)* | Telegram chat id key. |

---

### InfluxDB

Writes register values to an InfluxDB v1.x database. Values are stored as fields on a single measurement, with device metadata stored as tags for fast filtering.

```ini
[transport.influxdb]
transport = influxdb_out
host = localhost
port = 8086
database = solar
username = mpg
password = your_password
measurement = device_data
```

| Setting | Default | Description |
| --- | --- | --- |
| `host` | `localhost` | InfluxDB server hostname or IP. |
| `port` | `8086` | InfluxDB HTTP API port. |
| `database` | `solar` | Database name. Created automatically if it does not exist. |
| `username` | *(empty)* | InfluxDB username. |
| `password` | *(empty)* | InfluxDB password. |
| `measurement` | `device_data` | InfluxDB measurement name for all data points. |
| `include_timestamp` | `true` | Include a nanosecond-precision timestamp on each data point. |
| `include_device_info` | `true` | Store device metadata as InfluxDB tags (`device_name`, `device_manufacturer`, `device_model`, `device_serial_number`, `transport`). |
| `force_float` | `true` | Cast all numeric values to float to prevent InfluxDB field type conflicts across writes. |
| `batch_size` | `100` | Number of data points to accumulate before flushing to InfluxDB. |
| `batch_timeout` | `10.0` | Maximum seconds to hold a batch before flushing even if `batch_size` is not reached. |

#### InfluxDB Data Structure

Each write produces one data point per register value, with this structure:

``` ini
measurement: device_data
tags:
  device_identifier = "4066670074"
  device_name       = "my_inverter"
  device_manufacturer = "EG4"
  device_model      = "18KPV"
  transport         = "transport.inverter"
fields:
  battery_voltage   = 52.3
  grid_power        = 1450.0
  soc               = 87.0
  ...
timestamp: 1703123456789000000
```

#### Persistent Backlog TimescaleDB

| Setting | Default | Description |
| --- | --- | --- |
| `enable_persistent_storage` | `true` | Buffer data points to disk when InfluxDB is unreachable. |
| `backlog_storage_path` | `backlogs` | Directory for backlog files, relative to the MPG install directory (the older name `persistent_storage_path` is still read). |
| `backlog_file_name` | *(blank)* | Backlog file name without extension; blank keeps `influxdb_backlog_<transport name>`. |
| `max_backlog_size` | `10000` | Maximum buffered data points. |
| `max_backlog_age` | `86400` | Maximum backlog age in seconds before points are discarded (default: 24 hours). |

#### Connection Resilience TimescaleDB

| Setting | Default | Description |
| --- | --- | --- |
| `reconnect_attempts` | `5` | Reconnect attempts before backing off. |
| `reconnect_delay` | `5.0` | Seconds between reconnect attempts. |
| `connection_timeout` | `10` | Connection timeout in seconds. |
| `use_exponential_backoff` | `true` | Increase delay between reconnect attempts exponentially. |
| `max_reconnect_delay` | `300.0` | Maximum reconnect delay in seconds (default: 5 minutes). |
| `periodic_reconnect_interval` | `14400.0` | Force a reconnect every N seconds even if the connection appears healthy (default: 4 hours). Helps recover from silent connection drops. |

---

### JSON Output

Writes register values as JSON to stdout or a file. Primarily useful for debugging, piping to external tools, and building integrations with systems that consume JSON streams.

```ini
[transport.json_out]
transport = json_out
pretty_print = true
include_timestamp = true
use_utc_timestamp = false
include_device_info = true
output_file = /json_out/output.json
save_file = true
```

| Setting | Default | Description |
| --- | --- | --- |
| `output_file` | `stdout` | Output destination. Use `stdout` for console, or a full file path (e.g. `/var/log/inverter.json`). |
| `pretty_print` | `true` | Indent JSON output for readability. Set to `false` for compact single-line output. |
| `append_mode` | `false` | When writing to a file, append each cycle's output rather than overwriting the file. Useful for log files. |
| `include_timestamp` | `true` | Include a Unix timestamp in the output. |
| `use_utc_timestamp` | `true` | Flag to indicate if you want the timestamp to be UTC or local machine time. |
| `include_device_info` | `true` | Include device metadata block in the output. |
| `save_file` | `true` | Flag to indicate if you want the output file saved to disk. |

#### Output Format

```json
{
  "device": {
    "identifier": "4066670074",
    "name": "my_inverter",
    "manufacturer": "EG4",
    "model": "18KPV",
    "serial_number": "4066670074",
    "transport": "transport.inverter"
  },
  "timestamp": 1703123456.789,
  "data": {
    "battery_voltage": 52.3,
    "grid_power": 1450.0,
    "soc": 87.0
  }
}
```

---

## Complete Configuration Examples

Though you can hand craft your config, it's best to use the UI to configure your transports as you have access to all configurable variables as well as pop-up help for each variable. Pop-up help can be accessed by clicking the default value key for the variable.

### Modbus RTU → MQTT (Home Assistant)

```ini
[general]
read_mode = sequential
enable_dynamic_configuration = true

[logging]
log_dir = logs
log_file = MPG.log
level = DEBUG
rotation = weekly
when = W0
interval = 1
backup_count = 4
max_bytes = 104857600
console = true

[transport.inverter]
# Scraper: reads Growatt inverter over RS-485
transport = modbus_rtu
protocol_version = growatt_v0.14
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 15
write_enabled = false
bridge = transport.mqtt
device_manufacturer = Growatt
device_model = SPF 12000T
device_location = Home

[transport.mqtt]
# Bridge: publishes to MQTT broker with Home Assistant discovery
transport = mqtt
host = 192.168.1.10
port = 1883
username = mpg
password = your_password
base_topic = home/inverter
discovery_enabled = true
discovery_topic = homeassistant
```

---

### Modbus TCP → TimescaleDB

```ini
[general]
read_mode = sequential
enable_dynamic_configuration = true

[logging]
log_dir = logs
log_file = MPG.log
level = DEBUG
rotation = weekly
when = W0
interval = 1
backup_count = 4
max_bytes = 104857600
console = true

[transport.Inverter1]
transport = modbus_tcp
protocol_version = eg4_18kpv
host = 192.168.1.100
port = 502
read_interval = 15
write_enabled = false
bridge = transport.timescaledb
device_manufacturer = EG4
device_model = 18KPV
device_serial_number = 4066670074
device_location = home

[transport.timescaledb]
transport = timescaledb
host = localhost
port = 5432
database = solar
username = mpg
password = your_password
force_float = true
enable_persistent_storage = true
enable_rollups = true
drop_after = 1 year
```

---

### Modbus RTU → MQTT + InfluxDB (dual bridge)

```ini
[general]
read_mode = sequential
enable_dynamic_configuration = true

[logging]
log_dir = logs
log_file = MPG.log
level = DEBUG
rotation = weekly
when = W0
interval = 1
backup_count = 4
max_bytes = 104857600
console = true

[transport.inverter]
transport = modbus_rtu
protocol_version = sigineer_v0.11
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt, transport.influxdb
device_manufacturer = Sigineer
device_model = MAX Series

[transport.mqtt]
transport = mqtt
host = 192.168.1.10
port = 1883
username = mpg
password = your_password
base_topic = home/inverter
discovery_enabled = true

[transport.influxdb]
transport = influxdb_out
host = localhost
port = 8086
database = solar
username = mpg
password = your_password
measurement = inverter_metrics
batch_size = 50
```

---

### CAN Bus BMS → MQTT

```ini
[general]
read_mode = sequential
enable_dynamic_configuration = true

[logging]
log_dir = logs
log_file = MPG.log
level = DEBUG
rotation = weekly
when = W0
interval = 1
backup_count = 4
max_bytes = 104857600
console = true

[transport.bms]
transport = canbus
protocol_version = pylon_can
port = can0
interface = socketcan
baudrate = 500000
read_interval = 5
bridge = transport.mqtt
device_manufacturer = Pylon
device_model = US2000

[transport.mqtt]
transport = mqtt
host = 192.168.1.10
port = 1883
username = mpg
password = your_password
base_topic = home/bms
discovery_enabled = true
```

---

### Modbus RTU → JSON stdout (debugging)

```ini
[general]
read_mode = concurrent
enable_dynamic_configuration = true

[logging]
log_dir = logs
log_file = MPG.log
level = DEBUG
rotation = weekly
when = W0
interval = 1
backup_count = 4
max_bytes = 104857600
console = true

[transport.inverter]
transport = modbus_rtu
protocol_version = srne_v3.9
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 5
bridge = transport.debug

[transport.debug]
transport = json_out
output_file = stdout
pretty_print = true
include_timestamp = true
include_device_info = true
```
