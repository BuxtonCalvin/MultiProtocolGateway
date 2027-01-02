# Multi Protocol Gateway

**Multi Protocol Gateway (MPG)** reads live data from solar inverters, battery management systems (BMS), energy meters, and other Modbus/CAN-speaking hardware. MPG then fans that data out to your choice of bridges: MQTT, InfluxDB, TimescaleDB, Prometheus, and JSON — all managed through a built-in web UI; no config-file editing required. MPG allows you to read data from concurrent hardware devices and protocols, and then push the data to one, or more software bridges. If you have a device that speaks Modbus RTU/TCP, CAN bus, or one of the supported proprietary serial protocols and you want its data in Home Assistant, Grafana, Prometheus, or a time-series database, this app should work for you.

[![Python 3.11](https://github.com/BuxtonCalvin/MultiProtocolGateway/actions/workflows/python-3.11.yml/badge.svg)](https://github.com/BuxtonCalvin/MultiProtocolGateway/actions/workflows/python-3.11.yml) ➔ [![Python 3.15](https://github.com/BuxtonCalvin/MultiProtocolGateway/actions/workflows/python-3.15.yml/badge.svg)](https://github.com/BuxtonCalvin/MultiProtocolGateway/actions/workflows/python-3.15.yml)
[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![Ruff](https://img.shields.io/badge/Linter-Ruff-brightgreen?style=flat-square)](https://github.com/charliermarsh/ruff)
[![CodeQL Status](https://github.com/BuxtonCalvin/MultiProtocolGateway/actions/workflows/codeql.yml/badge.svg)](https://github.com/BuxtonCalvin/MultiProtocolGateway/actions/workflows/codeql.yml)
[![Docker Pulls](https://img.shields.io/docker/pulls/buxtoncalvin/multiprotocolgateway?style=flat-square&logo=docker)](https://hub.docker.com/r/buxtoncalvin/multiprotocolgateway)
[![Pulls This Month](tools/monthly-pulls-badge.svg)](https://hub.docker.com/r/buxtoncalvin/multiprotocolgateway)
[![Docker Image Size](https://img.shields.io/docker/image-size/buxtoncalvin/multiprotocolgateway/latest?style=flat-square&logo=docker)](https://hub.docker.com/r/buxtoncalvin/multiprotocolgateway)

---

## Quick Start

**Recommended:** install via Docker Compose — it brings up MPG alongside whichever bridges (MQTT, InfluxDB, TimescaleDB, Grafana, etc.) you actually want. See [Full Docker Compose Stack](#full-docker-compose-stack) for the complete stack, or the minimal single-container version below.

``` ini
docker pull buxtoncalvin/multiprotocolgateway           # latest
# docker pull buxtoncalvin/multiprotocolgateway:1.0.0   # a specific release
docker run \
  -v $(pwd)/config.cfg:/app/config/config.cfg \
  -p 1717:1717 \
  buxtoncalvin/multiprotocolgateway
```

Then open **`http://localhost:1717`** and configure everything from the web UI — no manual file editing needed.

### Try It With or Without Hardware

**Prerequisites:** Python 3.11+, and (for real hardware) a device connected via USB serial adapter, RS-485 adapter, or network.

[![Hardware](documentation/assets/waveshare_mpg_eg4.png)](documentation/assets/waveshare_mpg_eg4.png)

### Determining Your Optimal Read Mode for the Hardware Connection

Before finalizing your initial config.txt device configurations, you must select an efficient strategy for your scrapers. How your devices connect to the Multi Protocol Gateway physically dictates how data must be scheduled to prevent serial bus collisions, timeouts, or data corruption.  The read style accessed through the *General Settings* page:

[![Read Mode](classes/WebServer/static/screenshots/general_settings.png)](classes/WebServer/static/screenshots/general_settings.png)

Follow the decision tree below to evaluate your communication infrastructure (whether using direct serial lines, multi-drop RS-485 networks, or dedicated Ethernet/IP topologies). It will guide you to your optimal `read_mode` setting:

- **`interleaved`**: Ideal if you have a mix of fast-responding (inverters on their own connection) and notoriously slow or high-latency hardware (multiple batteries on a single serial bus).
- **`sequential`**: The default fallback for shared serial networks or TCP-to-RTU bridges (like Waveshare units) where multiple slave IDs share a single downstream RS-485 line and must be polled one at a time.
- **`concurrent`**: The fastest option, reserved exclusively for setups where every single device communicates over completely independent, dedicated TCP/IP connections (unique IPs or separate ports) and can be polled simultaneously.

<details>
<summary>🔍 Click to expand Read Mode Decision Tree Diagram</summary>

```mermaid
flowchart TD
    START{{"Choosing read_mode<br/>for your transports"}}
    
    Q1{"Do scrapers share a physical bus?<br/><i>(Includes multiple Slave IDs sharing<br/>one TCP-to-RTU Gateway IP)</i>"}
    
    Q2{"Are all devices on separate<br/>TCP/IP connections?<br/><i>(Unique IPs or unique ports)</i>"}
    
    Q3{"On the shared bus, are some<br/>devices much slower to<br/>respond than others?"}

    SEQ["⚙️ sequential (default)<br/><br/>Poll transports one-by-one<br/>with sequential_delay between<br/>each. Simplest, safest for<br/>any shared bus/gateway setup."]
    
    CONC["⚡ concurrent<br/><br/>Fully parallel ThreadPoolExecutor.<br/>Correct only when nothing is<br/>physically shared — separate<br/>IPs/serial ports."]
    
    INTER["🔀 interleaved<br/><br/>Round-robin one register block<br/>at a time per transport. Parallel<br/>threads for I/O but a shared<br/>bus_lock serializes actual bus<br/>access. Prevents a slow device<br/>from starving fast ones."]

    START --> Q1
    Q1 -- "Yes" --> Q3
    Q1 -- "No" --> Q2

    Q2 -- "Yes" --> CONC
    Q2 -- "No / unsure" --> SEQ

    Q3 -- "Yes — mixed fast/slow hardware" --> INTER
    Q3 -- "No — uniform response times" --> SEQ

    style SEQ fill:#dbeafe,stroke:#2563eb,stroke-width:2px
    style CONC fill:#dcfce7,stroke:#16a34a,stroke-width:2px
    style INTER fill:#fef3c7,stroke:#d97706,stroke-width:2px
```

</details>

MPG includes simulators so you can evaluate the full scrape → decode → bridge pipeline before you have a device wired up:

- `tools/modbus_server_sim.py` — a simulated Modbus TCP server MPG can scrape from
- `tools/canbus_server_sim.py` — a virtual CAN bus (`vcan0`) for CAN-based protocols

Point a `modbus_tcp` scraper at the simulator's address/port instead of real hardware, and everything else — the web UI, bridges, Grafana dashboards — works exactly as it would against a physical device.

### Installing From Source (No Docker)

``` ini
git clone https://github.com/BuxtonCalvin/MultiProtocolGateway.git
cd MultiProtocolGateway
pip install -r requirements.txt
cp config.example.cfg config.cfg   # optional — or skip and configure entirely from the web UI
python3 -u protocol_gateway.py
# or the short alias: python3 mpg.py
```

The web UI is available at **`http://localhost:1717`** as soon as the gateway starts. It does not wait for devices: the transports connect one after another on the gateway's own thread, bridges first, then each scraper on its own thread (scrapers that share one physical bus connect one after another on a shared thread), so a device that is switched off or unreachable never delays the web UI, the bridges or the first read of a device on another bus.

[Docker Hub Repository](https://hub.docker.com/r/buxtoncalvin/multiprotocolgateway)

---

## Table of Contents

- [Feature Overview](#feature-overview)
- [Web Administration UI](#web-administration-ui)
- [Supported Protocols & Hardware Devices](#supported-protocols--hardware-devices)
- [Community Help Wanted: Stub Protocols](#community-help-wanted-stub-protocols)
- [Transport Architecture](#transport-architecture)
- [Full Docker Compose Stack](#full-docker-compose-stack)
- [Installation as a System Service](#installation-as-a-system-service)
- [Home Assistant Integration](#home-assistant-integration)
- [Grafana Sample](#grafana-sample)
- [Protocol Maps & Register Configuration](#protocol-maps--register-configuration)
- [Variable Filtering](#variable-filtering)
- [Configuration Reference](#configuration-reference)
- [Additional Tools](#additional-tools)
- [Contributing, Credits & Donations](#contributing-credits--donations)

---

## Feature Overview

| Capability | Details |
| ------------------------------- | ------------------------------------------------------------------------------------------------------- |
| **Input transports** (scrapers) | Modbus RTU, Modbus TCP, Modbus TLS, Modbus UDP, CAN bus, PACE BMS serial, Pylon serial, EG4 LL-S RS-485, Enphase REST (local HTTPS API) |
| **Mitsubishi Electric** | 9900A UPS (`mitsubishi_9900a`, Modbus TCP); not hardware tested | **[`View Mitsubishi`](documentation/devices/Mitsubishi.md)** |
| **Output transports** (bridges) | MQTT, Timescale DB (PostgreSQL hypertable), InfluxDB, InfluxDB3, Prometheus, JSON file |
| **Web UI** | Full browser-based configuration and live management on port **1717** |
| **Protocol library** | 88 manufacturers with register maps; 23 more with device metadata stubbed in and 171 with previews |
| **Config management** | SQLite staging database; changes are previewed and committed — no raw file editing required. |
| **Python versions** | 3.11 – 3.15 |
| **Deployment** | Script, systemd service, Docker container, Home Assistant add-on |

---

## Web Administration UI

MPG ships with a **FastAPI + Jinja2 web server** on port **1717**. The server is not a simple settings editor — it is the primary interface for managing the entire gateway lifecycle.

[WebUI Architecture](documentation/architecture/mermaid-diagrams.md#sequence-diagram--web-ui-configuration-commit)

### Dashboard — Device Overview

The index page lists every configured **scraper** (input device) and **bridge** (output transport) in a single panel. Each entry shows its transport class, connection host/port, and real-time connection status. From here you can navigate directly into any device's settings or protocol editor.

### Scraper Settings Pane

On the left side of the page, each created device (scraper) gets a dedicated settings pane with a four-column table:

- **(A)ctive** — toggle a checkbox setting in or out of the generated `config.cfg`
- **Key** — the setting key name.
- **Value** — the value that will be written on the next commit; highlighted amber when it differs from the on-disk value
- **Default** — the fallback value from the transport module, shown for reference

[![Scrapers](classes/WebServer/static/screenshots/device__scraper_read_generic.png)](classes/WebServer/static/screenshots/device__scraper_read_generic.png)

Changes are submitted via HTMX PATCH calls and buffered in a SQLite staging database. Nothing touches `config.cfg` until you explicitly commit.

There is an integrated help screen for each key listed in the left hand pane. Click on the default value to show help for that key.

[![Devices](classes/WebServer/static/screenshots/device__device_help.png)](classes/WebServer/static/screenshots/device__device_help.png)

### Config Safety: Backups, Rollback & Auto-Reload

Every commit to `config.cfg` is automatically versioned. If a change causes a problem, you can roll back to any previous version from the web UI without hand-editing anything.

A file watcher also monitors `config.cfg` and the `protocols/` directory for changes made outside the web UI (e.g. editing files directly over SSH). When it detects a change, MPG automatically rescans and reloads — the dashboard shows a live reload-status banner while this happens, so you always know the running configuration matches what's on disk.

See the [Staging / Commit Workflow diagram](documentation/architecture/mermaid-diagrams.md#7-state-diagram--staging--commit-workflow-web-ui) for the full state machine, including the rollback and file-watcher-resync paths.

After a `docker pull` that brings modified protocol CSV files, the staging database (which lives in a persistent volume) is brought back in line automatically on the first scan: register rows for addresses the new CSV no longer defines are removed, and any uncommitted protocol edits or device selections are carried over to the same variable where it can be matched. Nothing needs to be deleted by hand. Committing a protocol edit in the editor patches only the edited rows of the CSV, so the `#` comment rows that document a map, its blank lines and column order are kept. The details are in [the architecture notes](documentation/architecture/mermaid-diagrams.md#4-entity-relationship-er-diagram).

### Create Scraper

The Create Scraper wizard walks you through creating a scraper device from scratch.

[![Create Scraper](classes/WebServer/static/screenshots/create_scraper.png)](classes/WebServer/static/screenshots/create_scraper.png)

New to MPG? [**Analyze.md**](documentation/usage/Analyze.md) is a beginner-friendly, start-to-finish walkthrough of Create Protocol → Create Scraper → Analyze, written for readers with no prior MPG experience. For the technical step-by-step of what happens under the hood when you save a new device (including the config.cfg write and the reload-on-restart behavior), see the [Device Creation Wizard diagram](documentation/architecture/mermaid-diagrams.md#17-flowchart--device-creation-wizard).

### Protocol Editor

The protocol editor provides a full in-browser spreadsheet-style view of the register map CSV for any protocol. You can:

- Add, edit, or remove register rows inline
- Switch between the **input** (read) and **holding** (read/write) register maps
- View a real-time diff of staged versus on-disk rows before committing
- Manage orphaned rows (registers present in the DB but no longer in the CSV)
- Import and export register maps as CSV or JSON
- Set the optional Home Assistant **class**, **state** and **category** of each register from dropdowns (blank = inferred from the unit)

[![Protocols](classes/WebServer/static/screenshots/protocol_edit.png)](classes/WebServer/static/screenshots/protocol_edit.png)

You can also edit the protocol json file. This file provides default configurations (which can be over-ridden in the config.cfg) and code lookup descriptions which will then populate your output data.

[![Protocol JSON](classes/WebServer/static/screenshots/protocol_json.png)](classes/WebServer/static/screenshots/protocol_json.png)

All edits go through a structured diff engine — the UI shows exactly which rows will be added, modified, or removed before anything is written.

### Create Protocol

The create protocol wizard walks you through creating a hardware protocol from scratch.

[![Create Protocol](classes/WebServer/static/screenshots/create_protocol.png)](classes/WebServer/static/screenshots/create_protocol.png)

This is typically the first step for undocumented hardware — see [Analyze.md](documentation/usage/Analyze.md) for the full walkthrough, and the [Protocol Map Directory Structure diagram](documentation/architecture/mermaid-diagrams.md#16-mindmap--protocol-map-directory-structure) for how the resulting JSON descriptor and register-map CSVs are laid out on disk.

Protocols whose register layout depends on the attached equipment (SunSpec) can use [dynamic register discovery](documentation/architecture/dynamic_register_discovery.md): the protocol JSON names a discovery provider and the CSV describes registers relative to the anchors it reports. Static protocols are unaffected.

### Live Device Analysis

The **Analyze** page is the tool for working with new or undocumented hardware — including any of the 30 [stub protocols](#community-help-wanted-stub-protocols) that don't have a register map yet (24 from the 23 stub-only manufacturers, and 6 extra models from manufacturers that have maps). For a plain-language, no-prior-experience walkthrough of this whole workflow, see [**Analyze.md**](documentation/usage/Analyze.md).

Select a physical device from the scraper page. Then in the analysis page, select one or more reference protocol maps, then click **Run Analysis**. MPG then:

1. Runs a quick probe against all four register categories (Input, Holding, Coil, Discrete), sampling a handful of addresses spread across the full address space to determine which categories the device actually responds to — this works even for a brand-new protocol that's nothing but an empty JSON stub, and doesn't depend on which "Send Holding/Input/Coil/Discrete" boxes were checked when the device was created
2. Performs a full live Modbus scan of every category that probed as supported
3. Compares the live scan against every selected protocol map
4. Scores each protocol map by accuracy — how many documented registers actually appear in the scan within value ranges set in the protocol
5. Produces per-protocol **Add** and **Remove** action lists, flagging registers that are present in the scan but absent from the default protocol map (candidates to add) and registers in the map that were not found on the device (candidates to remove)

[![Analysis](classes/WebServer/static/screenshots/analysis.png)](classes/WebServer/static/screenshots/analysis.png)

If a category shows no response during the probe, it's reported to you as skipped (with a reason) rather than silently ignored — a **Scan Checked Anyway** control lets you force a full scan of any skipped category if you believe the probe missed it.

Each suggested change can be individually toggled into or out of the commit queue. When you click **Commit**, MPG writes only the selected changes back to the protocol CSV files and rescans the web database — no manual CSV editing required. If the device's protocol has no register map yet at all — the stub case — committing an **Add** action creates the register-map CSV from scratch using the standard column layout, so building out a brand-new protocol from a live scan works the same way as refining an existing one.

Analysis results stream back to the browser in real time via **Server-Sent Events (SSE)**, so you see scan progress line by line as registers are polled.

For the full technical breakdown of this workflow — the probe algorithm, the SSE progress plumbing, and exactly what gets written on commit — see the [Live Protocol Analysis Workflow diagram](documentation/architecture/mermaid-diagrams.md#12-flowchart--live-protocol-analysis-workflow).

### Global & Logging Settings

Separate pages manage gateway-wide settings: Read mode and dynamic configuration enable, logging configuration (log level per transport, log rotation), messages. These top level pages write through the same staging/commit pipeline as device settings.

[![Read Mode/ Dynamic Configuration](classes/WebServer/static/screenshots/general_settings.png)](classes/WebServer/static/screenshots/general_settings.png)

[![Logging](classes/WebServer/static/screenshots/logging-settings.png)](classes/WebServer/static/screenshots/logging-settings.png)

[![Messages](classes/WebServer/static/screenshots/messages.png)](classes/WebServer/static/screenshots/messages.png)

### Changelog

**Global Settings → Changelog** shows the installed version and the release history as a collapsible outline (major series → release → section → entry), with each entry's pull request number, author and commit linked to GitHub. On a build that is ahead of the last release it also has an **Unreleased** card listing the changes made since and the version they will get. Versions and notes are driven by git: commit messages (and squash-merged pull request titles) start with a keyword such as `feat:`, `fix:`, `patch:` or `chore:`, which decides the release-notes section and the `MAJOR.MINOR.PATCH` bump. See [`releasing.md`](documentation/usage/releasing.md) for the keywords, your commit-to-release routine in VS Code, how pull requests from other people fit in, and the Release workflow.

### Log Viewer

A dedicated page streams the live gateway log to the browser, making it easy to watch register reads, MQTT publishes, and error traces without SSH access.

[![Log Viewer](classes/WebServer/static/screenshots/view_log.png)](classes/WebServer/static/screenshots/view_log.png)

### Transport Library

A reference page listing all available transport classes — scraper types (Modbus variants, CAN bus, serial) and bridge types (MQTT, TimescaleDB, InfluxDB, InfluxDB3, Prometheus, JSON) — with their configurable parameters.

[![Transport Library](classes/WebServer/static/screenshots/transport_library.png)](classes/WebServer/static/screenshots/transport_library.png)

### Settings

A reference page listing all available settings with their definitions. You can also access these descriptions from the Scraper and Bridge pages by clicking on the default value, located in the panel on the left side of the screen.

[![Settings](classes/WebServer/static/screenshots/transport_settings_trunc.png)](classes/WebServer/static/screenshots/transport_settings_trunc.png)

### Bridges

Bridges receive data from scrapers and write it somewhere. They are passive — they do not poll.

[![Bridges](classes/WebServer/static/screenshots/device__bridge_timescaledb.png)](classes/WebServer/static/screenshots/device__bridge_timescaledb.png)

Here are overviews of two database bridges:

- InfluxDB 1.X and 3.x versions [![InfluxDB](https://img.shields.io/badge/influxdb-22ADF6?logo=influxdb&logoColor=fff)](https://influxdata.com)

  - Full Readme (transport, advanced features, metrics edit, timeshift data, troubleshooting) [influxdb](documentation/bridges/InfluxDB/influxdb.md)
  - InfluxDB3 Special setup [influxDB3](documentation/bridges/InfluxDB/InfluxDB3.md)

- TimeScale DB [![Timescale DB](https://img.shields.io/badge/postgres-%2331648C.svg?logo=postgresql&logoColor=white)](https://timescale.com)

  - Readme [`Timescale DB`](documentation/bridges/TimeScaleDB/timescaledb.md)
  - Mermaid schema [Timescale DB Architecture](documentation/architecture/mermaid-diagrams.md#timescaledb-telemetry-schema-created-by-timescaledb-bridge)

Here are the overviews of the MQTT, Prometheus and JSON bridges:

- MQTT [![Mosquitto](https://img.shields.io/badge/Eclipse-FE7A16?logo=Eclipse&logoColor=white)](https://mosquitto.org) — Readme: [`MQTT`](documentation/bridges/MQTT/MQTT_bridge.md)
- Prometheus [![Prometheus](https://img.shields.io/badge/Prometheus-E6522C?style=for-the-badge&logo=prometheus&logoColor=white)](https://prometheus.io/) — Readme: [`Prometheus`](documentation/bridges/Prometheus/prometheus.md)
- JSON — Readme: [`JSON`](documentation/bridges/JSON/json_out_example.md)

---

## Supported Protocols & Hardware Devices

MPG ships with pre-built, tested protocol maps for the following manufacturers. Each protocol map is a range of CSV files (typically input and holding register maps but can also be coil or discrete register maps) plus a JSON descriptor:

| Manufacturer | Models / Protocols | Link |
| --- | --- | --- |
| **ABB** | B21 / B23 / B24 Energy Meter (`abb_b21` via Modbus ), B23 / B24 three-phase (`abb_b23` via Modbus RTU); also, not hardware tested: A41 / A42 (`abb_a41_a42`), M4M (`abb_m4m`) | **[`View ABB`](documentation/devices/ABB.md)** |
| **ABB / FIMER** | TRIO-5.8/8.5 (`abb_fimer_trio_5_8_8_5`), TRIO-20.0/27.6 (`abb_fimer_trio_20_27`), TRIO-50.0/60.0 (`abb_fimer_trio_50_60`), TRIO-TM-50/60 (`abb_fimer_trio_tm_50_60`), legacy SunSpec (`abb_fimer_sunspec`), REACT2 SunSpec (`abb_fimer_react2_sunspec`), VSN300 SunSpec (`abb_fimer_vsn300_sunspec`), all via Modbus | **[`View ABB / FIMER`](documentation/devices/ABB_Fimer.md)** |
| **Accuenergy** | Acuvim II / IIR / IIE / IIW power meters (`accuenergy_acuvim` via Modbus RTU) | **[`View Accuenergy`](documentation/devices/Accuenergy.md)** |
| **Acrel** | DTSD1352-C three-phase DIN-rail energy meter (`acrel_dtsd1352_c` via Modbus RTU); also, not hardware tested: ACR10R (`acrel_acr10r`), ADL100 (`acrel_adl100`), ADL300 (`acrel_adl300`, partial), PZ300 (`acrel_pz300`), PZ72-E3,P80-E3,PZ96-E3 (`acrel_pz72_e3_p80_e3_pz96_e3`), PZ80 single phase (`acrel_pz80`) | **[`View Acrel`](documentation/devices/Acrel.md)** |
| **Afore** | AF-SL single-phase hybrid inverters (`afore_af_sl_hybrid`) and BNT string inverters, two-MPPT layout (`afore_bnt_t4`), both via Modbus RTU | **[`View Afore`](documentation/devices/Afore.md)** |
| **Algodue** | UPM209 three-phase network analyzer (`algodue_upm209` via Modbus RTU) | **[`View Algodue`](documentation/devices/Algodue.md)** |
| **Allen-Bradley** | PowerMonitor 3000 (`allen_bradley_powermonitor_3000`, partial), via Modbus RTU; not hardware tested | **[`View Allen-Bradley`](documentation/devices/Allen_Bradley.md)** |
| **AlphaESS** | SMILE household hybrid inverters and batteries (`alphaess_smile_series` via Modbus RTU / TCP) | **[`View AlphaESS`](documentation/devices/AlphaESS.md)** |
| **Anexo** | EMH LZQJ-XC / DMTZ-XC meters with the Interface Module XC Modbus (`anexo_energy_meter` via Modbus RTU) | **[`View Anexo`](documentation/devices/Anexo.md)** |
| **ANT** | ANT BMS over Bluetooth Low Energy (`ant_bms` via ANT Bluetooth) | **[`View ANT`](documentation/devices/ANT.md)**, **[`View Bluetooth batteries`](documentation/devices/Bluetooth.md)** |
| **APsystems** | APsystems ECU SunSpec gateway (`apsystems_ecu_sunspec` via Modbus ) | **[`View APsystems`](documentation/devices/APsystems.md)** |
| **A-Tronix** | AX / AX Plus (rebranded FoxESS H3 Smart, use `foxess_h1_lan`), AX2 Gen3 Solinteg-layout map (`a_tronix` via Modbus ) | **[`View A-Tronix`](documentation/devices/A_Tronix.md)** |
| **Autel** | MaxiCharger AC Wallbox / Elite, AC Ultra and AC Single Charger (`autel_maxicharger` via Modbus TCP), DC chargers (`autel_maxicharger_dc` via Modbus TCP) | **[`View Autel`](documentation/devices/Autel.md)** |
| **Baker Hughes** | SureSens SDA (`baker_hughes_suresens_sda`), via Modbus RTU; not hardware tested | **[`View Baker Hughes`](documentation/devices/Baker_Hughes.md)** |
| **BMR** | PLA33RX and PLA33RX E DL network analyzers (`bmr_pla33` via Modbus RTU) | **[`View BMR`](documentation/devices/BMR.md)** |
| **Bytronic** | By4100 (`bytronic_by4100`), By6150 (`bytronic_by6150`), By8700 (`bytronic_by8700`), via Modbus RTU; not hardware tested | **[`View Bytronic`](documentation/devices/Bytronic.md)** |
| **Carlo Gavazzi** | EM330 / EM340 / ET330 / ET340 (`carlo_em300_et300`) and EM24-DIN (`carlo_em24_din`) via Modbus RTU; EM530/EM540 (`carlo_em530_em540`), EM111/ET112 (`carlo_em111_et112`) via Modbus RTU and EM24 E1 (`carlo_em24_e1`) via Modbus TCP | **[`View Carlo Gavazzi`](documentation/devices/CarloGavazzi.md)** |
| **Cewe** | CDM (`cewe_cdm`), Prometer (`cewe_prometer`), Prometer 100 (`cewe_prometer_100`), via Modbus RTU; not hardware tested | **[`View Cewe`](documentation/devices/Cewe.md)** |
| **Chint** | DDSU666 and DDSU666-CT single-phase meters (`chint_ddsu666` via Modbus RTU); also, not hardware tested: CPS (`chint_cps`), DDSU666-H (`chint_ddsu666_h`), DSU666,DTSU666 (`chint_dtsu666`) | **[`View Chint`](documentation/devices/Chint.md)** |
| **Chisage** | Jup hybrid inverter (`chisage_jup` via Modbus RTU) | **[`View Chisage`](documentation/devices/Chisage.md)** |
| **Continental Control Systems** | WattNode (`continental_control_systems_wattnode`), via Modbus RTU; not hardware tested | **[`View Continental Control Systems`](documentation/devices/Continental_Control_Systems.md)** |
| **Daly** | Daly smart BMS over Bluetooth Low Energy (`daly_bms_d2`, `daly_bms_x81` via Daly Bluetooth), or via a Wi-Fi / Ethernet serial server with `serial_network_daly` | **[`View Daly`](documentation/devices/Daly.md)**, **[`View Bluetooth batteries`](documentation/devices/Bluetooth.md)**, **[`View Wi-Fi and Ethernet batteries`](documentation/devices/Network.md)** |
| **Danfoss** | TripleLynx TLX, TLX Pro and TLX Pro+ (`danfoss_tlx`, which FLX inverters also use), SLX (`danfoss_slx`) and UniLynx ULX (`danfoss_ulx`) solar inverters via the `serial_comlynx` transport (RS485, with a network scan to find the node) or, for TLX Pro, FLX and SLX, the `serial_network_etherlynx` transport (Ethernet, EtherLynx); ComLynx, not Modbus | **[`View Danfoss`](documentation/devices/Danfoss.md)** |
| **Delab** | PQM (`delab_pqm`), via Modbus RTU; not hardware tested | **[`View Delab`](documentation/devices/Delab.md)** |
| **Delta** | RPI M6 to M50A and H3 to H5A solar inverters (`delta_rpi_m_series`, `delta_rpi_h_series`, `delta_rpi_gen2` via the new `serial_delta` transport; Delta's own protocol, not Modbus; `delta_rpi_sunspec` for inverters switched to SunSpec, via Modbus RTU); also, not hardware tested: DPM 520 (`delta_dpm_520`), DPM 530 (`delta_dpm_530`) | **[`View Delta`](documentation/devices/Delta.md)** |
| **DENT Instruments** | PowerScout 3037 (`dent_powerscout_3037`), PowerScout 3 / 18 (`dent_powerscout_3_8_viewpoint`), via Modbus RTU; not hardware tested | **[`View DENT Instruments`](documentation/devices/Dent.md)** |
| **Deye Sunsynk** | Single-Phase Hybrid Core Map (`deye_sunsynk` via Modbus), Single-Phase Hybrid Full Map (`deye_sunsynk_hybrid` via Modbus), Three-Phase LV Hybrid (`deye_sunsynk_3ph_lv` via Modbus), Three-Phase HV Hybrid (`deye_sunsynk_3ph_hv` via Modbus), Hybrid Microinverter / ESS (`deye_sunsynk_micro_ess` via Modbus) | **[`View Deye Sunsynk`](documentation/devices/Deye_Sunsynk.md)** |
| **Dornscheidt** | PRO380 Modbus three-phase energy meters, KDK3D-100AM43 / KDK3D-06AM43 (`dornscheidt_pro380` via Modbus RTU) | **[`View Dornscheidt`](documentation/devices/Dornscheidt.md)** |
| **Eastron** | SDM120M Energy Meter (`eastron_eastron_sdm120m` via Modbus ) | **[`View Eastron`](documentation/devices/Eastron.md)** |
| **EASUN / ISolar** | ISolar SMG II and EASUN SMG II inverters and compatible white-label units (`easun_smg_ii` via Modbus RTU over RS-232) | **[`View EASUN / ISolar`](documentation/devices/Easun.md)** |
| **Eaton** | 93PM (`eaton_93pm`), BladeUPS (`eaton_bladeups`), EM19 M (`eaton_em19_m`), EM20 (`eaton_em20`), EM22-DIN (`eaton_em22_din`), IQ100 Series / IQ130 / IQ140 / IQ150 (`eaton_iq100`), IQ250, IQ260 (`eaton_iq250_iq260`), IQ DP 4000 (`eaton_iq_dp_4000`), Power Xpert Meter,PXM 1000 (`eaton_power_xpert_meter_pxm_1000`), PXM2000 (`eaton_pxm2000`), PXM3000 (`eaton_pxm3000`), PXM4000 (`eaton_pxm4000`), via Modbus RTU and TCP; not hardware tested | **[`View Eaton`](documentation/devices/Eaton.md)** |
| **EDME** | Genius Mk6 (`edme_genius_mk6`), via Modbus RTU; not hardware tested | **[`View EDME`](documentation/devices/EDME.md)** |
| **EDMI** | Atlas MK10 (`edmi_atlas_mk10`), Atlas MK7 (`edmi_atlas_mk7`), via Modbus RTU; not hardware tested | **[`View EDMI`](documentation/devices/EDMI.md)** |
| **EG4** | 18KPV Inverter (`eg4_18kpv` via Modbus), 3000EHV Inverter (`eg4_3000ehv_v1` via Modbus ), GridBOSS / Related Equipment (`eg4_gridboss_re` via Modbus ), LL-S Battery (`eg4_ll_s` via Modbus, or via a Wi-Fi / Ethernet serial server with `serial_network_eg4`), 6000XP / 12000XP / 18KPV Family (`eg4_v58` via Modbus) | **[`View EG4`](documentation/devices/EG4.md)** **[`View Wi-Fi and Ethernet batteries`](documentation/devices/Network.md)** |
| **Electrex** | Est / Plus (`electrex_est`), Exa (`electrex_exa`), Flash 96 (`electrex_flash_96`), via Modbus RTU; not hardware tested | **[`View Electrex`](documentation/devices/Electrex.md)** |
| **Electro Industries** | Shark 200 / 200T (`electro_industries_shark_200`), Shark 50 (`electro_industries_shark_50`), via Modbus RTU; not hardware tested | **[`View Electro Industries`](documentation/devices/Electro_Industries.md)** |
| **Electropribor** | SHCH 02,72,96,120 (`electropribor_shch_02_72_96_120`), via Modbus RTU; not hardware tested | **[`View Electropribor`](documentation/devices/Electropribor.md)** |
| **Elmeasure** | Basic Power Meters,Alpha Plus,Omega (`elmeasure_basic`), Energy Process Monitor (`elmeasure_energy_process_monitor`), Little Genius Plus (`elmeasure_little_genius_plus`), MPS8000,MPU5110 (`elmeasure_mps8000_mpu5110`), Prepaid 1P,Prepaid 3P (`elmeasure_prepaid_1p_prepaid_3p`), via Modbus RTU; not hardware tested | **[`View Elmeasure`](documentation/devices/Elmeasure.md)** |
| **Elster** | A110C,A1100 (`elster_a110c_a1100`), A1140,A1700 (`elster_a1140_a1700`, `elster_a1140_a1700_undercover`), via Modbus RTU; not hardware tested | **[`View Elster`](documentation/devices/Elster.md)** |
| **Enerdis** | Enerium 100-200 (`enerdis_enerium_100_200`), Enerium 30 (`enerdis_enerium_30`), Enerium 50-150 (`enerdis_enerium_50_150`), Enerium Power Monitor 100-200-300 (`enerdis_enerium_power_monitor_100_200_300`), via Modbus RTU; not hardware tested | **[`View Enerdis`](documentation/devices/Enerdis.md)** |
| **Enphase** | Enphase IQ Gateway SunSpec (`enphase_iq_gateway_sunspec` via Modbus), IQ Gateway local REST API (`enphase_iq_gateway_rest` via Enphase REST) | **[`View Enphase`](documentation/devices/Enphase.md)** |
| **ENTES** | EMM (`entes_emm`), EPM-07 (`entes_epm_07`), EPR04 (`entes_epr04`), ES32 (`entes_es32`), MPR1 Series (`entes_mpr1_series`), MPR60 (`entes_mpr60`), MPR7 Series (`entes_mpr7`), via Modbus RTU; not hardware tested | **[`View ENTES`](documentation/devices/ENTES.md)** |
| **Epever** | B Series (`epever_b_series`), via Modbus RTU; not hardware tested | **[`View Epever`](documentation/devices/Epever.md)** |
| **Epsolar** | LS-B Series (`epsolar_ls_b`), via Modbus RTU; not hardware tested | **[`View Epsolar`](documentation/devices/Epsolar.md)** |
| **ESY** | Sunhome HM6 single-phase hybrid inverter, partial community-derived map (`esy_sunhome_hybrid_inverter_inverter_single_phase` via Modbus RTU) | **[`View ESY`](documentation/devices/ESY.md)** |
| **F&F** | LE-03MQ (`ff_le_03mq`), via Modbus RTU; not hardware tested | **[`View F&F`](documentation/devices/FandF.md)** |
| **Fairland** | InverX / Inverter Plus pool heat pumps (Inverx Elite XLiT5), partial community-derived map (`fairland_inverx_elite_xlit5` via Modbus RTU) | **[`View Fairland`](documentation/devices/Fairland.md)** |
| **Farnell** | iEM3100, iEM3200: see the guide for the existing protocol that applies | **[`View Farnell`](documentation/devices/Farnell.md)** |
| **Finder** | Series 7E,7E64,7E68,7E78,7E86 (`finder_7e`), via Modbus RTU; not hardware tested | **[`View Finder`](documentation/devices/Finder.md)** |
| **Forlong** | DRS 202M (`forlong_drs_202m`), DRT 301C-II (`forlong_drt_301c_ii`), DRT 301M (`forlong_drt_301m`), via Modbus RTU; not hardware tested | **[`View Forlong`](documentation/devices/Forlong.md)** |
| **Fortona** | FZSoNick 48TL200 sodium-nickel battery, partial community-derived map (`fortona_48tl200_fzsonick` via Modbus RTU) | **[`View Fortona`](documentation/devices/Fortona.md)** |
| **FoxESS** | H1 LAN / KH / H3-style holding-register map (`foxess_h1_lan` via Modbus ) | **[`View FoxESS`](documentation/devices/FoxESS.md)** |
| **Frako** | EMA1496 (`frako_ema1496`), via Modbus RTU; not hardware tested | **[`View Frako`](documentation/devices/Frako.md)** |
| **Fronius** | Fronius SunSpec Inverters (`fronius_sunspec` via Modbus) | **[`View Fronius`](documentation/devices/Fronius.md)** |
| **GE** | EPM 7000 / EPM 7100 (`ge_epm_7000_epm_7100`), via Modbus RTU; not hardware tested | **[`View GE`](documentation/devices/GE.md)** |
| **GoodWe** | Energy Storage / Hybrid Inverters (`goodwe_energy_storage` via Modbus ) — *partial map, verify against your firmware version* | **[`View GoodWe`](documentation/devices/GoodWe.md)** |
| **Growatt** | Inverter Protocol v1.24 (`growatt_2020_v1.24` via Modbus ), BMS CAN Bus v1.04 (`growatt_bms_canbus_v1.04` via CAN bus), BMS RS-485 1xSxxP ESS v2.01 (`growatt_bms_rs485_1xsxxp_ess_v2.01` via Modbus ), SPF / Off-Grid Protocol v0.14 (`growatt_v0.14` via Modbus ), MIN / TL-X / TL-XH inverter (`growatt_min_series` via Modbus), MOD TL3-XH inverter (`growatt_mod_series` via Modbus), MID / MAC / MAX TL3-X inverter (`growatt_mid_series` via Modbus), SPH single-phase hybrid (`growatt_sph_series` via Modbus), SPA AC-coupled storage (`growatt_spa_series` via Modbus), WIT / WIS commercial storage (`growatt_wit_series` via Modbus), UE grid-tied inverter (`growatt_ue_series` via Modbus) | **[`View Growatt`](documentation/devices/Growatt.md)** |
| **Hager** | EC series energy meters, ECR / ECA (`hager_ec_series` via Modbus RTU) | **[`View Hager`](documentation/devices/Hager.md)** |
| **HDHK** | 16-channel AC Power Monitor (`hdhk_16ch_ac_module` via Modbus ) | **[`View HDHK`](documentation/devices/HDHK.md)** |
| **Herholdt Controls** | ECS (`herholdt_ecs`), ECSEM,ECSAN,ECSPM (`herholdt_ecsem`), M1PRO,M3PRO (`herholdt_m1pro_m3pro`), via Modbus RTU; not hardware tested | **[`View Herholdt Controls`](documentation/devices/Herholdt_Controls.md)** |
| **Hiking** | DDS238-1-ZN (`hiking_dds238_1_zn`), via Modbus RTU; not hardware tested | **[`View Hiking`](documentation/devices/Hiking.md)** |
| **Hobut** | M550,M560 (`hobut_m550_m560`), M553 (`hobut_m553`), M850 DC (`hobut_m850_dc`), M850 LTHN (`hobut_m850_lthn`), M880 (`hobut_m880`), via Modbus RTU; not hardware tested | **[`View Hobut`](documentation/devices/Hobut.md)** |
| **Honeywell** | EEM230 (`honeywell_eem230`), via Modbus RTU; not hardware tested | **[`View Honeywell`](documentation/devices/Honeywell.md)** |
| **Huawei** | Huawei SUN2000 Inverters (`huawei_sun2000` via Modbus ); also, not hardware tested: SmartLogger (`huawei_smartlogger`) | **[`View Huawei`](documentation/devices/Huawei.md)** |
| **Hypontech** | HPS, HPK and HPT on-grid inverters (`hypontech_pv_ongrid_inverter_1_phase` via Modbus RTU) | **[`View Hypontech`](documentation/devices/Hypontech.md)** |
| **HYXiPower** | HYX-H three-phase hybrid inverters (`hyxipower_all_in_one_ess` via Modbus RTU) | **[`View HYXiPower`](documentation/devices/Hyxipower.md)** |
| **I-Real** | WS0101 (`i_real_ws0101`), via Modbus RTU; not hardware tested | **[`View I-Real`](documentation/devices/I_Real.md)** |
| **Inepro** | PRO380-Mod three-phase energy meter (`inepro_inepro_pro380` via Modbus RTU) | **[`View Inepro`](documentation/devices/Inepro.md)** |
| **Integra** | Ci1 (`integra_ci1`), Ci3, Ri3 (`integra_ci3_ri3`), via Modbus RTU; not hardware tested | **[`View Integra`](documentation/devices/Integra.md)** |
| **Iskra** | ECS3 (`iskra_ecs3`), MT880,CM-f3e (`iskra_mt880`), via Modbus RTU; not hardware tested | **[`View Iskra`](documentation/devices/Iskra.md)** |
| **Itho Daalderop** | WPU heat pumps with I²C Modbus Module (`itho_daalderop` via Modbus RTU) | **[`View Itho Daalderop`](documentation/devices/Itho_Daalderop.md)** |
| **Janitza** | RMU 301-CBM meter (`janitza_rmu_301_cbm` via Modbus RTU); also, not hardware tested: B21,B23,B24 (`janitza_b2x`) | **[`View Janitza`](documentation/devices/Janitza.md)** |
| **JBD** | Xiaoxiang / Overkill Solar BMS (`jbd_bms` via JBD serial, or via a Wi-Fi / Ethernet serial server with `serial_network_jbd`) | **[`View JBD`](documentation/devices/JBD.md)**, **[`View Wi-Fi and Ethernet batteries`](documentation/devices/Network.md)** |
| **JK** | Jikong JK-B / JK-BD / JK-PB BMS: RS485 Modbus RTU (`jk_bms_modbus_rtu`, BMS UART protocol 001/013) and 4G-GPS serial (`jk_bms_4g_gps_serial`, BMS UART protocol 000, also via a Wi-Fi / Ethernet serial server with `serial_network_jk`), and Bluetooth LE (`jk_bms_ble`, JK-PB and other firmware 11 or later) | **[`View JK`](documentation/devices/JK.md)**, **[`View Wi-Fi and Ethernet batteries`](documentation/devices/Network.md)** |
| **Kamstrup** | Multical (`kamstrup_multical`), Multical Comm Module (`kamstrup_multical_comm_module`), via Modbus RTU; not hardware tested | **[`View Kamstrup`](documentation/devices/Kamstrup.md)** |
| **Kostal** | PLENTICORE / PIKO IQ SunSpec Inverters (`kostal_sunspec` via Modbus TCP) | **[`View Kostal`](documentation/devices/Kostal.md)** |
| **Kraft** | FlexKraft Dual (`kraft_flexkraft_dual`), FlexKraft Single (`kraft_flexkraft_single`), via Modbus RTU; not hardware tested | **[`View Kraft`](documentation/devices/Kraft.md)** |
| **KSTAR** | BluE-S single-phase hybrid inverters (`kstar_blue_series` via Modbus RTU) | **[`View KSTAR`](documentation/devices/KSTAR.md)** |
| **Larsen & Toubro** | ER300P (`larsen_toubro_er300p`), Quasar (`larsen_toubro_quasar`), Vega (`larsen_toubro_vega`), via Modbus RTU; not hardware tested | **[`View Larsen & Toubro`](documentation/devices/Larsen_and_Toubro.md)** |
| **Legrand** | EMDX3 multifunction meter 146 69 (`legrand_emdx3` via Modbus RTU) | **[`View Legrand`](documentation/devices/Legrand.md)** |
| **Lifasa** | Master Control Var (`lifasa_master_control_var`), MCA PLUS II (`lifasa_mca_plus_ii`), via Modbus RTU; not hardware tested | **[`View Lifasa`](documentation/devices/Lifasa.md)** |
| **LiTime** | LiTime / Redodo / ECO-WORTHY / Starry Sea BMS over Bluetooth Low Energy (`litime_bms` via LiTime Bluetooth) | **[`View LiTime`](documentation/devices/LiTime.md)**, **[`View Bluetooth batteries`](documentation/devices/Bluetooth.md)** |
| **Lovato Electric** | RGK800 (`lovato_rgk800`), via Modbus RTU; not hardware tested | **[`View Lovato Electric`](documentation/devices/Lovato_Electric.md)** |
| **LuxPower** | 12K Hybrid Inverter (`lxp_12k_hybrid` via Modbus ) — same register map as EG4 | **[`View LuxPower`](documentation/devices/LuxPower.md)** |
| **Marstek** | Venus C battery, generation 2 register layout shared with the Venus E v1/v2 (`marstek_venus_c` via Modbus RTU / TCP) | **[`View Marstek`](documentation/devices/Marstek.md)** |
| **Masibus** | PM2160-3P3W (`masibus_pm2160_3p3w`), PM2160-3P4W (`masibus_pm2160_3p4w`), via Modbus RTU; not hardware tested | **[`View Masibus`](documentation/devices/Masibus.md)** |
| **Mastervolt** | SunMaster inverters through a CEL-MAR ADA-4040PC3 converter (`mastervolt_sunmaster_es4_6` via Modbus RTU) | **[`View Mastervolt`](documentation/devices/Mastervolt.md)** |
| **Meatrol** | ME237 (`meatrol_me237`), ME437 (`meatrol_me437`), via Modbus RTU; not hardware tested | **[`View Meatrol`](documentation/devices/Meatrol.md)** |
| **Mennekes** | AMTRON wallboxes: 4You 300, Compact 2.0s and Start 2.0s (`mennekes_amtron`, Modbus RTU), Xtra and Premium (`mennekes_amtron_hcc3`, Modbus TCP), Charge Control, Professional and AMEDIO (`mennekes_amtron_charge_control`, Modbus TCP) | **[`View Mennekes`](documentation/devices/Mennekes.md)** |
| **Metering Dynamics** | SmartHub (`metering_dynamics_smarthub`), via Modbus RTU; not hardware tested | **[`View Metering Dynamics`](documentation/devices/Metering_Dynamics.md)** |
| **Mikro** | DPM380 (`mikro_dpm380`), DPM680 (`mikro_dpm680`), PFRLCD (`mikro_pfrlcd`), via Modbus RTU; not hardware tested | **[`View Mikro`](documentation/devices/Mikro.md)** |
| **National Meter Industries** | Series 3000, Series 4000 (`national_meter_series_3000_4000`), via Modbus RTU; not hardware tested | **[`View National Meter Industries`](documentation/devices/National_Meter_Industries.md)** |
| **Next Power** | Next Power Victor NM RE (`next_power_victor_nm_re` via Modbus ) | **[`View Next Power`](documentation/devices/Next_Power.md)** |
| **NIBE** | F-series heat pumps with MODBUS 40 (`nibe_f_series_heatpump` via Modbus RTU) | **[`View NIBE`](documentation/devices/Nibe.md)** |
| **Northern Design** | Cube 350, Cube 400, Rail 350, Modbus (`northern_design_cube_350_400`), MultiCube Modbus (`northern_design_multicube_modbus`), PM390 (`northern_design_pm390`), via Modbus RTU; not hardware tested | **[`View Northern Design`](documentation/devices/Northern_Design.md)** |
| **NZIF** | SET-4TM (`nzif_set_4tm`), via Modbus RTU; not hardware tested | **[`View NZIF`](documentation/devices/NZIF.md)** |
| **Obvius** | A90DC-12 (`obvius_a90dc_12`), via Modbus RTU; not hardware tested | **[`View Obvius`](documentation/devices/Obvius.md)** |
| **Odenberg** | HALO Sorter (`odenberg_halo_sorter`), via Modbus RTU; not hardware tested | **[`View Odenberg`](documentation/devices/Odenberg.md)** |
| **Ohio Semitronics** | WVx,WTx,WMx (`ohio_semitronics_wvx_wtx_wmx`), via Modbus RTU; not hardware tested | **[`View Ohio Semitronics`](documentation/devices/Ohio_Semitronics.md)** |
| **Omega** | CN7200,CN7500,CN7600,CN7800 (`omega_cn7000`), via Modbus RTU; not hardware tested | **[`View Omega`](documentation/devices/Omega.md)** |
| **Orno** | OR-WE-514,OR-WE-515 (`orno_or_we_514_515`), via Modbus RTU; not hardware tested | **[`View Orno`](documentation/devices/Orno.md)** |
| **OutBack Power** | MATE3S (`outback_mate3s`), via Modbus RTU; not hardware tested | **[`View OutBack Power`](documentation/devices/OutBack_Power.md)** |
| **Owen Brothers** | OB115 (`owen_brothers_ob115`), OB418 (`owen_brothers_ob418`), OB737 (`owen_brothers_ob737`), via Modbus RTU; not hardware tested | **[`View Owen Brothers`](documentation/devices/Owen_Brothers.md)** |
| **PACE BMS** | PACE BMS RS-485 v1.3 (`pace_bms_v1.3` via Modbus ); PACEEX BMS via a Wi-Fi / Ethernet serial server (`paceex_bms` via `serial_network_pace`) | **[`View PACE BMS`](documentation/devices/PACE.md)**, **[`View Wi-Fi and Ethernet batteries`](documentation/devices/Network.md)** |
| **Phoenix Contact** | EEM-EM3xx,EM325,EM355,EM375,EM327,EM357,EM377 (`phoenix_contact_eem_em3xx`), EEM-MA,EEM-MA3xx (`phoenix_contact_eem_ma`), via Modbus RTU; not hardware tested | **[`View Phoenix Contact`](documentation/devices/Phoenix_Contact.md)** |
| **Pilot** | SPM33 three-phase power meter (`pilot_spm33` via Modbus RTU) | **[`View Pilot`](documentation/devices/Pilot.md)** |
| **Power-One** | PVI,Aurora Central (`power_one_pvi_aurora`), via Modbus RTU; not hardware tested | **[`View Power-One`](documentation/devices/Power_One.md)** |
| **PowMr** | Off-Grid / Hybrid Inverter (`powmr` via Modbus ), POW-HVM inverters with the WIFI-VM dongle (`powmr_hvm` via Modbus ) | **[`View PowMr`](documentation/devices/PowMr.md)** |
| **Pylon** | CAN Bus v1.2 / v1.3 (`pylon_can` via CAN bus), high-voltage CAN (`pylon_hv_can` via CAN bus), RS-485 v3.3 (`pylon_rs485_v3.3` via Pylon serial) | **[`View Pylon`](documentation/devices/Pylon.md)** |
| **RAEDIAN** | NEO AC wallbox (`raedian_neo` via Modbus RTU) | **[`View RAEDIAN`](documentation/devices/Raedian.md)** |
| **Remeha** | Heat pumps and boilers with a GTW-08 gateway (`remeha_heatpump` via Modbus RTU) | **[`View Remeha`](documentation/devices/Remeha.md)** |
| **Renogy** | Renogy Smart Lithium with a BT-1 / BT-2 module (`renogy_bms` via Renogy Bluetooth), or via a Wi-Fi / Ethernet serial server with `serial_network_renogy` | **[`View Renogy`](documentation/devices/Renogy.md)**, **[`View Bluetooth batteries`](documentation/devices/Bluetooth.md)**, **[`View Wi-Fi and Ethernet batteries`](documentation/devices/Network.md)** |
| **Saci** | AHM1 (`saci_ahm1`), ANG96 (`saci_ang96`), M2DL2 (`saci_m2dl2`), TCIL2 (`saci_tcil2`), via Modbus RTU; not hardware tested | **[`View Saci`](documentation/devices/Saci.md)** |
| **Saia Burgess (SBC)** | ALD1, ALE3, AWD3 (`saia_ald1_ale3_awd3`), via Modbus RTU; not hardware tested | **[`View Saia Burgess (SBC)`](documentation/devices/Saia_Burgess.md)** |
| **SATEC** | Powermeters (`satec_powermeters`), via Modbus RTU; not hardware tested | **[`View SATEC`](documentation/devices/SATEC.md)** |
| **Schneider** | InRow RC cooling units (`schneider_inrow_rc_acrc100`, not hardware tested); ComPacT NSX circuit breakers with MicroLogic 5/6/7 trip units (`schneider_compact_nsxe` via Modbus RTU or TCP); also, not hardware tested: CM2000 (`schneider_cm2000`), EM4800 (`schneider_em4800`), EM6400 (`schneider_em6400`), EM7290 (`schneider_em7290`), iEM3000 (`schneider_iem3000`), ION7400 (`schneider_pm8000`), ION7500 / ION7550 (`schneider_ion7500_ion7550`), ION8800 (`schneider_ion8800`), PM200 series / PM210 (`schneider_pm200`), PM5000 / PM5100 / PM5300 (`schneider_pm5000_pm5100_pm5300`), PM5500 / PM5560 / PM5580 (`schneider_pm5500_pm5560_pm5580`), PM5650 / PM5760 (`schneider_pm5650_pm5760`), PM8000 (`schneider_pm8000`), Symmetra PX 250/500 kW (`schneider_symmetra_px`) | **[`View Schneider`](documentation/devices/Schneider.md)** |
| **Schrack** | NA96 (`schrack_na96`), via Modbus RTU; not hardware tested | **[`View Schrack`](documentation/devices/Schrack.md)** |
| **Schüco** | SGI string inverters over the Kaco RS485 protocol (`schuco_whitelabeled` via `serial_kaco` / `serial_network_kaco`) | **[`View Schüco`](documentation/devices/Schuco.md)** |
| **SEL** | SEL-351A (`sel_351a`), SEL-710 (`sel_710`), SEL-735 (`sel_735`), SEL-751A (`sel_751a`), via Modbus RTU; not hardware tested | **[`View SEL`](documentation/devices/SEL.md)** |
| **Selec** | EM2M-1P-C-100A (`selec_em2m_1p`), MFM383A-C (`selec_mfm383a`), via Modbus RTU; not hardware tested | **[`View Selec`](documentation/devices/Selec.md)** |
| **Seplos** | Seplos V2 BMS over Bluetooth Low Energy (`seplos_bms_v2` via Seplos Bluetooth), or via a Wi-Fi / Ethernet serial server with `serial_network_seplos` | **[`View Seplos`](documentation/devices/Seplos.md)**, **[`View Bluetooth batteries`](documentation/devices/Bluetooth.md)**, **[`View Wi-Fi and Ethernet batteries`](documentation/devices/Network.md)** |
| **Siemens** | SENTRON PAC3200 (`siemens_pac3200`), PAC3220 / PAC3120 (`siemens_pac3220`), PAC2200 (`siemens_pac2200`) and PAC4200 (`siemens_pac4200`) power monitoring devices, all via Modbus TCP; also, not hardware tested: SEM3 Series (`siemens_sem3_series`), SICAM P (`siemens_sicam_p`) | **[`View Siemens`](documentation/devices/Siemens.md)** |
| **Sigenergy** | SigenStor Plant Data (`sigenergy_plant` via Modbus ), Sigen Hybrid / SigenStor EC Device Data (`sigenergy_hybrid` via Modbus ) | **[`View Sigenergy`](documentation/devices/Sigenergy.md)** |
| **Sigineer** | Solar Inverter / Charger v0.11 (`sigineer_v0.11` via Modbus ); also, not hardware tested: Grid Inverter (`sigineer_grid_inverter`) | **[`View Sigineer`](documentation/devices/Sigineer.md)** |
| **Sinexcel** | Isuna single-phase hybrid inverters, partial community-derived map (`sinexcel_isuna` via Modbus RTU) | **[`View Sinexcel`](documentation/devices/Sinexcel.md)** |
| **Sinotimer** | DDS578 (`sinotimer_dds578`), via Modbus RTU; not hardware tested | **[`View Sinotimer`](documentation/devices/Sinotimer.md)** |
| **SMA** | Energy Meter Speedwire (`sma_energy_meter_speedwire` via Modbus ), Modbus RTU Map (`sma_modbus_rtu` via Modbus ), Sunny Home Manager (`sma_sunny_home_manager` via Modbus ), Sunny Island (`sma_sunny_island` via Modbus ), Sunny Island external-BMS CAN (`sma_sunny_island_canbus` via CAN bus), Sunny Boy / Tripower (`sma_sunnyboy_tripower` via Modbus ), Tripower Storage Hybrid (`sma_tripower_storage_hybrid` via Modbus ), SunSpec Inverters (`sma_sunspec` via Modbus TCP) | **[`View SMA`](documentation/devices/SMA.md)** |
| **SmartProcess** | SMARTRAIL X835 (`smartprocess_smartrail_x835`), via Modbus RTU; not hardware tested | **[`View SmartProcess`](documentation/devices/SmartProcess.md)** |
| **Socomec** | DIRIS A-10 (`socomec_diris`), A-20 (`socomec_diris_a20`), A14 (`socomec_diris_a14`), A-40 and A-41 firmware 1.7 and later (`socomec_diris_a40`), A-100 (`socomec_diris_a100`, and `socomec_diris_a100_sunspec` with SunSpec discovery), B-10 and B-30 (`socomec_diris_b10`), Digiware S-135 (`socomec_diris_digiware_s135`), ATyS aM0 transfer switch controller (`socomec_atys_am`), DIRIS Digiware I-31 (`socomec_diris_i31`), DIRIS Digiware U-10 (`socomec_diris_u10`), DIRIS Digiware U-20 (`socomec_diris_u20`), DIRIS Digiware U-30 (`socomec_diris_u30`), Masterys UPS (`socomec_masterys`), Multis L40 (`socomec_multis_l20_multis_l40`), NETYS PR, NETYS RT, ITYS UPS (`socomec_netys_pr_netys_rt_itys`); Countis E03 (`socomec_countis_e03`), E04 (`socomec_countis_e04`), E13/E14 (`socomec_countis_e13`), E18 (`socomec_countis_e18`), E24 also E23 and E28 (`socomec_countis_e24`), E43 also E44 (`socomec_countis_e43`), E50 also E53, E50R and E53R (`socomec_countis_e50`), ECi2 (`socomec_countis_eci2`), P04 (`socomec_countis_p04`), P14 (`socomec_countis_p14`), P34 (`socomec_countis_p34`), P44 (`socomec_countis_p44_2qct`, `socomec_countis_p44_4qct`) via Modbus RTU / TCP, and the P06, P36 and P46 via M-Bus (`socomec_countis_p_mbus`); also, not hardware tested: Countis E63 (`socomec_countis_e63`, partial map), Countis ECI3 (`socomec_countis_eci3`), DIRIS D-30, D-50 and D-70 displays (use the protocol of the connected module) | **[`View Socomec`](documentation/devices/Socomec.md)** |
| **Sofar** | G3 and HYD ES hybrid inverters (`sofar_g3`, `sofar_hyd3000` via Modbus RTU) | **[`View Sofar`](documentation/devices/Sofar.md)** |
| **SOK** | SOK SK48V100 / PACE BMS (`sok_sk48v100_pace_bms` via Modbus ) | **[`View SOK`](documentation/devices/SOK.md)** |
| **Solar Edge** | SolarEdge SunSpec Inverters (`solaredge_sunspec` via Modbus) | **[`View Solar Edge`](documentation/devices/SolarEdge.md)** |
| **SolArk** | Hybrid Inverter (`solark_hybrid` via Modbus ), Modbus v1.1 (`solark_v1.1` via Modbus ) | **[`View SolArk`](documentation/devices/SolArk.md)** |
| **SolarMax** | SMT and SP inverters over Modbus TCP (`solarmax`), and the older S, P and MT series over MaxComm (`solarmax_maxcomm` via `serial_maxcomm` or `serial_network_maxcomm`) | **[`View SolarMax`](documentation/devices/Solarmax.md)** |
| **Solarwatt** | Inverter vision one, using the FoxESS H3-Smart holding registers (`solarwatt_vision_one` via Modbus RTU / TCP) | **[`View Solarwatt`](documentation/devices/Solarwatt.md)** |
| **SolaX** | X1/X3 Hybrid G4-style Inverters (`solax_hybrid_g4` via Modbus ) | **[`View SolaX`](documentation/devices/SolaX.md)** |
| **Solinteg** | INTEG MHT 25–50K Hybrid (`solinteg_integ_mht_25_50_k` via Modbus ) — *partial map from public Modbus PDF* | **[`View Solinteg`](documentation/devices/Solinteg.md)** |
| **Solis** | Hybrid Inverters (`solis_hybrid` via Modbus ), String Inverters (`solis_string` via Modbus ) | **[`View Solis`](documentation/devices/Solis.md)** |
| **Solplanet** | ASW 110-125K-LT string inverters, AISWEI profile (`solplanet_asw_lt_125kw` via Modbus RTU) | **[`View Solplanet`](documentation/devices/Solplanet.md)** |
| **SRNE** | Energy-Storage Inverter v1.96 (`srne_2021_v1.96` via Modbus ), Energy-Storage Inverter v1.7 (`srne_v1.7` via Modbus ), Controller / Inverter v3.9 (`srne_v3.9` via Modbus ) | **[`View SRNE`](documentation/devices/SRNE.md)** |
| **Sungrow** | SH / RS / RT Hybrid Inverters (`sungrow_hybrid` via Modbus ), SG-series String Inverters (`sungrow_sg` via Modbus ) | **[`View Sungrow`](documentation/devices/Sungrow.md)** |
| **Sunmart** | Off-Grid Inverter (`sunmart` via Modbus ) — same register map as PowMr | **[`View Sunmart`](documentation/devices/Sunmart.md)** |
| **Sunwaytech** | Sunways STH hybrid inverters (`sunwaytech_inverters` via Modbus RTU) | **[`View Sunwaytech`](documentation/devices/Sunwaytech.md)** |
| **Teltonika** | TeltoCharge EVC2 EV chargers (`teltocharge` via Modbus RTU / TCP) | **[`View Teltonika`](documentation/devices/Teltonika.md)** |
| **Tense** | TPM 05 (`tense_tpm_05`), via Modbus RTU; not hardware tested | **[`View Tense`](documentation/devices/Tense.md)** |
| **Trinity** | EM9400 (`trinity_em9400`, incomplete), Goblin (`trinity_goblin`, incomplete), Infinity (`trinity_infinity`), NF29 (`trinity_nf29`), PowerPro (`trinity_powerpro`), Xpert (`trinity_xpert`), via Modbus RTU; not hardware tested | **[`View Trinity`](documentation/devices/Trinity.md)** |
| **Tyco Electronics** | Integra 1630 (`tyco_integra_1630`), via Modbus RTU; not hardware tested | **[`View Tyco Electronics`](documentation/devices/Tyco_Electronics.md)** |
| **Ulys** | MD45: see the guide for the existing protocol that applies | **[`View Ulys`](documentation/devices/Ulys.md)** |
| **Unbranded (DDM18SD)** | DDM18SD,MMD18SD (`noname_ddm18sd`), via Modbus RTU; not hardware tested | **[`View Unbranded (DDM18SD)`](documentation/devices/Unbranded.md)** |
| **Vacon** | Vacon 8000 Solar inverters (`vacon_solar_8000_solar_inverter` via Modbus RTU / TCP) | **[`View Vacon`](documentation/devices/Vacon.md)** |
| **Veris** | E23 (`veris_e23`), E34 (`veris_e34`), E50 (`veris_e50`), E51 (`veris_e51`), H8035,H8036 (`veris_h8035_h8036`), via Modbus RTU; E23 and E34 are partial maps; not hardware tested | **[`View Veris`](documentation/devices/Veris.md)** |
| **Victron** | BMV Battery Monitor (`victron_bmv_battery_monitor` via Modbus ), GX Generic CAN Bus (`victron_gx_generic_canbus` via CAN bus), GX v3.3 (`victron_gx_v3.3` via Modbus ), MK3-USB VE.Bus (`victron_mk3usb_vebus` via VE.Bus serial), MultiPlus / Quattro (`victron_multiplus_quattro` via Modbus ), Phoenix Inverter (`victron_phoenix_inverter` via Modbus ), SmartSolar MPPT (`victron_smartsolar_mppt` via Modbus ), VE.Direct Serial Devices (`victron_vedirect_serial` via VE.Direct serial), Venus GX System (`victron_venus_gx_system` via Modbus ) | **[`View Victron`](documentation/devices/Victron.md)** |
| **Voltronic** | BMS 2020-03-25 (`voltronic_bms_2020_03_25` via Modbus ), BMS v1.1 (`voltronic_bms_v1.1` via Modbus ) | **[`View Voltronic`](documentation/devices/Voltronic.md)** |
| **Weidmüller** | Energy Meter 610 (`weidmueller_energy_meter_610` via Modbus RTU) | **[`View Weidmüller`](documentation/devices/Weidmueller.md)** |
| **YTL** | 5300 (`ytl_5300`), DDS353H,5281,5282,5283 (`ytl_dds353h_5281_5282_5283`), via Modbus RTU; not hardware tested | **[`View YTL`](documentation/devices/YTL.md)** |
| **Zetara** | Zetara 48V (15S/16S) battery modules (`zetara_bms_slpo`) and the Inspiration-T hybrid inverter (`zetara_inspiration`), via Modbus RTU / TCP | **[`View Zetara`](documentation/devices/Zetara.md)** |
| **Ziegler** | Delta Energy (`ziegler_delta_energy`), via Modbus RTU; not hardware tested | **[`View Ziegler`](documentation/devices/Ziegler.md)** |

Battery packs that speak an existing protocol are also covered even without their own folder — e.g. **AOLithium** 48V server-rack batteries work over the Voltronic RS485, Victron GX CAN, or SMA Sunny Island CAN maps depending on DIP-switch mode; see **[`View AOLithium`](documentation/devices/AOLithium.md)**.

For a full list of tested devices and community-reported compatibility, see [`devices_and_protocols.csv`](documentation/usage/devices_and_protocols.csv).

MPG also supports any generic Modbus RTU or TCP device when given a register map: the [Live Analysis tool](#live-device-analysis) is specifically designed to help build maps for undocumented hardware.

---

## Community Help Wanted: Stub Protocols

Beyond the 88 manufacturers above, MPG has device metadata already stubbed in for **23 more manufacturers** — a JSON descriptor with the transport type and default settings, but no register map yet. These exist because someone requested or started the device but a full map hasn't been built. If you own one of these and can run the [Live Analysis tool](#live-device-analysis) against it, you can generate and commit a working register map directly from the web UI — no CSV editing required, and no need to already know the register layout. New to MPG? [**Analyze.md**](documentation/usage/Analyze.md) walks through this exact scenario (Create Protocol → Create Scraper → Analyze) start to finish for readers with no prior experience.

Every stub-only manufacturer has a wiring and protocol guide, even though the register map is still pending:
**[Ampowr](documentation/devices/Ampowr.md)**, **[Angile](documentation/devices/Angile.md)**, **[Autarco](documentation/devices/Autarco.md)**, **[Cadis](documentation/devices/Cadis.md)**, **[Diehl AKO](documentation/devices/Diehl_AKO.md)**, **[Dyness](documentation/devices/Dyness.md)**, **[Dysun](documentation/devices/Dysun.md)**, **[Enbrilion](documentation/devices/Enbrilion.md)**, **[Energreen](documentation/devices/Energreen.md)**, **[Enerlution](documentation/devices/Enerlution.md)**, **[Enjoypowers](documentation/devices/Enjoypowers.md)**, **[Gotion](documentation/devices/Gotion.md)**, **[Kehua](documentation/devices/Kehua.md)**, **[LitiOT](documentation/devices/LitiOT.md)**, **[Metcom](documentation/devices/Metcom.md)**, **[MidTeQ](documentation/devices/MidTeQ.md)**, **[Motoma](documentation/devices/Motoma.md)**, **[Power-Sonic](documentation/devices/Power_Sonic.md)**, **[Regitec](documentation/devices/Regitec.md)**, **[Renon](documentation/devices/Renon.md)**, **[Ritar](documentation/devices/Ritar.md)**, **[SAV](documentation/devices/SAV.md)**, **[Sunwoda](documentation/devices/Sunwoda.md)**.

Some manufacturers with maps also have models that are still stubs: **[Kostal PICO](documentation/devices/Kostal.md)**, **[KSTAR](documentation/devices/KSTAR.md)** (BluePulse, BlueSpark, KSG), **[Schneider SunEzy](documentation/devices/Schneider.md#8-sunezy-inverters-no-register-map)** and **[Sofar](documentation/devices/Sofar.md)** (EV11k charger).

### Full list of stub-protocol manufacturers

Ampowr, Angile, Autarco, Cadis, Diehl AKO, Dyness, Dysun, Enbrilion, Energreen, Enerlution, Enjoypowers, Gotion, Kehua, LitiOT, Metcom, Midteq, Motoma, Power-Sonic, Regitec, Renon, Ritar, SAV, Sunwoda

If you'd rather contribute a hand-built map, protocol CSVs use a standardized column set (`register`, `variable_name`, `documented_name`, `unit`, `data_type`, `values`, `read_interval`, `writable`, `adjustments`, `note`) — see [Protocol Maps & Register Configuration](#protocol-maps--register-configuration) for the full reference. Pull requests adding a register map, wiring notes, or corrections for any of these are welcome.

---

## Transport Architecture

MPG separates **scrapers** (devices it reads from) and **bridges** (destinations it writes to). A single gateway instance can run multiple scrapers and multiple bridges simultaneously.

``` ini
Hardware Device
      │  (Modbus RTU / TCP / TLS / UDP / CAN / Serial)
      ▼
 ┌─────────────┐
 │  Scraper    │  modbus_tcp · modbus_rtu · modbus_tls · modbus_udp · canbus · pace · pylon · eg4_ll_s
 └──────┬──────┘
        │  parsed register values
        ▼
 ┌─────────────┐
 │   Bridge    │  mqtt · timescaledb · influxdb_out · influxdb3_out · prometheus_out · json_out
 └─────────────┘
```

Each transport is independently configurable with its own scan interval, log level, variable mask, and protocol version. A scraper and bridge sharing the same `device_name` are linked — the scraper reads data, the bridge publishes it.

[Complete Transport Architecture](documentation/architecture/mermaid-diagrams.md#2-sequence-diagram--scrape-cycle--bridge-output) · [Connection Lifecycle & Alerting](documentation/architecture/mermaid-diagrams.md#6-state-diagram--transport-connection-lifecycle)

**Transport** — `read_registers()`: one Modbus transaction, block of registers or a single register.

**Bus Logic** — `read_modbus_registers()`: retries, delays, batching, locking, disabled ranges.

**Scheduler** — `read_data_iter()`, `read_data()`, `read_group_data()`: interleaving across devices per device response, or concurrently for similar, robust scrapers, or read sequentially.

**Protocol Decoding** — `process_registery()` → derived values → publish to bridges.

---

## Full Docker Compose Stack

For a complete monitoring stack — MPG + Timescale DB + InfluxDB + InfluxDB3 + MQTT + Prometheus + pgAdmin + Chronograf + Grafana — see the included [`docker-compose.yml`](documentation/docker/docker-compose.yml) in this repository, or the [Deployment / Container diagram](documentation/architecture/mermaid-diagrams.md#14-deployment--container-diagram--docker-stack) for the full topology, ports, and data paths.

The stack provides:

| Service                | Port        | Purpose                                              |
| ---------------------- | ----------- | ---------------------------------------------------- |
| **MPG**                | 1717        | Gateway web UI and core service                      |
| **Timescale DB**       | 5432        | Time-series PostgreSQL for long-term storage         |
| **InfluxDB**           | 8086        | Alternative time-series database                     |
| **InfluxDB3**          | 8181        | Alternative time-series database                     |
| **influxdb3-explorer** | 8888        | Influx3 administration                               |
| **Mosquitto MQTT**     | 1883 / 9001 | MQTT broker for Home Assistant and other subscribers |
| **Prometheus**         | 9090        | Prometheus metrics                                   |
| **pgAdmin**            | 5050        | PostgreSQL/Timescale DB web management UI            |
| **Chronograf**         | 8888        | InfluxDB web dashboard                               |
| **Grafana**            | 3000        | Unified visualization for all data sources           |
| **Portainer**          | 9000        | Portainer Docker management                          |

Remove any services you don't want from the compose file. Make sure to also install the accompanying `.env`, `mosquitto.conf`, and `MPG.yaml` (Grafana provisioning) files. On first run, the Docker script copies a basic `config.cfg` into your config folder — from there, use the web UI to customize it.

Start the full stack:

``` ini
cp .env.example .env
# Edit .env to set passwords and data paths
docker compose up -d
```

---

## Installation as a System Service

MPG can run as a systemd service that starts automatically on boot.

``` ini
cp protocol_gateway.example.service /etc/systemd/system/protocol_gateway.service
nano /etc/systemd/system/protocol_gateway.service   # set WorkingDirectory to your install path

sudo systemctl daemon-reload
sudo systemctl enable protocol_gateway.service
sudo systemctl start protocol_gateway.service
systemctl status protocol_gateway.service
```

The short alias `mpg` can be used as the service name if preferred, matching the `mpg.py` entry-point script.

---

## Home Assistant Integration

MPG publishes data to MQTT using Home Assistant's auto-discovery format. Devices appear automatically under **Settings → Devices & Services → MQTT** once the broker is configured on both sides.

With `discovery_enabled = true`, entities are created with the right Home Assistant type: sensors carry units, device classes and state classes (so they work with the Energy dashboard), coils and discrete inputs become binary sensors, and registers you have enabled for writing appear as number, select or switch controls. Entities go unavailable if MPG stops reporting, and the last known values are replayed when Home Assistant restarts. See the [MQTT bridge guide](documentation/bridges/MQTT/MQTT_bridge.md#home-assistant-discovery) for details, including how to keep the previous sensors-only behavior (`discovery_entity_types = sensor`).

### Install Mosquitto on Home Assistant (if not installed via docker)

``` ini
Settings → Add-Ons → Add-On Store → Mosquitto broker
```

Create an MQTT user:

``` ini
Settings → People → Users → Add User → Can only log in from the local network
```

For connecting an external MQTT broker to Home Assistant, see [this guide](https://www.youtube.com/watch?v=sP2gYLYQat8).

### Troubleshooting: Unknown Status

If MQTT values appear as "Unknown" right after setup, wait for the next read cycle: MPG re-announces discovery and replays the last known values whenever Home Assistant reports it is online, so a restart of MPG should no longer be needed. Registers with a long `read interval` stay "Unknown" until they are first read.

---

## Grafana Sample

Data produced by MPG bridges can be visualized in Grafana. The examples below include dashboards for InfluxDB, InfluxDB3, and TimescaleDB.

[![Grafana Dashboard](documentation/assets/GrafanaSolar.png)](documentation/assets/GrafanaSolar.png)

- InfluxDB: [Grafana InfluxDB Dashboard JSON](documentation/dashboards/GrafanaInfluxDBDashboard.json)
- InfluxDB3: [Grafana InfluxDB3 Dashboard JSON](documentation/dashboards/GrafanaInfluxDB3Dashboard.json)
- TimescaleDB (wide table): [Grafana TimescaleDB Wide Table Dashboard JSON](documentation/dashboards/GrafanaTimescaleDBWideDashboard.json)
- TimescaleDB (narrow table): [Grafana TimescaleDB Narrow Table Dashboard JSON](documentation/dashboards/GrafanaTimescaleDBNarrowDashboard.json)

### Reusing the Dashboards With Other Hardware

The Grafana dashboards are designed to be reusable across different hardware protocols. A protocol's registry-map CSV is the field-name mapping source for that hardware: its note column describes what each register measures, while variable_name determines the name MPG publishes and stores as the telemetry field/column used by Grafana.

- Field Names: [Grafana variable_names and descriptions](documentation/dashboards/grafana_fields.csv)

To use the dashboard with another inverter, BMS, meter, or other supported device:

1. Open the hardware's relevant protocol registry-map CSV (input_registry_map, holding_registry_map, or the applicable register map).
2. For each register you want to display, read its note and identify the matching measurement represented by a field in the Grafana dashboard ie. the grafana_fields.csv.
3. Replace that row's variable_name with the corresponding Grafana field name. Match the meaning of the measurement, not merely a similar-looking register label. For example, if a register's note describes battery state of charge, set its variable_name to "soc".
4. Repeat for the dashboard fields supported by that hardware, then save the CSV and reload/restart or otherwise refresh the MPG protocol configuration so the renamed variables are used.  New fields will be added to your database, which can then provide data to Grafana.  Alternately, you can change the data names in the Grafana dashboard to match your existing registry map, but this will take much more effort.
5. Import the appropriate dashboard JSON into Grafana and point it at the data source populated by MPG.
This lets the same dashboard JSON work with different hardware without editing its SQL queries or creating a separate dashboard for every protocol. The protocol CSV provides the hardware-specific translation: the register address and decoding stay specific to the device, while the standardized variable_name values give Grafana a consistent set of field names.

Compatibility requirements: the dashboard can display only measurements that the hardware actually exposes and MPG successfully reads. The required Grafana field names must be present in the resulting data tables, and their values must have compatible meanings, units, and data types.  Renaming a variable_name does not create a measurement that the hardware does not provide, and fields that are not available will not produce meaningful panel data. Use the narrow-table dashboard when your TimescaleDB schema is configured for the narrow-table layout rather than the one column per variable wide-table layout.

---

## Protocol Maps & Register Configuration

Each supported device has a protocol directory under `protocols/` containing:

- **`<name>.json`** — device metadata: transport type, default settings, lookup descriptions for codes
- **`<name>.holding_registry_map.csv`** — read/write (holding) Modbus registers

  **additional optional registers**  - per manufacturer device properties
  - **`<name>.input_registry_map.csv`** — read-only (input) Modbus registers
  - **`<name>.coil_registry_map.csv`** — read/write (coil) Modbus registers
  - **`<name>.discrete_registry_map.csv`** — read-only (discrete) Modbus registers

The CSV files use `,` as delimiter (OpenOffice/LibreOffice compatible) and support the following columns — this column set is standardized across every protocol map in the repo, hand-built or generated:

| Column               | Description                                           |
| -------------------- | ----------------------------------------------------- |
| `register`           | Modbus register number                                |
| `variable_name`      | Friendly name used in MQTT topics and DB columns      |
| `documented_name`    | Original name from the device manual                  |
| `unit`               | e.g. `V`, `A`, `W`, `°C`, 1 , .01 , 10 etc.           |
| `data_type`          | e.g. `int16`, `uint16`, `float32`, `bit`              |
| `values`             | Valid range or enumeration                            |
| `read_interval`      | Override the global poll interval for this register   |
| `writable`           | `R` (read-only) or `RW` (writable)                    |
| `adjustments`        | JSON encoded code to enable special register handling |
| `note`               | Free-form note shown in the web UI                    |
| `ha_device_class`    | Home Assistant Device class                           |
| `ha_state_class`     | Home Assistant State class                            |
| `ha_entity_category` | Home Assistant Entity Category                        |

Variable names have been normalized for readability. To use original documented names, clear the `variable_name` column in the CSV or edit via the Protocol Editor in the web UI.

Find more protocol documentation here: [protocols](documentation/usage/protocols.md)

### Using the Live Analysis Tool to Build New Maps

Because the column layout above is fixed, building a map for a new or stub protocol only requires deciding *which register type* you're populating (holding, input, coil, or discrete) — and that's determined for you by where each register actually responds during the scan:

1. Connect your device and confirm it appears in the MPG dashboard
2. Navigate to **Analyze → [Device Name]**
3. Select one or more reference protocol maps to compare against (or none, if the device's own protocol is a stub with nothing to compare)
4. Click **Run Analysis** and wait for the scan to complete
5. Review the scored results — higher accuracy means a closer protocol match; a stub protocol with no existing map will show every live register as an **Add** candidate
6. Toggle individual register additions and removals into the commit queue
7. Click **Commit** — MPG writes the changes to the protocol CSV files, creating the file first if the protocol didn't have one yet

---

## Variable Filtering

### Allowlist (`variable_mask_{transport_name}.txt`)

To publish only a specific set of variables, list them one per line. An empty file means all variables are published.
Each scraper has its own mask file.

``` ini
battery_voltage
battery_soc
grid_power
```

### Blocklist (`variable_screen_{transport_name}.txt`)

To exclude specific variables from all outputs:
Each scraper has its own screen file.

``` ini
internal_temperature_raw
debug_register_42
```

### Register Failure Tracking

The register failure tracking system automatically detects and soft-disables problematic register ranges that consistently fail to read. This helps improve system reliability by avoiding repeated attempts to read from registers that are known to be problematic.

Find more register failure documentation here: [register failure tracking](documentation/usage/register_failure_tracking.md) · [state diagram](documentation/architecture/mermaid-diagrams.md#15-state-diagram--register-failure-tracker)

Register failures appear as red high-lit rows in the transport scraper window.

---

## Configuration Reference

The primary configuration is `config.cfg` (INI format). Each `[section]` represents one transport instance. The web UI manages this file — direct editing is supported but the UI's staging/commit workflow is recommended to avoid syntax errors.

Key settings available on every transport:

| Key                | Default | Description                                                |
| ------------------ | ------- | ---------------------------------------------------------- |
| `device_name`      |         | Unique identifier linking scraper and bridge               |
| `protocol_version` |         | Protocol map to load (e.g. `growatt_v0.14`)                |
| `batch_size`       | `40`    | Number of registers to batch read per a given scraper poll |
| `read_interval`    | `15`    | Seconds between register polls                             |
| `bridge`           |         | Output transport section name or names                     |
| `log_level`        | `INFO`  | Per-transport log verbosity                                |
| `max_precision`    | `2`     | Decimal places for float values                            |
| `write_enabled`    | `false` | Enable Modbus write operations                             |
| `variable_mask`    |         | Path to allowlist file                                     |
| `variable_screen`  |         | Path to blocklist file                                     |

For Modbus transports, additional keys include `host`, `port`, `unit_id`, `max_retries_per_block`, and `disable_duration_hours`.

Full configuration documentation: [transports](documentation/usage/transports.md)

For manufacturer device-specific wiring and installation guides: [devices](documentation/devices)

---

## Additional Tools

Beyond the core gateway, `tools/` includes a few standalone utilities:

- **`modbus_server_sim.py`** / **`canbus_server_sim.py`** — simulate a Modbus TCP server or virtual CAN bus for testing MPG without physical hardware (see [Try It Without Hardware](#try-it-with-or-without-hardware))

---

## Contributing, Credits & Donations

MPG was built because no working open-source solution existed that could poll disparate devices at the same time, and then send that disparate data to disparate outputs. Community protocol maps (including for any of the [stub protocols](#community-help-wanted-stub-protocols) above), bug reports, and pull requests are welcome.

This application was inspired by and built upon the excellent work by [@HotNoob](https://github.com/HotNoob/PythonProtocolGateway) and their PythonProtocolGateway project, and its precedent project by [@andiburger](https://github.com/andiburger/growatt2mqtt). We extend our sincere gratitude for their efforts in solar inverter data management. MPG diverges from these efforts with Web UI management, concurrent multi-protocol capability, multiple concurrent bridges, extended hardware device support including coils and discrete registers, and completely re-factored data read/write logic that hardens checks against bad data.

If MPG has saved you time or money, donations and GitHub sponsorships are appreciated and help fund continued development.

[GitHub Sponsors](https://github.com/sponsors/BuxtonCalvin)
