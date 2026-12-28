# Protocols

A **protocol** is the map between raw register addresses on a hardware device and the named, typed, human-readable variables that MPG publishes to its outputs. Every scraper transport that reads data — Modbus TCP, Modbus RTU, CAN bus — requires a protocol to know what the register values mean and how to decode them.

## Table of Contents

- [Protocol File Structure](#protocol-file-structure)
- [The JSON Descriptor](#the-json-descriptor)
- [The Registry Map CSV](#the-registry-map-csv)
  - [Column Reference](#column-reference)
  - [Data Types](#data-types)
  - [Register Addressing](#register-addressing)
    - [Single Register](#single-register)
    - [Bit and Byte Offsets](#bit-and-byte-offsets)
    - [Multi-Register (32-bit and 64-bit) Values](#multi-register-32-bit-and-64-bit-values)
    - [Concatenated Ranges (ASCII / String)](#concatenated-ranges-ascii--string)
    - [Template Rows (dynamic register maps)](#template-rows-dynamic-register-maps)
  - [Byte and Word Order](#byte-and-word-order)
  - [Adjustments](#adjustments)
    - [Order of operations](#order-of-operations)
    - [Syntax](#syntax)
    - [Endian Order](#endian-order)
    - [Value Formulas](#value-formulas)
    - [Offset](#offset)
    - [Context (values that depend on another register)](#context-values-that-depend-on-another-register)
    - [Bit Flag Codes](#bit-flag-codes)
    - [Writing adjusted values](#writing-adjusted-values)
    - [Troubleshooting adjustments](#troubleshooting-adjustments)
  - [Write Mode](#write-mode)
  - [Value Ranges and Codes](#value-ranges-and-codes)
    - [Where Code Tables Live, and Which One Wins](#where-code-tables-live-and-which-one-wins)
    - [Shared Code Tables](#shared-code-tables)
  - [Per-Register Read Intervals](#per-register-read-intervals)
    - [Startup Rows (read once per connection)](#startup-rows-read-once-per-connection)
    - [Record Blocks (history and event logs)](#record-blocks-history-and-event-logs)
    - [Reserved Registers](#reserved-registers-unreadable_registers)
  - [Unit Multipliers](#unit-multipliers)
- [How MPG Decodes a Register](#how-mpg-decodes-a-register)
  - [Single 16-bit Register](#single-16-bit-register)
  - [Multi-Register Pairs and Quads](#multi-register-pairs-and-quads)
  - [Register Merge at Scan Time](#register-merge-at-scan-time)
- [Variable Mask and Screen](#variable-mask-and-screen)
- [Protocol Overrides](#protocol-overrides)
- [Custom Protocols](#custom-protocols)
- [Managing Write-Back via the Web UI](#managing-write-back-via-the-web-ui)
  - [Prerequisites](#prerequisites)
  - [Enabling Write-Back on a Register](#enabling-write-back-on-a-register)
  - [What Happens on Commit](#what-happens-on-commit)
  - [The Full Write-Back Flow, End to End](#the-full-write-back-flow-end-to-end)
- [Protocol Library](#protocol-library)

---

## Protocol File Structure

Each protocol lives in its own subdirectory under `protocols/` and consists of up to five files:

``` ini
protocols/
└── accuenergy/
    ├── accuenergy_acuvim.json
    ├── accuenergy_acuvim.input_registry_map.csv
    ├── accuenergy_acuvim.holding_registry_map.csv
    ├── accuenergy_acuvim.coil_registry_map.csv
    └── accuenergy_acuvim.discrete_registry_map.csv

```

| File | Purpose |
| --- | --- |
| `{name}.json` | Protocol-wide defaults, baud rate, byte order, and enum code definitions |
| `{name}.input_registry_map.csv` | Read-only (input) registers — polled from the device |
| `{name}.holding_registry_map.csv` | Read/write (holding) registers — polled and optionally written back |
| `{name}.coil_registry_map.csv` | Read/write (coil, FC01/FC05) single-bit outputs such as relays — optional |
| `{name}.discrete_registry_map.csv` | Read-only (discrete input, FC02) single-bit statuses — optional |
| `{name}.registry_map.csv` | Generic register map for protocols without an input/holding distinction (CAN bus, etc.) |

The four Modbus register types and their properties:

| Type | Address Prefix | Access | Size | Description |
| --- | --- | --- | --- | --- |
| Coil | 0xxxx | Read/Write | 1-bit | Digital ON/OFF output control (e.g. relays) |
| Discrete | 1xxxx | Read-Only | 1-bit | Digital status input (e.g. limit switches) |
| Input Register | 3xxxx | Read-Only | 16-bit | Analog measurement values (e.g. voltage, temperature) |
| Holding Register | 4xxxx | Read/Write | 16-bit | Configuration and setpoint values |

A protocol is activated in `config.cfg` by setting `protocol_version` to the base filename without extension:

```ini
[transport.inverter]
protocol_version = eg4_18kpv
```

The web UI manages this setting and provides a protocol browser to select from all available protocols.

---

## The JSON Descriptor

The `.json` file sets protocol-wide defaults that apply to all registers in the map. All fields are optional.

```json
{
  "transport": "modbus_tcp",
  "baud": "9600",
  "byteorder": "big",
  "read_interval": "10",
  "battery_status_codes": {
    "0": "Idle",
    "1": "Charging",
    "2": "Discharging"
  }
}
```

| Key | Description |
| --- | --- |
| `transport` | Default transport class for this protocol. Overridden in `config.cfg`. |
| `baud` | Default baud rate for RTU connections. |
| `poll_frames` | CAN bus only. Request frames the CAN transport sends so a device answers, as `ID:HEXDATA` separated by semicolons (for example `0x4200:0000000000000000`). Off unless set; a transport section can replace it, or turn it off with `none`. |
| `poll_interval` | CAN bus only. Seconds between `poll_frames` transmissions (default 5). |
| `can_id_address_max` | CAN bus only. Set by a protocol whose devices are numbered by adding an address to every CAN ID (for example `15`). The transport's `address` setting is then added to each row's register, and refused if above this value. Without this key a non-zero `address` is ignored with a warning. |
| `byteorder` | Default byte order for all registers: `big` (most common) or `little`, or any name from the [Byte and Word Order](#byte-and-word-order) table, for example `big_endian_byte_swap-BADC` for a device that sends every register low byte first. Individual registers override this via the `adjustments` column. |
| `read_interval` | Default polling interval in seconds. Overridden by the transport's `read_interval` setting. |
| `batch_size` | Size, in register addresses, of the windows MPG splits the address space into. Each window with due registers becomes one read from its first to its last register. Default 40. |
| `register_address_step` | Distance between consecutive 16-bit words of a read. Default `1`. Set `2` for the rare device whose registers are numbered by byte offset (JK BMS Modbus); see [Byte-Addressed Devices](#byte-addressed-devices-register_address_step). |
| `write_function` | Modbus function code MPG uses to write holding registers: `16` (Write Multiple Registers, the default) or `6` (Write Single Register). See [Write Function Code](#write-function-code-write_function). |
| `register_key_type` | How the `register` column is read: `numeric` (default) for register numbers, or `text` when the protocol is addressed by labels or codes instead of numbers (VE.Direct `SOC`, OBIS `0:1.8.0`). See [Text Keys](#text-keys-labels-and-obis-codes). |
| `discovery` | Name of a discovery provider to run on every connect (currently `sunspec`) for protocols whose register layout depends on the attached equipment. Omit it for ordinary static protocols. See [Template Rows](#template-rows-dynamic-register-maps). |
| `discovery_defaults` | Object of anchor name to value used to resolve [template rows](#template-rows-dynamic-register-maps) before (or without) a device. |
| `discovery_probes` | List of firmware/model string probes that set anchors, for protocols that ship two layouts. See [Dynamic Register Discovery](../architecture/dynamic_register_discovery.md#discovery-probes). |
| `sunspec_base_address`, `sunspec_registry_type` | Options of the `sunspec` provider: the wire address of the `SunS` marker (default: try 40000, 0, 50000) and `holding` (default) or `input`. |
| `record_blocks` | Numbered records the device returns whole (history, event logs). See [Record Blocks](#record-blocks-history-and-event-logs). |
| `unreadable_registers` | Registers the manufacturer documents as reserved or unreadable; reads never span them. See [Reserved Registers](#reserved-registers-unreadable_registers). |
| `{documented_name}_codes` | Enum or flag code mappings. The key must match a `documented name` column value with `_codes` appended (e.g. `battery_status_codes`). The preferred place for code tables, and it takes precedence over an inline `values` table of the same name; see [Where Code Tables Live](#where-code-tables-live-and-which-one-wins). |
| any other key holding an object | A named code table that rows share with `values` = `@name`. See [Shared Code Tables](#shared-code-tables). |

---

## The Registry Map CSV

The CSV files are the core of a protocol — one row per logical register or register group. The delimiter may be `,` or `;` (not both). Column names are case-insensitive; underscores and spaces are interchangeable. Both LibreOffice Calc and Excel are compatible.

### Column Reference

| Column | Required | Description |
| --- | --- | --- |
| `register` | Yes | Register address. Supports single addresses, multi-register pairs, bit/byte offsets, and ranges. See [Register Addressing](#register-addressing). |
| `variable name` | No | Friendly name used in MQTT topics, database columns, and all outputs. When blank, `documented name` is used. |
| `documented name` | Yes | Original name from the manufacturer's documentation. Used as the primary key for override matching. |
| `data type` | Yes | How to interpret the raw register bytes. See [Data Types](#data-types). |
| `unit` | No | Unit symbol (e.g. `V`, `A`, `W`, `°C`, `%`). Supports a numeric multiplier prefix — see [Unit Multipliers](#unit-multipliers). |
| `writable` | No | Write permission for this register. See [Write Mode](#write-mode). |
| `values` | No | Valid value range or enum codes. Used for validation and write safety. |
| `adjustments` | No | JSON object specifying endian order, value formulas, or flag code mappings. See [Adjustments](#adjustments). |
| `read interval` | No | Per-register polling override. See [Per-Register Read Intervals](#per-register-read-intervals). |
| `note` | No | Description shown in the protocol editor and analysis tool. |
| `read command` | No | For protocols requiring a command byte before reading. Hex prefix `x` or raw UTF-8. |
| `ha device class` | No | Home Assistant `device_class` for this register (e.g. `battery`, `voltage`). Blank = inferred from the unit; `none` = send no class. See [Home Assistant Columns](#home-assistant-columns). |
| `ha state class` | No | Home Assistant `state_class`: `measurement`, `total` or `total_increasing`. Blank = inferred from the unit; `none` = send no class. |
| `ha entity category` | No | `diagnostic` or `config`. Moves the entity out of the default dashboard view in Home Assistant. |

### Data Types

| Type | Size | Description |
| --- | --- | --- |
| `USHORT` | 16-bit | Unsigned integer (0–65535). Default for most Modbus registers. |
| `SHORT` | 16-bit | Signed integer (−32768–32767). |
| `UINT` | 32-bit | Unsigned integer spanning two 16-bit registers. |
| `INT` | 32-bit | Signed integer spanning two 16-bit registers. |
| `UINT64` | 64-bit | Unsigned integer spanning four 16-bit registers. |
| `INT64` | 64-bit | Signed integer (two's complement) spanning four 16-bit registers. |
| `FLOAT32` | 32-bit | IEEE 754 single-precision float spanning two registers. |
| `FLOAT64` | 64-bit | IEEE 754 double-precision float spanning four registers. |
| `BYTE` | 8-bit | Single unsigned byte. |
| `16BIT_FLAGS` | 16-bit | Each bit is an independent flag, labeled `b0`–`b15`. |
| `8BIT_FLAGS` | 8-bit | Eight independent bit flags. |
| `32BIT_FLAGS` | 32-bit | Thirty-two independent bit flags. |
| `#bit` | # bits | Unsigned sub-register value. E.g. `3bit` = 3-bit value (0–7). |
| `#sbit` | # bits | Signed sub-register value. |
| `#smbit` | # bits | Sign-magnitude sub-register value. |
| `ACC32` | 32-bit | Accumulated 32-bit counter spanning two registers. |
| `ASCII` | varies | String value. Two characters per register by default. |
| `ASCII.#` | # chars | Fixed-length string. E.g. `ASCII.7` reads 7 characters. |
| `HEX` | varies | Hexadecimal string representation. |

Common aliases are also accepted: `INT16` → `SHORT`, `UINT16` → `USHORT`, `UINT32` → `UINT`, `INT32` → `INT`, `S64` → `INT64`, `U64` → `UINT64`, `DOUBLE` → `FLOAT64`.

For multi-register data types (`UINT`, `INT`, `UINT64`, `INT64`, `FLOAT32`, `FLOAT64`, `ACC32`), the register address must use the multi-register format described below.

---

### Register Addressing

#### Single Register

Plain decimal, or hex with a `0x` or bare `x` prefix. Hex digits and the prefix are case-insensitive, and addresses may be any length (a 29-bit CAN ID is fine):

``` ini
17            decimal 17
0150          decimal 150 (leading zeros do not make it octal or hex)
0x2C          hex 0x2C = 44
x351          hex 0x351 = 849 (CAN IDs, Pylon commands)
```

A cell the loader cannot read as one of the shapes on this page (for example `0x011A~011B`, where the second half lost its `0x`) is skipped with a warning in the log. It is never partly parsed.

#### Bit and Byte Offsets

A bit offset selects one or more bits within a 16-bit register:

``` ini
5.b0          single bit 0 of register 5
5.b3-b7       bits 3 through 7 of register 5 (5.b3-7 is accepted too)
0x2C.b4       bit 4 of hex register 0x2C
```

A byte offset selects one byte of the register or frame as received. Byte 0 is the first byte on the wire, which for a normal big-endian Modbus register is the **high** byte. The same numbering is used for a Modbus register, a CAN frame and a serial frame, so a row reads the same way on every transport:

``` ini
5.0           byte 0 of register 5: the high byte (first on the wire)
5.1           byte 1 of register 5: the low byte
X311.6        byte 6 of CAN frame 0x311
```

A **Modbus** transport delivers every register as an integer word, and byte offsets are not applied to it. To read one byte of a Modbus register, use a bit offset on a `BIT8` row: `.b8` is the high byte and `.b0` the low byte. Both decode identically on every transport:

``` ini
0x3F.b8       high byte of register 0x3F    (data type BIT8)
0x3F.b0       low byte of register 0x3F     (data type BIT8)
```

For example, a register holding `0x0102` with an address in its high byte and a baud-rate code in its low byte reads as `0x3F.b8` (address 1) and `0x3F.b0` (code 2).

#### **How the data type uses the offset**

| Data type | What is decoded |
| --- | --- |
| `BYTE`, `8BIT_FLAGS`, and bit fields of 8 bits or fewer (`1BIT` to `8BIT`, and the signed forms) | The **single byte** at the offset. `.bN` offsets count from that byte's least significant bit (0-7). |
| `16BIT_FLAGS`, `USHORT`, `SHORT`, `UINT` and the other wider types | Start at the offset byte and read on from there, big-endian unless an [endian adjustment](#endian-order) says otherwise. |
| Bit fields wider than 8 bits (`9BIT` to `16BIT`) | The 16-bit word that starts at the offset; `.bN` counts from that word's least significant bit. |

A byte offset names the physical byte as received. It is not changed by a `BADC` byte-swap adjustment on a one-byte type; on a 16-bit flag word the swap still applies, which is how a pair of separate bytes (table 1 in byte 0, table 2 in byte 1) can be read as one word with byte 0 in the low half.

To pick out bits that straddle bytes, or to cut a field out of a wider value, read the wider type and add a bit range: `X320.b26-31.4` with `UINT` takes bits 26-31 of the 32-bit word that starts at byte 4.

#### **Differences to be aware of**

- **Modbus registers have two bytes.** For a one-byte type only `.0` and `.1` are valid on a Modbus register; any other offset skips the row with a warning. Earlier versions ignored a byte offset on a Modbus register and returned the low byte for both `.0` and `.1`. Byte offsets on wider types (for example the `ASCII` serial-number rows in the LuxPower and EG4 maps) are still ignored on Modbus registers.
- **`BYTE` without an offset.** On a Modbus register it reads the **low** byte (the long-standing behavior); in a CAN or serial frame it reads byte 0. Always write the offset (`.0` or `.1`) when the choice matters.
- **Bit offsets on one-byte types.** In a CAN or serial frame a one-byte type decodes only the byte at the offset, so its `.bN` must be 0-7. Maps used to write `.b8` on an `8BIT_FLAGS` row (JBD `mosfet_status`) to reach the byte; write the byte offset instead. On a Modbus register **without** a byte offset the bit offset still counts across the whole 16-bit register, so `.b8` on an `8BIT_FLAGS` or `8BIT` row is the high byte; use `.0` instead for the same result.

#### Multi-Register (32-bit and 64-bit) Values

When a manufacturer encodes a value across more than one physical register, the register address uses an underscore-separated list of addresses in **word order from low significance to high significance**:

``` ini
40_41         UINT32: low word at register 40, high word at register 41
41_40         UINT32: low word at register 41, high word at register 40 (reversed physical layout)
40_50         UINT32: non-contiguous — low word at 40, high word at 50
40_41_42_43   UINT64 / INT64 / FLOAT64: four words, lowest at 40, highest at 43
```

The key properties of this format:

- **Token 0 is always the low-significance word**, regardless of which physical address is numerically lower. `41_40` unambiguously means low word = register 41, high word = register 40.
- **Registers need not be contiguous**. `40_50` is valid. MPG reads each address independently.
- **Physical layout in the manufacturer's specification is preserved**. A user reading the spec alongside the CSV will see both addresses accounted for, eliminating confusion about "missing" rows.
- **Word count is self-describing**. Two tokens = 32-bit value, four tokens = 64-bit value. MPG cross-checks this count against the `data type` column and logs a warning if they disagree.
- **The `data type` column sets the decode format** (`UINT`, `INT`, `FLOAT32`, etc.) and is the cross-check for the address token count. The address list is the authoritative source for which registers to read and in what order.

Hex addresses are supported in the same format, with either prefix and mixed with decimal: `0x28_0x29`, `x28_x29`, `0x28_41`. Empty tokens (`40_`, `40__41`) are rejected.

The endian encoding of the words (how the bytes within each 16-bit register are ordered, and how the words are assembled) is controlled separately by the `adjustments` column — see [Endian Order](#endian-order).

#### Concatenated Ranges (ASCII / String)

For multi-register string or ASCII data where all addresses are consecutive, a range is more concise:

``` ini
7~14          registers 7 through 14 (ascending)
115-119       same thing with a hyphen
r7~14         registers 14 down to 7 (descending — reversed read order)
0x11A~0x11B   hex range (give both ends the prefix)
```

In a range, each register is decoded on its own and the pieces are joined. NUL bytes inside a piece are skipped, so devices that send one character per register (`00 31` for `1`, as ABB's native Modbus maps do) read correctly. A sized single-address string such as `ASCII.16` is different: it is one field, and text after its first NUL byte is ignored.

Range notation implies consecutive ascending addresses and is intended for `ASCII` and `HEX` types. For numeric multi-word values, always use the explicit underscore format instead.

---

#### Byte-Addressed Devices (`register_address_step`)

Almost every Modbus device numbers its registers consecutively: a read of 3 words at address 100 returns addresses 100, 101 and 102. A few devices, such as the JK BMS Modbus protocol, number registers by **byte offset**, so consecutive 16-bit values are 2 apart (`0x1200`, `0x1202`, `0x1204`) and 32-bit values are 4 apart. A read of *n* words at address *a* still returns *n* words, but word *i* belongs to address `a + 2*i`.

Set `"register_address_step": 2` in the protocol JSON for such a device. Keep the register column in the device's own addresses; MPG then:

- turns the span of a block into a word count (`(last - first) / step + 1`) when it builds read ranges,
- stores word *i* of each response under `first + i * step`, and
- finds the words of 32-bit and text values `step` addresses apart.

`batch_size` stays in address units, so with a step of 2 a `batch_size` of 128 reads up to 64 words per request. Every address must differ from the others in its block by a multiple of the step (for JK all addresses are even). Protocols that do not set the option are unaffected.

#### Write Function Code (`write_function`)

MPG writes holding registers with Modbus function 16 (**Write Multiple Registers**), even when a command changes only one register. Most devices accept that, and a few require it. Some devices accept only function 6 (**Write Single Register**), which is also what their own dongle or app sends. For those, set `"write_function": 6` in the protocol JSON:

- A write of exactly one register is sent with function 6.
- A value that spans several registers (a 32-bit or 64-bit number, or a string) cannot be written with function 6, so it is still sent with function 16. A device that supports only function 6 therefore cannot take such a write.
- Any other value (not `6` or `16`) is reported once in the log and ignored, leaving function 16.
- Coils are unaffected, and reads are unaffected.

The log line that confirms a write names the function: `write_register to register <n> ... confirmed by device` for function 6 and `write_registers to register <n> ...` for function 16. If a device refuses writes, an `ILLEGAL FUNCTION` exception on that line is the sign that it does not accept the function in use, so try the other one.

### Byte and Word Order

Modbus transmits each 16-bit register in big-endian byte order on the wire. For values spanning more than one register, manufacturers have adopted four distinct encoding conventions defined by two independent axes:

| Canonical name | word_reversed | bytes_reversed | Byte sequence |
| --- | --- | --- | --- |
| `big_endian-ABCD` | False | False | ABCD (default) |
| `big_endian_byte_swap-BADC` | False | True | BADC |
| `little_endian-CDAB` | True | False | CDAB |
| `little_endian_byte_swap-DCBA` | True | True | DCBA |

**`word_reversed`** controls which physical register holds the low-significance word. When `True`, the low word is at the lower register address. This is separate from the address token order in the CSV — the CSV token order defines which register is the low word; `word_reversed` tells the decoder that the manufacturer placed that low word at the lower address.

**`bytes_reversed`** controls the byte order within each individual 16-bit register. When `True`, bytes within each register are in little-endian order.

These two axes are completely independent. The protocol-wide default is `big_endian-ABCD`. Individual registers override it via the `adjustments` column.

---

### Adjustments

A register holds only raw bits. The `adjustments` column tells MPG how to turn them into the number you want to see, for the cases that the `data type` and `unit` columns cannot express: a different byte order, a constant bias, a formula that depends on the size of the value, or a scale that another register reports.

The logic is in the `DataAdjustments` class in [`classes/protocol_settings.py`](../../classes/protocol_settings.py). It reads four keys:

| Key | What it does | Runs | Can the row be written? |
| --- | --- | --- | --- |
| `Register_Endian` | Sets the byte and word order | Before decoding | Yes |
| `High_Low` | Picks a formula by the size of the value | After decoding | No |
| `Offset` | Adds a constant | After decoding | Yes |
| `Context` | Picks or applies a formula using other variables | After the whole read is decoded | No |

#### Order of operations

``` ini
raw register(s)
  -> Register_Endian         assemble the bytes
  -> data type               decode to a number, text or flags
  -> High_Low                if present, it is the whole scaling step
     or unit x, then Offset  otherwise
  -> Context                 uses the result of the step above as x
  -> published value
```

For example, a raw value of 500 with `unit` = `0.1A` and `{"Offset": -40, "Context": {"formula": "x*{ct_ratio}"}}` becomes 500 x 0.1 = 50, then 50 - 40 = 10, and with a `ct_ratio` of 20 is published as 200.

`High_Low`, `Offset` and `Context` change numbers only. Text values pass through unchanged. A whole-number result is published as an integer.

#### Syntax

The cell holds one JSON object. Keys are matched without regard to case, and several keys may be combined:

```json
{"Register_Endian": "little_endian-CDAB", "Offset": -40}
```

A single setting may also be written as `Key:value`, for example `Offset:-40`. MPG ignores any other key. Invalid JSON is logged as a warning, and the whole cell is then ignored.

Inside a CSV file the cell is quoted and each quote mark is doubled: `"{""Offset"":-40}"`. The protocol editor does this for you.

#### Endian Order

```json
{"Register_Endian": "little_endian-CDAB"}
```

Sets the order for this row, overriding the protocol-wide `byteorder` setting. The four orders are listed under [Byte and Word Order](#byte-and-word-order). The aliases `big`, `be` (ABCD), `little`, `le` (CDAB), `abcd`, `badc`, `cdab` and `dcba` are also accepted. An unknown name logs a warning and uses the protocol default.

Word order matters only for values that span several registers. Byte swapping (`BADC` and `DCBA`) also applies to single registers.

For multi-register values, this is the most important setting to get right. EG4 18KPV input registers, for example, require `little_endian-CDAB` for all 32-bit energy counters.

#### Value Formulas

`High_Low` holds one or more `x?(low,high]->formula` blocks. `x` is the decoded value, and the first block with `low < x <= high` wins:

```json
{"High_Low": "x?(0,32767]->x x?(32767,65535]->x-65536"}
```

- The lower bound is always excluded and the upper bound always included. A `)` is accepted in place of `]`, but means the same.
- The formula replaces both the `unit` multiplier and `Offset`, so include any scaling in it, for example `x/10`.
- A value that matches no block is published as decoded, **without** the `unit` multiplier. A block that starts at `(0` does not match 0.
- `{name}` variables cannot be used here. Use `Context` for that.

#### Offset

```json
{"Offset": -40}
```

Adds a constant after the `unit` multiplier: `value = raw x unit + Offset`. Use it for a fixed bias, such as a temperature stored with 40 added to it. The offset is in published units. It is ignored when `High_Low` is present.

#### Context (values that depend on another register)

`Context` chooses a formula from the **current value of another decoded variable**. It is how a protocol applies a scale factor that the device reports in a register of its own, as SunSpec does (`A_SF`, `V_SF`, `W_SF`, ...).

```json
{"Context": {"key": "current_sf", "cases": {"-2": "x/100", "-1": "x/10", "0": "x", "1": "x*10"}, "default": "x"}}
```

- `key` is the `variable name` of another row in the same map. That row is read and decoded like any other, so keep it in the map (a `diagnostic` row is fine).
- `cases` maps a value of that variable (written as text, `"-2"`) to a formula in `x`, the raw value of this row. Formulas are the same arithmetic expressions as in [Value Formulas](#value-formulas).
- `range` is a shortcut for power-of-ten scale factors: `[low, high]` (or the text `"low~high"`, each bound within +/-50). When the key variable's value is a whole number inside the range, the formula is `x/10**n` for negative `n`, `x` for 0 and `x*10**n` for positive `n`. `cases` is checked first, so an explicit case overrides the range for that value. It can be used with or without `cases`.
- `default` is optional and is used when no case (and no range) matches. Without it the raw value is published unchanged. SunSpec marks "scale factor not implemented" as `0x8000` (-32768), so those readings are published raw.
- The adjustment runs after every value in the read has been decoded, so a key row may come anywhere in the CSV. The key variable must be read in the same polling pass, or once at [startup](#startup-rows-read-once-per-connection).
- Give a row that is used as a `key` or `{name}` no `Context` of its own. `Context` rows are adjusted in map order, so the result would depend on which row comes first.

For SunSpec, use `"range": [-10, 10]` (the range the standard allows) instead of writing a case for every value. Negative factors divide (`x/100`, not `x*0.01`) so results such as 12.5 stay exact, and the range does this for you:

``` ini
72,ac_current,AC Current,A,USHORT,,,R,"{""Context"":{""key"":""current_sf"",""range"":[-10,10]}}",...
76,current_sf,AC Current Scale Factor,,SHORT,,,R,,...
```

#### Variables in formulas

A formula may name other decoded variables with `{name}`, which is replaced by that variable's current value (the `variable name` of another row in the same map). This covers scales that depend on a ratio of two settings, such as instrument-transformer ratios:

```json
{"Context": {"formula": "x*{pt1}/{pt2}"}}
```

- `key` is optional when the adjustment has a single `formula`, as above. With a `key`, `cases`, `range` and `default` choose the formula as before, and the chosen formula may use `{name}` too.
- Only numeric variables work. If a named variable was not read in the same polling pass (or is text), the raw value is published unchanged, exactly as for a missing `key`. Give the rows you reference no `read interval` of their own (or the same interval as the rows that use them) so they are present in every pass.
- Arithmetic is limited to `+ - * / // % **`, parentheses and unary minus; there are no comparisons or functions.
- `x` is inserted without parentheses. If it can be negative, write `(x)**2`, not `x**2`, which gives -9 for an `x` of -3. A mode switch can be written arithmetically: `x*({mode}+(1-{mode})*{ratio})` is `x` when `mode` is 1 and `x*ratio` when it is 0. Alternatively use `key`/`cases` for a branch on one variable.
- Each substituted value is wrapped in parentheses, so negative values keep their sign. A division by zero leaves the raw value and logs a warning.
- `unit` multipliers are applied before `Context`, so `x` already includes them.

#### Shared expressions: `context_variables`

When many rows need the same long formula, define it once in the protocol's JSON file and refer to it by name. Each entry is an expression string, or a `key`/`cases`/`default` object like a row's Context. An entry may use decoded variables and other entries, **in any order** (the web JSON editor lists nested keys alphabetically and saves them that way, so an entry is often written before the entries it uses):

```json
"context_variables": {
  "ct_ratio": { "key": "ct2", "cases": { "333,80,100,200": "{ct1}" }, "default": "{ct1}/{ct2}" },
  "current_scale": "{basic_parameter_mode}+(1-{basic_parameter_mode})*{ct_ratio}"
}
```

A row then carries only `{"Context": {"formula": "x*{current_scale}"}}`.

- Entries are evaluated once per polling pass from the decoded values and are not published. If an input was not read in that pass the entry is skipped, and rows that use it publish the raw value. Entries that depend on each other in a circle are skipped too.
- A decoded variable with the same name wins over an entry, so do not reuse a variable name.
- In `cases`, one key may list several values separated by commas (`"333,80,100,200"`), so a formula is written once instead of once per value.

The Accuenergy Acuvim II map uses this to follow the meter's Primary/Secondary parameter mode and its PT/CT ratios; see [Accuenergy.md](../devices/Accuenergy.md).

`Context` and `High_Low` apply when reading only. They cannot be reversed, so MPG refuses to write a numeric row that carries either one. To keep a setting writable, leave the point raw and publish its scale-factor register beside it, as the ABB/FIMER SunSpec maps do.

The same mechanism handles a sign or direction register: `{"Context": {"key": "direction", "cases": {"1": "-x", "0": "x"}}}` makes a power value negative while `direction` is 1.

It also covers a scale the meter selects with a setting register. Accuenergy's Acuvim II reports energy as `Rx/10` kWh in Primary energy display mode and `Rx/1000` kWh in Secondary mode, chosen by register `0x1019`, so each energy row carries `{"Context": {"key": "energy_display_mode", "cases": {"0": "x/10", "1": "x/1000"}, "default": "x/10"}}` and the map reads `0x1019` as the `energy_display_mode` row. Those energy registers are writable on the meter, so the map lists them as `R` (see the note on writable rows above).

#### Bit Flag Codes

Flag and enum names are **not** adjustments. Put them in the `values` column or in the protocol JSON; see [Value Ranges and Codes](#value-ranges-and-codes). MPG ignores them in the `adjustments` column.

In a flag table, a key that joins bits with `&` matches when **all** the named bits are set, and its label **replaces** the labels of those single bits:

```json
{"b0": "StandBy", "b0&b1": "Operational", "b1": "Error"}
```

| Bits set | `_desc` |
| --- | --- |
| `b0` | `StandBy` |
| `b1` | `Error` |
| `b0` and `b1` | `Operational` (not `StandBy,Error`) |

Other set bits are still listed, so `b0`, `b1` and `b2` with a `"b2": "Hot"` entry gives `Hot,Operational`. If one combination contains another (`b0&b1` and `b0&b1&b2`), only the larger one is published. Combinations work in the JSON descriptor and inline, on every transport.

#### Writing adjusted values

For a row with a `unit` multiplier or an `Offset`, MPG reverses the decode before writing: `raw = (value - Offset) / unit`, rounded to a whole number for integer types. The `values` range is checked in published units.

#### Troubleshooting adjustments

| Symptom | Likely cause |
| --- | --- |
| Value is unscaled | The `key` or a `{name}` was not read in that pass, or no case or `default` matched |
| Value is unscaled and has a `High_Low` | The value matched no block |
| A warning names the cell | Invalid JSON, a bad `Offset` or `Register_Endian`, or a formula that failed (such as division by zero) |
| A large 32-bit number looks wrong | Wrong word order; try `little_endian-CDAB` |
| Writing is refused | The row has a `High_Low` or `Context` adjustment |

To test a cell before saving it, use **Try it on a sample value** in the editor popup, described below.

#### Editing adjustments in the web UI

In the protocol editor, click an **Adjustments** cell (or focus it and press Enter) to open the adjustments popup. The cell itself is read-only, so every change goes through the popup's checks.

The popup is guided without being closed:

- **The four adjustments MPG uses** each get typed controls and are checked strictly: `Register_Endian` (a list of the four standard orders), `Offset` (a number), `High_Low` (a table of ranges and formulas) and `Context` (either one formula, or "pick the formula from another variable" with a cases table, an optional scale-factor range and a default).
- **Variables are offered as you build.** When you pick a `key` or insert `{name}`, the popup lists the protocol's variables and, separately and first (amber), the protocol's [`context_variables`](#shared-expressions-context_variables) from its JSON file. Hover a context variable to see its definition. The popup says which file defines them, because that file is not shown on this screen.
- **Custom keys** let you add any other key with a JSON value. MPG does not use it today, so it is flagged as a warning and kept exactly as written.
- **Raw JSON** shows the whole object, and can be edited and applied back to the form, for cases the form does not cover.
- **Try it on a sample value** runs the current adjustments through the same code the gateway uses, with sample values for `x` and for any variables the formulas read, and shows the result and the formula chosen. For a context variable it asks for the variables it is built from (for `power_scale`, the PT and CT ratios), because the gateway computes the context variable from them.

Every change is checked by the server, which uses the same rules MPG applies when it loads the map, so the popup cannot accept something the gateway would not understand:

| Result | Examples | Effect |
| --- | --- | --- |
| Error | invalid JSON, duplicate keys, an unknown `Register_Endian`, a non-numeric `Offset`, an unbalanced or unsupported formula (`2x`, `sqrt(x)`), a `High_Low` range whose lower bound is not below its upper bound, a `Context` key with nothing to choose from | **Apply** stays disabled. |
| Warning | a key MPG does not use, a `{name}` or `key` that is not a variable of this protocol, overlapping `High_Low` ranges, an `Offset` next to a `High_Low` (ignored), a `Context` formula that never uses `x` | The value can still be applied. |
| Note (information) | a formula uses a context variable: the note names the JSON file that defines it and gives its definition, for example "`{power_scale}` is a context variable defined in the protocol JSON file acrel/acrel_dtsd1352_c.json (under context_variables): `{pt_ratio}*{ct_ratio}`"; or a row has the same name as a context variable, so the row's value is used | None; the value is valid. |

A `{name}` that is neither a variable nor a context variable is flagged as a warning, and the warning lists the context variables the protocol does define, with their file. If you edited the protocol JSON in the web UI, the message names the copy in the config folder.

**Apply** writes the checked, one-line JSON into the cell and the existing save runs as before: the edit is staged and committed to the override CSV like any other field. The save endpoint (`PATCH /api/protocols/{id}/field`) applies the same check, so a value sent directly to the API is rejected with `422` if it is invalid.

The popup uses three endpoints under `/api/protocols/adjustments/`: `GET options` (the protocol's variable names, its `context_variables` with their definitions and source file, and the fixed choices), `POST validate` (returns `errors`, `warnings`, `notes` and the normalized value) and `POST preview`.

The ? button in the popup’s header opens this screen’s annotated help page in a new tab (the same page as Help → This Screen, which the popup covers), so you can read it without losing unapplied edits.

### Write Mode

The `writable` column sets the read/write permission sourced from the manufacturer's specification. This is immutable from the protocol CSV — user write-back is enabled separately through the web UI (see [Managing Write-Back](#managing-write-back-via-the-web-ui)).

| Value | Meaning |
| --- | --- |
| `R` | Read-only. Default if omitted. |
| `RW` | Read and write supported by the device. `W` and `YES` are accepted as aliases of `RW` by the loader. |
| `WO` | Write-only — never polled (for command registers such as "clear energy" whose read-back is meaningless). |
| `RD` | Read disabled — register is skipped during polling. Use it to document registers that are expensive or optional (per-order harmonics, optional I/O modules) without reading them by default. |

---

### Value Ranges and Codes

The `values` column serves two purposes.

**Validation range** — a hyphen or tilde-separated range defines the valid values for write safety:

Write ranges in **the units you see** in the web UI and bridge output. With `unit` = `0.1V`, a limit of 40 V to 52 V is `40-52`; decimals such as `46.5-50` are allowed. MPG checks the value you send against this range, then encodes it (reversing `Offset` and the unit multiplier) before writing. A row with no range only has to fit its data type after encoding.

``` ini
0-100
0~65535
```

When no range is given, the valid range defaults to the full range of the `data type`, so signed types accept negative values:

| Data type | Default range |
| --- | --- |
| `BYTE` | 0 – 255 |
| `USHORT` | 0 – 65535 |
| `SHORT` | −32768 – 32767 |
| `UINT`, `ACC32` | 0 – 4294967295 |
| `INT` | −2147483648 – 2147483647 |
| `UINT64` | 0 – 18446744073709551615 |
| `INT64` | −9223372036854775808 – 9223372036854775807 |
| `FLOAT32` | ±3.4028235e38 |
| `FLOAT64` | ±1.7976931348623157e308 |
| `#bit` (unsigned, N bits) | 0 – 2^N−1 |
| `#sbit` (signed, N bits) | −2^(N−1) – 2^(N−1)−1 |
| `#smbit` (sign-magnitude, N bits) | −(2^(N−1)−1) – 2^(N−1)−1 |
| Anything else (flags, strings) | 0 – 65535 |

**Enum codes** — a JSON object maps raw values to human-readable labels. Any data type can use codes:

```json
{"0": "Idle", "1": "Charging", "2": "Discharging", "3": "Fault"}
```

Codes can also be defined in the JSON descriptor as `{documented_name}_codes`, which is useful when the code table is large.

#### Where Code Tables Live, and Which One Wins

A code table can come from two places, and both feed the **same store**:

| Source | Where | Stored as |
| --- | --- | --- |
| **Protocol JSON** (preferred) | `{documented_name}_codes` key in the protocol's `.json` file | `{documented_name}_codes` |
| Inline | A JSON object in a row's `values` column | `{documented name}_codes`, built from the row's `documented name` |

The `documented name` is normalized (trimmed, lower case, spaces to underscores) before `_codes` is appended, so the row "Alarm Flags" and the JSON key `alarm_flags_codes` are the same name. When MPG looks up the table for a row it tries the row's documented name first and then its variable name.

**If both sources define a table with the same name, the JSON table wins and the inline table is silently ignored.** MPG reads the JSON first and registers an inline table only when no table of that name exists yet. No warning is logged. A stale JSON table therefore overrides a correct inline one, which is easy to miss because the CSV still looks right. If a row's labels do not match its `values` cell, check the JSON for a table of the same name.

Define code tables in the JSON descriptor. The protocol editor in the web UI can edit them, and having one source avoids the override above. Use the inline form for a short table that belongs to one row and that you will not edit in the UI.

What a table produces does not depend on where it was defined:

- **Enum rows** (numeric keys such as `{"0": "Idle", "1": "Charging"}`) publish the raw number under the variable name and the label under a companion `<variable_name>_desc` variable.
- **Flag rows** (`8BIT_FLAGS`, `16BIT_FLAGS` and the other flag types, with `bN` keys) publish the field's number as decimal text under the variable name, and the names of the set bits, comma separated, under `<variable_name>_desc`. Bits with no name in the table are left out of `_desc`. A flag row without a table publishes the number alone.
- **Writing a flag row** takes the decimal number. The older form, a string with one `0` or `1` for every bit, bit 0 first, is still accepted.
- **Upgrading:** flag variables used to hold the names (or a bit string when there was no table). Point anything that matches on names at `<variable_name>_desc`. Stored history keeps the old values.
- A `_desc` entry is added for every row that has a table, unless a variable of that name already exists or is hidden by the variable screen.

#### Shared Code Tables

A table that many rows share, such as the event numbers of a meter's event log, is defined once in the JSON descriptor under any name and referenced from the `values` column with `@name`:

``` json
{ "event_numbers": { "256": "Power on", "257": "Power off", "512": "Clear" } }
```

``` ini
register,variable name,documented name,data type,values
[event_{i}_base+3],event_{i}_number,Event {i} number,USHORT,@event_numbers
```

Every row that names the table, including every record of a [template row](#template-rows-dynamic-register-maps), gets the same table (shared, not copied) and the usual `_desc` companion with the text. A name that is not an object in the JSON is ignored with a warning.

As with a table named after a documented name, a JSON table wins over an inline one, and the same table is used wherever it is referenced.

---

### Home Assistant Columns

Three optional columns refine how a register appears in Home Assistant when the [MQTT bridge](../bridges/MQTT/MQTT_bridge.md#home-assistant-discovery) has `discovery_enabled = true`. All are blank by default, which is the right choice for most registers: the bridge infers sensible values from the `unit` column.

| Column | Values |
| --- | --- |
| `ha device class` | Any Home Assistant device class valid for the entity (`battery`, `voltage`, `power`, ...). `none` suppresses the inferred class. |
| `ha state class` | `measurement`, `total`, `total_increasing`, or `none`. Sensors only. |
| `ha entity category` | `diagnostic` (sensors and controls) or `config` (controls only). Anything else is ignored. |

Rules worth knowing:

- An explicit value always wins over inference; a blank cell never overrides it. Override files follow the same rule.
- Home Assistant rejects an entity whose unit is not valid for its device class, so MPG infers a class only for units it is certain about (`V`, `A`, `W`, `kWh`, `Hz`, `°C` and similar, matched ignoring case and spacing). Set the column yourself for anything else, for example `battery` on a `%` state-of-charge register.
- Text and enum-mapped values never receive a unit or state class.
- Entries with a `values` range also set the min/max of the Home Assistant number control for that register (in the same units you see). Narrow the range to tighten the limits.

#### Editing the columns in the web UI

In the **protocol editor** the three columns appear between **R/W** and **Adjustments** as dropdowns, in the same inline-edit style as the other cells. A change is staged immediately (the row is marked as edited) and written to the CSV when you commit. In a **device view** the same columns are shown as read-only text, and they are hidden for the `json` registry. The **Create Protocol** page offers the same dropdowns for every new row.

- The offered device classes depend on the registry type: input and holding registers offer sensor classes, discrete inputs offer binary-sensor classes, and coils offer binary-sensor classes plus `outlet` / `switch` (a coil is a binary sensor while read-only and a switch once it is enabled for writing; a class that does not fit the entity a coil ends up as is dropped with a warning in the log).
- `none` means "send no class" and is offered for device class and state class only. Entity category is either blank, `diagnostic` or `config`.
- A value already in a CSV that the dropdown does not offer (for example a newer Home Assistant class you typed by hand) is shown as `<value> (custom)` and kept as-is; it can be left alone but a *different* unlisted value is rejected.
- The same rules are enforced by the server, so a direct API call cannot stage a value the dropdown would not offer (HTTP 422 with the reason).
- CSV and JSON exports from the editor include the three columns.

**Upgrading.** Starting MPG applies database migration `0005_ha_columns` automatically. Existing rows start with the three columns unset and are filled from the CSVs on the next scan, including rows with uncommitted edits (their staged edits are kept), so committing an older edit never blanks a value that is in the file.

To fill the columns for an existing protocol library in one pass, run `python tools/add_ha_columns.py` (a dry run; add `--apply` to write).

### Per-Register Read Intervals

The `read interval` column overrides the transport's default polling interval for a specific register. The transport's `read_interval` (in seconds) is the minimum resolution.

| Format | Meaning | Example |
| --- | --- | --- |
| `#x` | Transport interval × # | `3x` with `read_interval=5` → 15s |
| `#s` | Fixed seconds | `30s` → every 30 seconds |
| `#ms` | Fixed milliseconds | `500ms` → every 500ms |
| `startup` | Once per connection, not polled | See [Startup Rows](#startup-rows-read-once-per-connection) |

A value shorter than the transport interval is silently clamped to the transport interval.

#### Startup Rows (read once per connection)

Configuration that rarely changes (transformer ratios, communication settings, pulse constants) and logs (history, events) do not need polling. A row whose `read interval` is `startup` (`once` is accepted too) is read once when the transport connects, and again after a reconnect. For Modbus this is the startup routine in `classes/discovery/startup.py`; polled serial transports (`serial_base` subclasses such as `serial_vebus`) read the command once, serve the payload from memory on every later cycle, and publish the decoded values as `static_values` for Context formulas in the same way.

The row is otherwise an ordinary row: it is listed in the register map, can be selected, masked or screened in the web UI, keeps its data type, unit, code table and adjustments, and is skipped when it is marked `RD` or `WO`.

``` ini
register,variable name,documented name,unit,data type,read interval,writable
0x008D,pt_ratio,Voltage transfer(PT),,USHORT,startup,RW
```

- The decoded values are cached and added to **every** poll cycle's data, so bridges and the web UI see them like any other value.
- Context formulas can use the cached values (`x*{pt_ratio}` in a polled row works although `pt_ratio` is not read in that pass).
- If the first read is incomplete (the device was slow to answer after connecting), it is retried at the start of a poll cycle, up to three more times, a minute apart. After that the cached values stay as they are until the next connection.
- A change made at the device is picked up at the next connection, not before.
- Requests follow the protocol's `batch_size` and never span a [reserved register](#reserved-registers-unreadable_registers).

#### Record Blocks (history and event logs)

Some meters return history and event logs as numbered **records**. Reading `words` registers at a record's address returns the whole record, every record has the same layout, and the meter answers only a whole-record read at exactly that address. A normal read range cannot express this (it would merge neighboring records), so the protocol JSON declares the block:

``` json
{
  "record_blocks": {
    "history_month": { "registry": "holding", "address": "0x1001", "records": 48, "words": 60, "address_step": 1 },
    "event":         { "registry": "holding", "address": "0x3001", "records": 100, "words": 6 }
  }
}
```

| Field | Meaning |
| --- | --- |
| `registry` | `holding` (default), `input`, `coil` or `discrete`: which map the fields belong to and which function code reads them. |
| `address` | Address of record 1 (a number or `"0x..."`). |
| `records` | Number of records (1-256). |
| `words` | Registers per record (1-256), requested exactly. |
| `address_step` | Address distance between records. Default `1`. |

Record `k` (1-based) is read at `address + (k - 1) * address_step`. The fields are described **once**, in [template rows](#template-rows-dynamic-register-maps) that use `{i}` for the record number and `[<block name>_{i}_base+<word offset>]` for the position inside the record (the offset counts words from the start of the record, not addresses):

``` ini
register,variable name,documented name,unit,data type,values,read interval,writable
[history_month_{i}_base+0].0,history_month_{i}_year,Month {i} year,,BYTE,,startup,RD
[history_month_{i}_base+2],history_month_{i}_forward_active_energy,Month {i} forward active energy,0.01kWh,UINT,,startup,RD
[event_{i}_base+3],event_{i}_number,Event {i} number,,USHORT,@event_numbers,startup,RD
```

- The block name is the stem of the anchors: MPG defines `<name>_count` and `<name>_<k>_base` from the JSON, so the template rows need no other setup.
- Record fields are always read at startup. They are decoded like any row, including units, code tables and Context formulas.
- A record is requested only if at least one of its rows is enabled, so shipping the fields `RD` (read disabled) costs nothing until you enable some in the protocol editor.
- A record that does not answer is skipped. After three unanswered records in a row the block is abandoned (a meter with less history than the block allows is normal), and a device that answered none of its ordinary startup rows is not asked for records at all.
- In memory the fields have addresses far above any real register (`0x1000000` and up), so they never collide with wire addresses, are never polled, and do not enlarge the register map.

#### Reserved Registers (`unreadable_registers`)

A manufacturer's table often lists reserved ranges between the documented registers, and a meter may refuse a whole read request that touches one. Declare them in the JSON, per registry type, as addresses or inclusive ranges:

``` json
{
  "unreadable_registers": {
    "holding": ["0x0067-0x0076", "0x0090", "0x00C4-0x0120"]
  }
}
```

- A polling window or startup request is split so it never includes one of these registers: two registers share a request only when nothing unreadable lies between them.
- A row that itself sits on an unreadable register is skipped with a warning.
- With no `unreadable_registers`, requests are built exactly as before.
- Where the manual documents a register inside a range it also lists as reserved (an overlap in the manufacturer's table), leave that register out of the list.

---

### Unit Multipliers

A unit string can include a numeric multiplier prefix that MPG applies automatically to scale the raw register value:

``` ini
0.1V      → raw value × 0.1, published with unit "V"
0.01A     → raw value × 0.01, published with unit "A"
1kWh      → raw value × 1, published with unit "kWh"
```

The multiplier is parsed as a float. A multiplier of zero is treated as 1.0 (no scaling).

---

## How MPG Decodes a Register

Understanding the decode pipeline clarifies why address format, data type, and adjustments must all agree.

### Single 16-bit Register

For a standard `USHORT` or `SHORT` register at address `N`:

1. The Modbus layer reads register `N` → raw 16-bit value.
2. Byte order within the register is applied (almost always big-endian by default).
3. Adjustment formulas are applied if present.
4. The unit multiplier scales the result.
5. The value is published under `variable_name`.

### Multi-Register Pairs and Quads

For a multi-register entry (e.g. `40_41` with `data type = UINT`):

1. `entry_word_count` is determined from the address token count (2 tokens → 2 words). The `data type` is cross-checked; a mismatch logs a WARNING and the address count wins.
2. `calculate_registry_ranges` includes **all addresses in the token list** in the Modbus read request. For non-contiguous pairs like `40_50`, both registers are covered even though they are far apart.
3. The Modbus layer reads the full range covering all addresses; the raw values land in the registry dictionary keyed by address.
4. `_register_words_to_bytes` assembles the bytes using the **explicit address list in token order**: `registry[40]` contributes bytes 0–1, `registry[41]` contributes bytes 2–3. This is independent of which address is numerically lower — token order is the sole authority.
5. The `Register_Endian` adjustment (if present) controls word reversal and byte swap within each word before assembly.
6. The assembled bytes are decoded as the specified `data type` (`UINT` → unsigned 32-bit integer, etc.).
7. Adjustment formulas, unit multiplier, and enum code substitution are applied.
8. The value is published under `variable_name` (e.g. `epv1_all`) as a single logical metric.

#### Text Keys (labels and OBIS codes)

Some devices are not addressed by register number at all. VE.Direct sends labeled lines (`V`, `I`, `SOC`), VE.Bus uses named fields (`F_AC_IN_V_L1`), and SMA Speedwire uses OBIS codes (`0:1.8.0`). For these, set `"register_key_type": "text"` in the protocol's JSON:

``` json
{
  "transport": "serial_vedirect",
  "register_key_type": "text"
}
```

In a text-keyed protocol every `register` cell is a literal key:

- The key is kept exactly as written: case is significant (`soc` and `SOC` are different keys), and dots, colons and underscores belong to the key. Nothing is parsed as a bit or byte offset, range or list. A key that looks like a number (`5`, `0x10`) is still a key.
- The key is available to transports as `entry.register_key`. Transports should match incoming data on `register_key`.
- `entry.register` holds a stable integer id for the key (0, 1, 2 ... in order of first appearance), so code that indexes by integer keeps working. Rows that repeat a key share one id. The id depends on row order and is not an address.
- Bit and byte offsets, ranges and underscore lists are not available. The `data type` column still sets how the value is decoded.

Without this setting a label in the `register` column is treated as a malformed number: the row is skipped with a warning. That is deliberate, so that a typo in a numeric map cannot silently become a label.

#### Template Rows (dynamic register maps)

Some specifications, SunSpec in particular, let a device place its blocks wherever its equipment requires, so a fixed address in the CSV would be wrong for some devices. A protocol like that names a discovery provider in its JSON (`"discovery": "sunspec"`). On every connect the gateway asks the device where its blocks are and reports the answers as named **anchors**. The CSV describes registers relative to those anchors:

| In the `register` column | Meaning |
| --- | --- |
| `[inverter_1_base+14]` | Anchor `inverter_1_base` plus 14 (`+ - * / %` and parentheses are allowed). |
| `[meter_{i}_base+18]` | Offset 18 into meter number `i`. |

`{i}` (also usable in `variable_name`, `documented_name`, `adjustments` and `note`) repeats the row once per instance found, numbered from 1. The instance count is the anchor named after the text before `_{i}_` with `_count` added (`meter_count` here). No instances means no rows. A `Context` adjustment that must follow the instance says `"key": "meter_{i}_ac_power_sf"`.

The JSON's `discovery_defaults` give every anchor a value at load time, so the map is complete before any device is read. For `solaredge_sunspec` those defaults reproduce the fixed layout the map had before, and the rows the device does not have simply drop out once it has been read. Static protocols do not use any of this and are never touched.

Rows built from a template are marked as dynamic in memory only; they are never written back to a CSV. Equipment that repeats is named with an instance number in the variable name (`meter_2_ac_power`), and the variable mask and screen files use those names like any other. The full design, the SunSpec anchors and how to write a provider are in [Dynamic Register Discovery](../architecture/dynamic_register_discovery.md).

### Register Merge at Scan Time

MPG's scanner automatically detects and merges `_l`/`_h` register pairs in raw protocol CSV files before storing them in the database. A pair is detected when:

- Row N has a `variable name` ending in `_l`
- Row N+1 has `variable name` equal to the stem + `_h`
- Both addresses are plain integers

The merge produces a single database row with:

- `variable_name` = the stem (e.g. `echg_all`)
- `register` = `"{low_addr}_{high_addr}"` (e.g. `"40_41"`)
- `data_type` = `UINT` (inferred or inherited)
- `adjustments` = inherited or user-supplied (this is where `Register_Endian` is set)

The `_l` and `_h` rows in the original CSV are a naming convention that signals to the scanner that a pair exists. Once merged, neither suffix appears in any output, database, or mask file. The runtime decoder never looks for `_l`/`_h` names — it reads the address token list and data type exclusively.

This means a manufacturer CSV that uses a different pair-naming convention (or no naming convention at all) requires manual entry of the `low_high` address format directly in the `register` column.

---

## Variable Mask and Screen

The **M** (mask) and **S** (screen) toggles in the protocol register table control which variables are published to all outputs — databases, MQTT, InfluxDB — independently of write-back.

**Mask (allowlist):** When any variable for a device has mask enabled, MPG publishes *only* masked variables. It acts as an explicit include list. If no variables are masked, all variables are published.

**Screen (blocklist):** Screened variables are always excluded from all outputs, regardless of mask settings. The mask is applied first, then the screen.

Both lists are written to per-transport text files on commit:

``` ini
config/variable_mask_{transport_name}.txt
config/variable_screen_{transport_name}.txt
```

These files contain one logical variable name per line (the stem name, without `_l` or `_h` suffixes). Mask and screen are mutually exclusive per register — enabling one automatically disables the other in the UI.

---

## Protocol Overrides

User edits made in the protocol editor (field values such as `note`, `adjustments`, `unit`, `variable name`) are written to an override CSV on commit:

``` ini
config/{protocol_name}.{registry_type}_registry_map.override.csv
```

At startup, the runtime loads the base protocol CSV first, then merges the override on top — any row whose `documented name` matches is updated with the override values. This preserves the original protocol file while allowing user customization that survives protocol library updates.

---

## Custom Protocols

To create a new protocol:

1. Create a folder under `protocols/` named after the manufacturer.
2. Create a `.json` descriptor (optional but recommended).
3. Create one or more CSV registry map files following the column layout above.
4. Place the files in the manufacturer folder. The scanner discovers them automatically on the next scan.
5. In the web UI, use the **Create Protocol** button for a guided walkthrough, or use the **Analyze** page to read registers live from a connected device and build the map interactively.

CSV delimiter can be `,` or `;`. Column headers are case-insensitive. An empty `variable name` column causes MPG to use `documented name` as the variable name for that row.

---

## Managing Write-Back via the Web UI

Write-back allows MPG to push values from an external source (MQTT, Home Assistant, etc.) back to a device holding register.

### Prerequisites

- The register must have `writable = RW` or `W` in the protocol CSV (Gate 1 — the protocol permits writing).
- The user must enable the **W** toggle for that register in the scraper's protocol table (Gate 2 — the user explicitly opts in).
- The transport must have `write_enabled = true` in `config.cfg`.

Both gates must be satisfied. A register that is read-only per the protocol cannot be write-enabled in the UI regardless of configuration.

### Enabling Write-Back on a Register

1. Open the Scrapers menu and select the scraper device.
2. In the Protocol Metrics section, find the holding register to enable.
3. Check the **W** box. The UI enforces the two-gate rule and disables the checkbox for read-only registers.
4. Click **Commit All Changes**.

### What Happens on Commit

``` ini
config_writer.commit_all():
├── Writes config.cfg
├── Writes config/{device_name}.writable.csv
│     documented name,write
│     charge_voltage_limit,W
└── Writes variable_mask_{transport_name}.txt / variable_screen_{transport_name}.txt files
```

A gateway restart is required after commit for write-back to take effect.

### The Full Write-Back Flow, End to End

``` ini
User in Web UI
    │  Checks the W box on "charge_voltage_limit" (holding register 0x24)
    ▼
Protocol Service (toggle_register_field)
    │  Gate 1 — is_writable_by_protocol: write_mode_protocol ∈ {RW, W, WO}
    │  Gate 2 — DeviceProtocolSelection.user_write_enabled = True
    ▼
Commit (config_writer.commit_all)
    ├── Writes config.cfg
    ├── Writes eg4_18kpv.holding_registry_map.override.csv
    │     documented name,write
    │     charge_voltage_limit,W
    └── Writes variable_mask / variable_screen files

── Gateway restart required ──

MQTT Bridge (init_bridge, on scraper connect)
    ├── Checks scraper.write_enabled == True
    ├── Loads override CSV → allowlist = {"charge_voltage_limit"}
    ├── Walks holding register map:
    │     "charge_voltage_limit" → write_mode=WRITE ✓, in allowlist ✓
    │       → subscribes: home/inverter/{id}/write/charge_voltage_limit
    └── __write_topics = {"home/inverter/.../write/charge_voltage_limit": <entry>}

Home Assistant or other MQTT client
    │  Publishes: home/inverter/{id}/write/charge_voltage_limit → "54.4"
    ▼
MQTT Bridge (client_on_message)
    │  Looks up topic in __write_topics → found
    │  Calls _emit_message(entry, "54.4")
    ▼
Gateway on_message callback
    │  Validates value against register range (0~60 for voltage limit)
    │  54.4 is within range ✓
    ▼
Modbus Scraper
    │  write_enabled == True ✓
    │  Calls write_registers(0x24, [544])  ← FC16 by default; FC06 when the protocol sets write_function 6
    ▼
Physical Device
    Register 0x24 is now set to 54.4V
```

---

## Protocol Library

MPG ships with pre-built protocols for the following devices. All protocols are in the `protocols/` directory.

| Protocol Name | Device | Transport |
| --- | --- | --- |
| `abb_a41_a42` | ABB A41 / A42 (transcribed map) | Modbus RTU |
| `abb_b21` | ABB B21 / B23 / B24 energy meters | Modbus RTU |
| `abb_b23` | ABB B23 / B24 three-phase energy meters | Modbus RTU |
| `abb_fimer_react2_sunspec` | ABB / FIMER REACT2 SunSpec | Modbus TCP |
| `abb_fimer_sunspec` | ABB / FIMER legacy SunSpec inverters | Modbus RTU |
| `abb_fimer_trio_20_27` | ABB / FIMER TRIO-20.0 / 27.6 inverters | Modbus RTU |
| `abb_fimer_trio_50_60` | ABB / FIMER TRIO-50.0 / 60.0 inverters | Modbus RTU |
| `abb_fimer_trio_5_8_8_5` | ABB / FIMER TRIO-5.8 / 8.5 inverters | Modbus RTU |
| `abb_fimer_trio_tm_50_60` | ABB / FIMER TRIO-TM-50.0 / 60.0 inverters | Modbus RTU |
| `abb_fimer_vsn300_sunspec` | ABB / FIMER VSN300 / VSN700 SunSpec gateways | Modbus TCP |
| `abb_m4m` | ABB M4M (transcribed map) | Modbus RTU |
| `accuenergy_acuvim` | Accuenergy Acuvim II / IIR / IIE / IIW power meters | Modbus RTU |
| `acrel_acr10r` | Acrel ACR10R (partial preview map) | Modbus RTU |
| `acrel_adl100` | Acrel ADL100 (partial preview map) | Modbus RTU |
| `acrel_adl300` | Acrel ADL300 (partial preview map) | Modbus RTU |
| `acrel_dtsd1352_c` | Acrel DTSD1352-C three-phase DIN-rail energy meter | Modbus RTU |
| `acrel_pz300` | Acrel PZ300 (partial preview map) | Modbus RTU |
| `acrel_pz72_e3_p80_e3_pz96_e3` | Acrel PZ72-E3,P80-E3,PZ96-E3 (partial preview map) | Modbus RTU |
| `acrel_pz80` | Acrel PZ80 (partial preview map) | Modbus RTU |
| `afore_af_sl_hybrid` | AF-SL single-phase hybrid inverter (AF3.6K-SL) | Modbus RTU |
| `afore_bnt_t4` | BNT string inverter (two-MPPT layout) | Modbus RTU |
| `algodue_upm209` | Algodue UPM209 three-phase network analyzer (IEEE float registers) | Modbus RTU |
| `allen_bradley_powermonitor_3000` | Allen-Bradley PowerMonitor 3000 (partial preview map) | Modbus RTU |
| `alphaess_smile_series` | AlphaESS SMILE household hybrid inverters and batteries | Modbus RTU / TCP |
| `anexo_energy_meter` | Anexo (EMH LZQJ-XC / DMTZ-XC with Interface Module XC Modbus) | Modbus RTU |
| `ant_bms` | ANT BMS | Bluetooth LE |
| `apsystems_ecu_sunspec` | APsystems ECU SunSpec gateway | Modbus TCP |
| `a_tronix` | A-Tronix Hybridpower AX2 Gen3 hybrid inverters (Solinteg / Wattsonic layout) | Modbus RTU |
| `autel_maxicharger` | Autel MaxiCharger AC Wallbox / Elite, AC Ultra and AC Single Charger | Modbus TCP |
| `autel_maxicharger_dc` | Autel MaxiCharger DC chargers (DH, DS, DT, DC Compact, DC Fast, DC HiPower) | Modbus TCP |
| `baker_hughes_suresens_sda` | Baker Hughes SureSens SDA (partial preview map) | Modbus RTU |
| `bmr_pla33` | BMR PLA33RX and PLA33RX E DL network analyzers | Modbus RTU |
| `bytronic_by4100` | Bytronic By4100 (partial preview map) | Modbus RTU |
| `bytronic_by6150` | Bytronic By6150 (partial preview map) | Modbus RTU |
| `bytronic_by8700` | Bytronic By8700 (partial preview map) | Modbus RTU |
| `carlo_em111_et112` | Carlo Gavazzi EM111 / EM112 / ET111 / ET112 single-phase meters | Modbus RTU |
| `carlo_em24_din` | Carlo Gavazzi EM24-DIN PFA / PFB / X (RS-485) | Modbus RTU |
| `carlo_em24_e1` | Carlo Gavazzi EM24 E1 (Modbus TCP) | Modbus TCP |
| `carlo_em300_et300` | Carlo Gavazzi EM330, EM340, ET330, ET340 three-phase meters | Modbus RTU |
| `carlo_em530_em540` | Carlo Gavazzi EM530 / EM540 three-phase meters | Modbus RTU |
| `cewe_cdm` | Cewe CDM (partial preview map) | Modbus RTU |
| `cewe_prometer` | Cewe Prometer (partial preview map) | Modbus RTU |
| `cewe_prometer_100` | Cewe Prometer 100 (partial preview map) | Modbus RTU |
| `chint_cps` | Chint CPS (partial preview map) | Modbus RTU |
| `chint_ddsu666` | Chint DDSU666 and DDSU666-CT single-phase meters | Modbus RTU |
| `chint_ddsu666_h` | Chint DDSU666-H (partial preview map) | Modbus RTU |
| `chint_dtsu666` | Chint DSU666,DTSU666 (core block) | Modbus RTU |
| `chisage_jup` | Chisage Jup single-phase hybrid inverter | Modbus RTU |
| `continental_control_systems_wattnode` | Continental Control Systems WattNode (partial preview map) | Modbus RTU |
| `daly_bms_d2` | Daly smart BMS, older boards | Bluetooth LE |
| `daly_bms_x81` | Daly smart BMS, newer boards | Bluetooth LE |
| `danfoss_slx` | Danfoss SLX inverters | ComLynx serial or EtherLynx |
| `danfoss_tlx` | Danfoss TripleLynx TLX, TLX Pro and TLX Pro+ inverters (also FLX) | ComLynx serial or EtherLynx |
| `danfoss_ulx` | Danfoss UniLynx ULX inverters | ComLynx serial |
| `delab_pqm` | Delab PQM (partial preview map) | Modbus RTU |
| `delta_dpm_520` | Delta DPM 520 (partial preview map) | Modbus RTU |
| `delta_dpm_530` | Delta DPM 530 (partial preview map) | Modbus RTU |
| `delta_rpi_gen2` | Delta RPI H3A to M50A solar inverters (variants 212-222) | Delta serial |
| `delta_rpi_h_series` | Delta RPI H3 to H5A solar inverters (variants 207-211, 85, 88) | Delta serial |
| `delta_rpi_m_series` | Delta RPI M6 to M30 solar inverters (variants 200-206) | Delta serial |
| `delta_rpi_sunspec` | Delta RPI inverters switched to SunSpec (models 103, 120-123, 160) | Modbus RTU |
| `dent_powerscout_3037` | DENT Instruments PowerScount 3037 (partial preview map) | Modbus RTU |
| `dent_powerscout_3_8_viewpoint` | DENT Instruments 3-8, ViewPoint (partial preview map) | Modbus RTU |
| `deye_sunsynk` | Deye / Sunsynk single-phase hybrid inverters, core monitoring subset | Modbus |
| `deye_sunsynk_3ph_hv` | Deye / Sunsynk three-phase high-voltage hybrid inverters (SG01HP3 / SG02HP3) | Modbus |
| `deye_sunsynk_3ph_lv` | Deye / Sunsynk three-phase low-voltage hybrid inverters (SG04LP3 / SG05LP3) | Modbus |
| `deye_sunsynk_hybrid` | Deye / Sunsynk single-phase hybrid inverters (SG01/02/03/04/05LP1 and US split-phase SG01LP1-US), full map | Modbus |
| `deye_sunsynk_micro_ess` | Deye hybrid microinverter / ESS units | Modbus |
| `dornscheidt_pro380` | KDK Dornscheidt PRO380 Modbus three-phase energy meters (same map as Inepro) | Modbus RTU |
| `eastron_eastron_sdm120m` | Eastron SDM120M single-phase energy meter | Modbus RTU |
| `easun_smg_ii` | EASUN / ISolar SMG II inverters and compatible white-label units (RS-232) | Modbus RTU |
| `eaton_93pm` | Eaton 93PM (partial preview map) | Modbus RTU |
| `eaton_bladeups` | Eaton BladeUPS (partial preview map) | Modbus RTU |
| `eaton_em19_m` | Eaton EM19 M (partial preview map) | Modbus RTU |
| `eaton_em20` | Eaton EM20 (partial preview map) | Modbus RTU |
| `eaton_em22_din` | Eaton EM22-DIN (partial preview map) | Modbus RTU |
| `eaton_iq100` | Eaton IQ100 Series / IQ130 / IQ140 / IQ150 (partial preview map) | Modbus RTU |
| `eaton_iq250_iq260` | Eaton IQ250, IQ260 (partial preview map) | Modbus RTU |
| `eaton_iq_dp_4000` | Eaton IQ DP 4000 (partial preview map) | Modbus RTU |
| `eaton_power_xpert_meter_pxm_1000` | Eaton Power Xpert Meter,PXM 1000 (partial preview map) | Modbus RTU |
| `eaton_pxm1000_series` | Eaton PXM1000 Series (partial preview map) | Modbus RTU |
| `eaton_pxm2000` | Eaton PXM2000 (partial preview map) | Modbus RTU |
| `eaton_pxm3000` | Eaton PXM3000 (partial preview map) | Modbus RTU |
| `eaton_pxm4000` | Eaton PXM4000 (partial preview map) | Modbus RTU |
| `edme_genius_mk6` | EDME Genius Mk6 (partial preview map) | Modbus RTU |
| `edmi_atlas_mk10` | EDMI Atlas MK10 (partial preview map) | Modbus RTU |
| `edmi_atlas_mk7` | EDMI Atlas MK7 (partial preview map) | Modbus RTU |
| `eg4_18kpv` | EG4 18KPV inverter | Modbus TCP |
| `eg4_3000ehv_v1` | EG4 3000EHV inverter | Modbus RTU |
| `eg4_gridboss_re` | EG4 GridBOSS / related equipment | Modbus RTU |
| `eg4_ll_s` | EG4 LL-S battery | Modbus RTU |
| `eg4_v58` | EG4 6000XP / 12000XP / 18KPV family | Modbus |
| `electrex_est` | Electrex Est (partial preview map) | Modbus RTU |
| `electrex_exa` | Electrex Exa (partial preview map) | Modbus RTU |
| `electrex_flash_96` | Electrex Flash 96 (partial preview map) | Modbus RTU |
| `electrex_plus` | Electrex Plus (partial preview map) | Modbus RTU |
| `electro_industries_shark_200` | Electro Industries Shark 200 (partial preview map) | Modbus RTU |
| `electro_industries_shark_200_200t` | Electro Industries Shark 200 / 200T (partial preview map) | Modbus RTU |
| `electro_industries_shark_50` | Electro Industries Shark 50 (partial preview map) | Modbus RTU |
| `electropribor_shch_02_72_96_120` | Electropribor SHCH 02,72,96,120 (partial preview map) | Modbus RTU |
| `elmeasure_basic` | Elmeasure Basic Power Meters,Alpha Plus,Omega (partial preview map) | Modbus RTU |
| `elmeasure_energy_process_monitor` | Elmeasure Energy Process Monitor (partial preview map) | Modbus RTU |
| `elmeasure_little_genius_plus` | Elmeasure Little Genius Plus (partial preview map) | Modbus RTU |
| `elmeasure_mps8000_mpu5110` | Elmeasure MPS8000,MPU5110 (partial preview map) | Modbus RTU |
| `elmeasure_prepaid_1p_prepaid_3p` | Elmeasure Prepaid 1P,Prepaid 3P (partial preview map) | Modbus RTU |
| `elster_a110c_a1100` | Elster A110C,A1100 (partial preview map) | Modbus RTU |
| `elster_a1140_a1700` | Elster A1140,A1700 (partial preview map) | Modbus RTU |
| `enerdis_enerium_100_200` | Enerdis Enerium 100-200 (partial preview map) | Modbus RTU |
| `enerdis_enerium_30` | Enerdis Enerium 30 (partial preview map) | Modbus RTU |
| `enerdis_enerium_50_150` | Enerdis Enerium 50-150 (partial preview map) | Modbus RTU |
| `enerdis_enerium_power_monitor_100_200_300` | Enerdis Enerium Power Monitor 100-200-300 (partial preview map) | Modbus RTU |
| `enphase_iq_gateway_rest` | Enphase IQ Gateway local REST API | Enphase REST |
| `enphase_iq_gateway_sunspec` | Enphase IQ Gateway SunSpec | Modbus TCP |
| `entes_emm` | ENTES EMM (partial preview map) | Modbus RTU |
| `entes_epm_07` | ENTES EPM-07 (partial preview map) | Modbus RTU |
| `entes_epr04` | ENTES EPR04 (partial preview map) | Modbus RTU |
| `entes_es32` | ENTES ES32 (partial preview map) | Modbus RTU |
| `entes_mpr1_series` | ENTES MPR1 Series (partial preview map) | Modbus RTU |
| `entes_mpr60` | ENTES MPR60 (partial preview map) | Modbus RTU |
| `entes_mpr7` | ENTES MPR7 Series (partial preview map) | Modbus RTU |
| `epever_b_series` | Epever B Series (partial preview map) | Modbus RTU |
| `epsolar_ls_b` | Epsolar LS-B Series (partial preview map) | Modbus RTU |
| `esy_sunhome_hybrid_inverter_inverter_single_phase` | ESY Sunhome HM6 single-phase hybrid inverter (partial community-derived map) | Modbus RTU |
| `fairland_inverx_elite_xlit5` | Fairland Inverx Elite XLiT5 pool heat pump (partial community-derived map) | Modbus RTU |
| `ff_le_03mq` | F&F LE-03MQ (core block) | Modbus RTU |
| `finder_7e` | Finder Series 7E,7E64,7E68,7E78,7E86 (partial preview map) | Modbus RTU |
| `forlong_drs_202m` | Forlong DRS 202M (partial preview map) | Modbus RTU |
| `forlong_drt_301c_ii` | Forlong DRT 301C-II (partial preview map) | Modbus RTU |
| `forlong_drt_301m` | Forlong DRT 301M (partial preview map) | Modbus RTU |
| `fortona_48tl200_fzsonick` | Fortona FZSoNick 48TL200 sodium-nickel battery (partial community-derived map) | Modbus RTU |
| `foxess_h1_lan` | FoxESS H1 LAN / KH / H3-style holding-register map | Modbus TCP |
| `frako_ema1496` | Frako EMA1496 (core block) | Modbus RTU |
| `fronius_sunspec` | Fronius SunSpec inverters | Modbus TCP |
| `ge_epm_7000_epm_7100` | GE EPM 7000 / EPM 7100 (partial preview map) | Modbus RTU |
| `goodwe_energy_storage` | GoodWe energy storage / hybrid inverters | Modbus RTU |
| `growatt_2020_v1.24` | Growatt inverter protocol v1.24 | Modbus RTU |
| `growatt_bms_canbus_v1.04` | Growatt BMS CAN bus v1.04 | CAN bus |
| `growatt_bms_rs485_1xsxxp_ess_v2.01` | Growatt BMS RS-485 ESS v2.01 | Modbus RTU |
| `growatt_mid_series` | Growatt MID / MAC / MAX TL3-X inverter | Modbus RTU |
| `growatt_min_series` | Growatt MIN / TL-X / TL-XH inverter | Modbus RTU |
| `growatt_mod_series` | Growatt MOD TL3-XH inverter | Modbus RTU |
| `growatt_spa_series` | Growatt SPA AC-coupled storage | Modbus RTU |
| `growatt_sph_series` | Growatt SPH single-phase hybrid | Modbus RTU |
| `growatt_ue_series` | Growatt UE grid-tied inverter | Modbus RTU |
| `growatt_v0.14` | Growatt SPF / off-grid inverter v0.14 | Modbus RTU |
| `growatt_wit_series` | Growatt WIT / WIS commercial storage | Modbus RTU |
| `hager_ec_series` | Hager EC series (ECR / ECA) energy meters | Modbus RTU |
| `hdhk_16ch_ac_module` | HDHK 16-channel AC power monitor | Modbus RTU |
| `herholdt_ecs` | Herholdt Controls ECS (partial preview map) | Modbus RTU |
| `herholdt_ecsem` | Herholdt Controls ECSEM,ECSAN,ECSPM (partial preview map) | Modbus RTU |
| `herholdt_m1pro_m3pro` | Herholdt Controls M1PRO,M3PRO (partial preview map) | Modbus RTU |
| `hiking_dds238_1_zn` | Hiking DDS238-1-ZN (partial preview map) | Modbus RTU |
| `hobut_m550_m560` | Hobut M550,M560 (partial preview map) | Modbus RTU |
| `hobut_m553` | Hobut M553 (partial preview map) | Modbus RTU |
| `hobut_m850_dc` | Hobut M850 DC (partial preview map) | Modbus RTU |
| `hobut_m850_lthn` | Hobut M850 LTHN (partial preview map) | Modbus RTU |
| `hobut_m880` | Hobut M880 (partial preview map) | Modbus RTU |
| `honeywell_eem230` | Honeywell EEM230 (partial preview map) | Modbus RTU |
| `huawei_smartlogger` | Huawei SmartLogger (partial preview map) | Modbus RTU |
| `huawei_sun2000` | Huawei SUN2000 inverters | Modbus TCP |
| `hypontech_pv_ongrid_inverter_1_phase` | Hypontech HPS, HPK and HPT on-grid inverters | Modbus RTU |
| `hyxipower_all_in_one_ess` | HYXiPower HYX-H three-phase hybrid inverters | Modbus RTU |
| `i_real_ws0101` | I-Real WS0101 (partial preview map) | Modbus RTU |
| `inepro_inepro_pro380` | Inepro PRO380-Mod three-phase energy meter | Modbus RTU |
| `integra_ci1` | Integra Ci1 (partial preview map) | Modbus RTU |
| `integra_ci3_ri3` | Integra Ci3, Ri3 (partial preview map) | Modbus RTU |
| `iskra_ecs3` | Iskra ECS3 (partial preview map) | Modbus RTU |
| `iskra_mt880` | Iskra MT880,CM-f3e (partial preview map) | Modbus RTU |
| `itho_daalderop` | Itho Daalderop WPU heat pumps (I²C Modbus Module) | Modbus RTU |
| `janitza_b2x` | Janitza B21,B23,B24 (partial preview map) | Modbus RTU |
| `janitza_rmu_301_cbm` | Janitza RMU 301-CBM meter | Modbus RTU |
| `jbd_bms` | JBD / Xiaoxiang / Overkill Solar smart BMS | JBD serial |
| `jk_bms_4g_gps_serial` | JK (Jikong) JK-B / JK-BD / JK-PB BMS, 4G-GPS serial (UART protocol 000) | JK serial |
| `jk_bms_ble` | JK (Jikong) BMS, JK-PB series and other firmware 11 or later | Bluetooth LE |
| `jk_bms_modbus_rtu` | JK (Jikong) JK-PB / JK-B / JK-BD BMS, RS485 (UART protocol 001/013) | Modbus RTU |
| `kamstrup_multical` | Kamstrup Multical (partial preview map) | Modbus RTU |
| `kamstrup_multical_comm_module` | Kamstrup Multical Comm Module (partial preview map) | Modbus RTU |
| `kostal_sunspec` | Kostal PLENTICORE / PIKO IQ SunSpec inverters | Modbus TCP |
| `kraft_flexkraft_dual` | Kraft FlexKraft Dual (partial preview map) | Modbus RTU |
| `kraft_flexkraft_single` | Kraft FlexKraft Single (partial preview map) | Modbus RTU |
| `kstar_blue_series` | KSTAR BluE-S single-phase hybrid inverters | Modbus RTU |
| `larsen_toubro_er300p` | Larsen & Toubro ER300P (partial preview map) | Modbus RTU |
| `larsen_toubro_quasar` | Larsen & Toubro Quasar (partial preview map) | Modbus RTU |
| `larsen_toubro_vega` | Larsen & Toubro Vega (partial preview map) | Modbus RTU |
| `legrand_emdx3` | Legrand EMDX3 multifunction meter 146 69 | Modbus RTU |
| `lifasa_master_control_var` | Lifasa Master Control Var (partial preview map) | Modbus RTU |
| `lifasa_mca_plus_ii` | Lifasa MCA PLUS II (partial preview map) | Modbus RTU |
| `litime_bms` | LiTime, Redodo, ECO-WORTHY T-series and Starry Sea BMS | Bluetooth LE |
| `lovato_rgk800` | Lovato Electric RGK800 (partial preview map) | Modbus RTU |
| `lxp_12k_hybrid` | LuxPower LXP-LB 12K hybrid inverters | Modbus RTU |
| `marstek_venus_c` | Marstek Venus C battery (generation 2 layout, shared with the Venus E v1/v2) | Modbus RTU / TCP |
| `masibus_pm2160_3p3w` | Masibus PM2160-3P3W (partial preview map) | Modbus RTU |
| `masibus_pm2160_3p4w` | Masibus PM2160-3P4W (partial preview map) | Modbus RTU |
| `mastervolt_sunmaster_es4_6` | Mastervolt SunMaster inverters through a CEL-MAR ADA-4040PC3 converter | Modbus RTU |
| `meatrol_me237` | Meatrol ME237 (partial preview map) | Modbus RTU |
| `meatrol_me437` | Meatrol ME437 (partial preview map) | Modbus RTU |
| `mennekes_amtron` | Mennekes AMTRON 4You 300, Compact 2.0s and Start 2.0s wallboxes | Modbus RTU |
| `mennekes_amtron_charge_control` | Mennekes AMTRON Charge Control, Professional and AMEDIO Professional wallboxes (ECU controller) | Modbus TCP |
| `mennekes_amtron_hcc3` | Mennekes AMTRON Xtra and Premium wallboxes (HCC3 controller) | Modbus TCP |
| `metering_dynamics_smarthub` | Metering Dynamics SmartHub (partial preview map) | Modbus RTU |
| `mikro_dpm380` | Mikro DPM380 (partial preview map) | Modbus RTU |
| `mikro_dpm680` | Mikro DPM680 (partial preview map) | Modbus RTU |
| `mikro_pfrlcd` | Mikro PFRLCD (partial preview map) | Modbus RTU |
| `national_meter_series_3000_4000` | National Meter Industries Series 3000, Series 4000 (partial preview map) | Modbus RTU |
| `next_power_victor_nm_re` | Next Power Victor NM RE | Modbus RTU |
| `nibe_f_series_heatpump` | NIBE F-series heat pumps (MODBUS 40) | Modbus RTU |
| `noname_ddm18sd` | Unbranded (DDM18SD) DDM18SD,MMD18SD (core block) | Modbus RTU |
| `northern_design_cube_350_400` | Northern Design Cube 350, Cube 400, Rail 350, Modbus (partial preview map) | Modbus RTU |
| `northern_design_multicube_modbus` | Northern Design MultiCube Modbus (partial preview map) | Modbus RTU |
| `northern_design_pm390` | Northern Design PM390 (partial preview map) | Modbus RTU |
| `nzif_set_4tm` | NZIF SET-4TM (partial preview map) | Modbus RTU |
| `obvius_a90dc_12` | Obvius A90DC-12 (partial preview map) | Modbus RTU |
| `odenberg_halo_sorter` | Odenberg HALO Sorter (partial preview map) | Modbus RTU |
| `ohio_semitronics_wvx_wtx_wmx` | Ohio Semitronics WVx,WTx,WMx (partial preview map) | Modbus RTU |
| `omega_cn7000` | Omega CN7200,CN7500,CN7600,CN7800 (partial preview map) | Modbus RTU |
| `orno_or_we_514_515` | Orno OR-WE-514,OR-WE-515 (partial preview map) | Modbus RTU |
| `outback_mate3s` | OutBack Power MATE3S (partial preview map) | Modbus RTU |
| `owen_brothers_ob115` | Owen Brothers OB115 (partial preview map) | Modbus RTU |
| `owen_brothers_ob418` | Owen Brothers OB418 (partial preview map) | Modbus RTU |
| `owen_brothers_ob737` | Owen Brothers OB737 (partial preview map) | Modbus RTU |
| `pace_bms_v1.3` | PACE BMS RS-485 v1.3 | Modbus RTU |
| `paceex_bms` | PACEEX smart BMS | Bluetooth LE |
| `phoenix_contact_eem_em3xx` | Phoenix Contact EEM-EM3xx,EM325,EM355,EM375,EM327,EM357,EM377 (partial preview map) | Modbus RTU |
| `phoenix_contact_eem_ma` | Phoenix Contact EEM-MA,EEM-MA3xx (partial preview map) | Modbus RTU |
| `pilot_spm33` | Pilot SPM33 three-phase meter | Modbus RTU |
| `power_one_pvi_aurora` | Power-One PVI,Aurora Central (partial preview map) | Modbus RTU |
| `powmr` | PowMr off-grid / hybrid inverters | Modbus RTU |
| `powmr_hvm` | PowMr POW-HVM inverters with the WIFI-VM dongle (RS-232) | Modbus RTU |
| `pylon_can` | Pylon / Pylontech low-voltage CAN bus | CAN bus |
| `pylon_hv_can` | Pylon / Pylontech high-voltage CAN bus v1.17 (Force H / Dyness) | CAN bus |
| `pylon_rs485_v3.3` | Pylon / Pylontech low-voltage RS-485 v3.3 | Pylon serial |
| `raedian_neo` | RAEDIAN NEO AC wallbox | Modbus RTU |
| `remeha_heatpump` | Remeha appliances (GTW-08 gateway) | Modbus RTU |
| `renogy_bms` | Renogy Smart Lithium with a BT-1 / BT-2 module | Bluetooth LE |
| `saci_ahm1` | Saci AHM1 (partial preview map) | Modbus RTU |
| `saci_ang96` | Saci ANG96 (partial preview map) | Modbus RTU |
| `saci_m2dl2` | Saci M2DL2 (partial preview map) | Modbus RTU |
| `saci_tcil2` | Saci TCIL2 (partial preview map) | Modbus RTU |
| `saia_ald1_ale3_awd3` | Saia Burgess (SBC) ALD1, ALE3, AWD3 (core block) | Modbus RTU |
| `satec_powermeters` | SATEC Powermeters (partial preview map) | Modbus RTU |
| `schneider_cm2000` | Schneider Electric CM2000 (partial preview map) | Modbus RTU |
| `schneider_compact_nsxe` | Schneider Electric ComPacT NSX circuit breakers with MicroLogic 5/6/7 trip units | Modbus RTU / TCP |
| `schneider_em4800` | Schneider Electric EM4800 (partial preview map) | Modbus RTU |
| `schneider_em6400` | Schneider Electric EM6400 (partial preview map) | Modbus RTU |
| `schneider_em7290` | Schneider Electric EM7290 (partial preview map) | Modbus RTU |
| `schneider_iem3000` | Schneider Electric iEM3000 (core block) | Modbus RTU |
| `schneider_ion7400` | Schneider Electric ION7400 (partial preview map) | Modbus RTU |
| `schneider_ion7500_ion7550` | Schneider Electric ION7500 / ION7550 (partial preview map) | Modbus RTU |
| `schneider_ion8800` | Schneider Electric ION8800 (partial preview map) | Modbus RTU |
| `schneider_pm200` | Schneider Electric PM200 (partial preview map) | Modbus RTU |
| `schneider_pm210` | Schneider Electric PM210 (partial preview map) | Modbus RTU |
| `schneider_pm5000_pm5100_pm5300` | Schneider Electric PM5000 / PM5100 / PM5300 (core block) | Modbus RTU |
| `schneider_pm5500_pm5560_pm5580` | Schneider Electric PM5500 / PM5560 / PM5580 (core block) | Modbus RTU |
| `schneider_pm5650_pm5760` | Schneider Electric PM5650 / PM5760 (core block) | Modbus RTU |
| `schneider_pm8000` | Schneider Electric PM8000 (partial preview map) | Modbus RTU |
| `schneider_symmetra_px` | Schneider Electric Symmetra PX (partial preview map) | Modbus RTU |
| `schrack_na96` | Schrack NA96 (partial preview map) | Modbus RTU |
| `schuco_whitelabeled` | Schüco SGI string inverters (Kaco standard protocol) | Kaco serial (RS485) |
| `sel_351a` | SEL SEL-351A (partial preview map) | Modbus RTU |
| `sel_710` | SEL SEL-710 (partial preview map) | Modbus RTU |
| `sel_735` | SEL SEL-735 (partial preview map) | Modbus RTU |
| `sel_751a` | SEL SEL-751A (partial preview map) | Modbus RTU |
| `selec_em2m_1p` | Selec EM2M-1P (partial preview map) | Modbus RTU |
| `selec_mfm383a` | Selec MFM383A (partial preview map) | Modbus RTU |
| `seplos_bms_v2` | Seplos V2 BMS | Bluetooth LE |
| `siemens_pac2200` | Siemens SENTRON PAC2200 power monitoring device | Modbus TCP |
| `siemens_pac3200` | Siemens SENTRON PAC3200 power monitoring device | Modbus TCP |
| `siemens_pac3220` | Siemens SENTRON PAC3220 and PAC3120 power monitoring devices | Modbus TCP |
| `siemens_pac4200` | Siemens SENTRON PAC4200 power monitoring device | Modbus TCP |
| `siemens_sem3_series` | Siemens SEM3 Series (partial preview map) | Modbus RTU |
| `siemens_sicam_p` | Siemens SICAM P (partial preview map) | Modbus RTU |
| `sigenergy_hybrid` | Sigenergy SigenStor hybrid / EC individual device data | Modbus TCP |
| `sigenergy_plant` | Sigenergy SigenStor plant-level data (unit 247) | Modbus TCP |
| `sigineer_grid_inverter` | Sigineer Grid Inverter (partial preview map) | Modbus RTU |
| `sigineer_v0.11` | Sigineer solar inverter / charger v0.11 | Modbus RTU |
| `sinexcel_isuna` | Sinexcel Isuna single-phase hybrid inverters (partial community-derived map) | Modbus RTU |
| `sinotimer_dds578` | Sinotimer DDS578 (partial preview map) | Modbus RTU |
| `sma_energy_meter_speedwire` | SMA Energy Meter Speedwire | Speedwire (Ethernet) |
| `sma_modbus_rtu` | SMA Modbus RTU map | Modbus RTU |
| `sma_sunnyboy_tripower` | SMA Sunny Boy / Tripower | Modbus RTU |
| `sma_sunny_home_manager` | SMA Sunny Home Manager | Modbus RTU |
| `sma_sunny_island` | SMA Sunny Island | Modbus RTU |
| `sma_sunny_island_canbus` | SMA Sunny Island external-BMS CAN | CAN bus |
| `sma_sunspec` | SMA Sunny Boy / Tripower / Highpower SunSpec inverters | Modbus TCP |
| `sma_tripower_storage_hybrid` | SMA Tripower Storage Hybrid | Modbus RTU |
| `smartprocess_smartrail_x835` | SmartProcess SMARTRAIL X835 (partial preview map) | Modbus RTU |
| `socomec_atys_am` | Socomec ATyS aM0 automatic transfer switch controller | Modbus RTU |
| `socomec_countis_e03` | Socomec Countis E03 single-phase active energy meter | Modbus RTU |
| `socomec_countis_e04` | Socomec Countis E04 single-phase active energy meter | Modbus RTU |
| `socomec_countis_e13` | Socomec Countis E13 and E14 single-phase active energy meters | Modbus RTU |
| `socomec_countis_e18` | Socomec Countis E18 single-phase active energy meter | Modbus TCP |
| `socomec_countis_e24` | Socomec Countis E23, E24 and E28 three-phase active energy meters | Modbus RTU |
| `socomec_countis_e43` | Socomec Countis E43 and E44 three-phase active energy meters | Modbus TCP |
| `socomec_countis_e50` | Socomec Countis E50, E53, E50R and E53R three-phase active energy meters | Modbus RTU |
| `socomec_countis_e63` | Socomec Countis E63 (partial preview map) | Modbus RTU |
| `socomec_countis_eci2` | Socomec Countis ECi2 pulse and logical input counter | Modbus RTU |
| `socomec_countis_eci3` | Socomec Countis ECI3 (partial preview map) | Modbus RTU |
| `socomec_countis_p04` | Socomec Countis P04 single-phase energy meter | Modbus RTU |
| `socomec_countis_p14` | Socomec Countis P14 single-phase energy meter | Modbus RTU |
| `socomec_countis_p34` | Socomec Countis P34 three-phase energy meter | Modbus RTU |
| `socomec_countis_p44_2qct` | Socomec Countis P44 energy meter, two measurement channels | Modbus RTU |
| `socomec_countis_p44_4qct` | Socomec Countis P44 energy meter, four measurement channels | Modbus RTU |
| `socomec_countis_p_mbus` | Socomec Countis P06, P36 and P46 M-BUS energy meters | M-Bus serial |
| `socomec_diris` | Socomec DIRIS A-10 and A-20 multifunction meters | Modbus RTU |
| `socomec_diris_a100` | Socomec DIRIS A-100 multifunction meter (RJ12 and 333 mV) | Modbus RTU |
| `socomec_diris_a100_sunspec` | Socomec DIRIS A-100 with its SunSpec models (203, 213 and vendor model) | Modbus RTU |
| `socomec_diris_a14` | Socomec DIRIS A14 (MID) multifunction meter | Modbus RTU |
| `socomec_diris_a20` | Socomec DIRIS A-20 multifunction meter | Modbus RTU |
| `socomec_diris_a40` | Socomec DIRIS A-40 and A-41 multifunction meters, firmware 1.7 and later | Modbus RTU |
| `socomec_diris_b10` | Socomec DIRIS B-10 and B-30 multifunction meters | Modbus RTU |
| `socomec_diris_d30_d50_d70` | Socomec DIRIS,D30,D50,D70 (partial preview map) | Modbus RTU |
| `socomec_diris_digiware_s135` | Socomec DIRIS Digiware S-135 multifunction meter | Modbus RTU |
| `socomec_diris_i31` | Socomec DIRIS I31 (partial preview map) | Modbus RTU |
| `socomec_diris_u10` | Socomec DIRIS U10 (partial preview map) | Modbus RTU |
| `socomec_diris_u20` | Socomec DIRIS U20 (partial preview map) | Modbus RTU |
| `socomec_diris_u30` | Socomec DIRIS U30 (partial preview map) | Modbus RTU |
| `socomec_masterys` | Socomec Masterys (partial preview map) | Modbus RTU |
| `socomec_multis_l20_multis_l40` | Socomec Multis L20, Multis L40 (partial preview map) | Modbus RTU |
| `socomec_netys_pr_netys_rt_itys` | Socomec NETYS PR,NETYS RT,ITYS (partial preview map) | Modbus RTU |
| `sofar_g3` | Sofar G3 / HYD 5-20KTL three-phase hybrid | Modbus RTU |
| `sofar_hyd3000` | Sofar HYD 3000-6000 ES | Modbus RTU |
| `sok_sk48v100_pace_bms` | SOK SK48V100 / PACE BMS | Modbus RTU |
| `solaredge_sunspec` | SolarEdge SunSpec inverters | Modbus TCP |
| `solark_hybrid` | Sol-Ark hybrid inverter | Modbus RTU |
| `solark_v1.1` | Sol-Ark Modbus v1.1 | Modbus RTU |
| `solarmax` | SolarMax SMT string inverters and SP series | Modbus TCP |
| `solarmax_maxcomm` | SolarMax S, P and MT series inverters (MaxComm text protocol) | MaxComm serial / TCP |
| `solarwatt_vision_one` | Solarwatt Inverter vision one (FoxESS H3-Smart registers) | Modbus RTU / TCP |
| `solax_hybrid_g4` | SolaX X1/X3 Hybrid G4-style inverters | Modbus TCP |
| `solinteg_integ_mht_25_50_k` | Solinteg INTEG MHT 25-50K inverters | Modbus RTU |
| `solis_hybrid` | Solis / Ginlong hybrid inverters | Modbus TCP |
| `solis_string` | Solis / Ginlong string inverters | Modbus TCP |
| `solplanet_asw_lt_125kw` | Solplanet (AISWEI) ASW 110-125K-LT string inverters | Modbus RTU |
| `srne_2021_v1.96` | SRNE energy-storage inverter v1.96 | Modbus RTU |
| `srne_v1.7` | SRNE energy-storage inverter v1.7 | Modbus RTU |
| `srne_v3.9` | SRNE controller / inverter v3.9 | Modbus RTU |
| `sungrow_hybrid` | Sungrow SH / RS / RT hybrid inverters | Modbus TCP |
| `sungrow_sg` | Sungrow SG-series string inverters | Modbus TCP |
| `sunmart` | Sunmart off-grid inverters (same map as `powmr`) | Modbus RTU |
| `sunwaytech_inverters` | Sunways STH 4-12KTL-HT three-phase and WTS single-phase hybrid inverters | Modbus RTU |
| `teltocharge` | Teltonika TeltoCharge EVC2 EV chargers | Modbus RTU / TCP |
| `tense_tpm_05` | Tense TPM 05 (partial preview map) | Modbus RTU |
| `trinity_em9400` | Trinity EM9400 (partial preview map) | Modbus RTU |
| `trinity_goblin` | Trinity Goblin (partial preview map) | Modbus RTU |
| `trinity_infinity` | Trinity Infinity (partial preview map) | Modbus RTU |
| `trinity_nf29` | Trinity NF29 (partial preview map) | Modbus RTU |
| `trinity_powerpro` | Trinity PowerPro (partial preview map) | Modbus RTU |
| `trinity_xpert` | Trinity Xpert (partial preview map) | Modbus RTU |
| `tyco_integra_1630` | Tyco Electronics Integra 1630 (core block) | Modbus RTU |
| `vacon_solar_8000_solar_inverter` | Vacon 8000 Solar NXV0010 to NXV1200 solar inverters | Modbus RTU / TCP |
| `veris_e23` | Veris E23 (partial preview map) | Modbus RTU |
| `veris_e34` | Veris E34 (partial preview map) | Modbus RTU |
| `veris_e50` | Veris E50 (partial preview map) | Modbus RTU |
| `veris_e51` | Veris E51 (partial preview map) | Modbus RTU |
| `veris_h8035_h8036` | Veris H8035,H8036 (partial preview map) | Modbus RTU |
| `victron_bmv_battery_monitor` | Victron BMV battery monitor | Modbus RTU |
| `victron_gx_generic_canbus` | CAN-bus BMS batteries (Victron GX, SMA, Pylontech V1.3 frame set) | CAN bus |
| `victron_gx_v3.3` | Victron GX v3.3 | Modbus RTU |
| `victron_mk3usb_vebus` | Victron MK3-USB VE.Bus (Multi, Quattro, Phoenix inverter) | Serial (`serial_vebus`, MK2 protocol; read-only unless writes are enabled) |
| `victron_multiplus_quattro` | Victron MultiPlus / Quattro | Modbus RTU |
| `victron_phoenix_inverter` | Victron Phoenix inverter | Modbus RTU |
| `victron_smartsolar_mppt` | Victron SmartSolar MPPT | Modbus RTU |
| `victron_vedirect_serial` | Victron VE.Direct serial devices | VE.Direct serial |
| `victron_venus_gx_system` | Victron Venus GX system | Modbus RTU |
| `voltronic_bms_2020_03_25` | Voltronic BMS 2020-03-25 | Modbus RTU |
| `voltronic_bms_v1.1` | Voltronic BMS v1.1 | Modbus RTU |
| `weidmueller_energy_meter_610` | Weidmüller Energy Meter 610 | Modbus RTU |
| `ytl_5300` | YTL 5300 (partial preview map) | Modbus RTU |
| `ytl_dds353h_5281_5282_5283` | YTL DDS353H,5281,5282,5283 (partial preview map) | Modbus RTU |
| `zetara_bms_slpo` | Zetara 48V (15S/16S) battery modules (SLPO BMS) | Modbus RTU |
| `zetara_inspiration` | Zetara Inspiration-T hybrid inverter (AlphaESS Smile layout) | Modbus RTU / TCP |
| `ziegler_delta_energy` | Ziegler Delta Energy (core block) | Modbus RTU |

For device-specific wiring and installation instructions, see [`documentation/devices/`](../devices/).

To build a protocol for a new device, use the **Analyze** page in the web UI to read registers live from a connected device and build the map interactively.
