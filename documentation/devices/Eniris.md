# Eniris / SmartgridOne Documentation — Cross-Reference Guide

> **What this is:** The device pages of the Eniris (SmartgridOne) controller documentation, which many MPG device guides and protocol files cite  
> **Used for:** Device inventory, wiring, factory defaults, firmware minimums and white-label hints  
> **Not used for:** Register maps. Eniris pages do not contain them  
> **Covers:** 43 manufacturers in this repository

---

## Table of Contents

1. [What the Eniris Documentation Is](#1-what-the-eniris-documentation-is)
2. [How MPG Uses It](#2-how-mpg-uses-it)
3. [Manufacturer Cross-Reference](#3-manufacturer-cross-reference)
4. [Shared Defaults](#4-shared-defaults)
5. [Where Eniris Disagrees With Other Sources](#5-where-eniris-disagrees-with-other-sources)
6. [Eniris Citations in Protocol Files](#6-eniris-citations-in-protocol-files)
7. [Reading an Eniris Page](#7-reading-an-eniris-page)
8. [Adding a Device That Cites Eniris](#8-adding-a-device-that-cites-eniris)

---

## 1. What the Eniris Documentation Is

Eniris publishes the documentation for its SmartgridOne controller, which connects to inverters, batteries, meters and chargers over RS485 and Modbus TCP. Each device page tells an installer how to connect that brand to the controller: which port to use, the bus settings, what to change in the vendor's app or on the display, and the minimum firmware.

The same pages are published under several hostnames, and this repository cites all of them:

| Hostname | Where MPG cites it |
| --- | --- |
| `docs.eniris.io` | Most device guides (EnBrilion, Energreen, Enerlution, EnjoyPowers, GoodWe, Growatt, KSTAR, Kostal, Sigenergy, Sofar, Solinteg, Sungrow) |
| `docs.eniris.com` | ABB meters, Autarco, Diehl AKO, Raedian, Regitec, Ritar, SAV |
| `docs.eniris.be` | ABB/FIMER, Ampowr, Autarco hybrids |
| `manual-sofar.eniris.be` | EnBrilion and Zetara. This is the Sofar-branded copy of the controller manual (the Sofar EMS manual) |

Pages follow one path pattern: `/en/Controller/Devices/<category>/<manufacturer>[/<product line>]`. The categories MPG cites are `PV-hybrid-and-battery-inverters` and `Energy-meter`. The Ampowr link is the only one without the `/en/Controller/` part.

## 2. How MPG Uses It

MPG uses Eniris pages in four ways, and the device guides say which one applies:

1. **Inventory.** A manufacturer or product line listed with RS485 support is enough to create a stub protocol, a JSON file with the transport and a note and no register map. The KSTAR, Sofar, Mastervolt, MidTeQ and Ampowr stubs all record an Eniris page as their basis.
2. **Connection details.** Wiring terminals, factory serial settings, default Modbus addresses and the app steps needed to enable the RS485 port (Ampowr, ABB meters, Sunwoda, Autarco).
3. **Firmware and mode requirements.** Minimum versions and required settings (Solarwatt master 1.62 and manager 1.34, Autarco LAN stick firmware, Ampowr working mode).
4. **White-label and family hints.** The pages sometimes show that one product is another vendor's design (Zetara and AlphaESS, Ampowr listed beside Sofar). These are leads. MPG reuses another vendor's map only where a second source confirms the register layout.

**How the repository treats it:** no Eniris page supplies register addresses in any of the guides above. A device gets a register map only from a vendor document, a manufacturer-confirmed white-label relationship, or a field-tested community library. Pages that only list RS485 support leave the device as a stub.

## 3. Manufacturer Cross-Reference

Status means the state of the MPG protocol today: **Map** has register map CSV files, **Partial** has a map covering part of the device, and **Stub** has only a JSON file.

| Manufacturer | MPG guide | MPG protocols | Status | What MPG takes from Eniris |
| --- | --- | --- | --- | --- |
| ABB (B-series meters) | [ABB.md](ABB.md) | `abb_b21` | Map | Meter wiring terminals and the factory serial settings (19200 baud, even parity, 2 stop bits) |
| ABB / FIMER | [ABB_Fimer.md](ABB_Fimer.md) | `abb_fimer_*` | Map | The ABB-FIMER inverter page, as a source reference |
| Ampowr | [Ampowr.md](Ampowr.md) | `ampowr_ampihome` | Stub | Default addresses (247 RTU, 255 TCP), the ESS Link app steps, and the listing next to Sofar |
| Angile | [Angile.md](Angile.md) | `angile` | Stub | RS485 port and pinout |
| Autarco | [Autarco.md](Autarco.md) | `autarco_s2_mh3600` | Stub | OX-series ports, default address 1, LAN stick firmware, and the grid-tie meter page |
| Cadis (AquaVision) | [Cadis.md](Cadis.md) | `cadis_aquavision` | Stub | Terminals and fixed address 1 |
| Carlo Gavazzi (EM530, EM540) | [CarloGavazzi.md](CarloGavazzi.md) | `carlo_em530_em540` | Map | Support over RS-485, named in the protocol note together with Teleport and Victron |
| Chisage (Jup) | [Chisage.md](Chisage.md) | `chisage_jup` | Map | RS485 port. The registers come from the vendor protocol, not from Eniris |
| Diehl AKO | [Diehl_AKO.md](Diehl_AKO.md) | `diehl_ako_platinum` | Stub | Confirmation that the protocol is not Modbus, with automatic device recognition |
| Dyness (EC100) | [Dyness.md](Dyness.md) | `dyness_ec100` | Stub | Modbus TCP, RS485 and curtailment support for the EC100, and notes on the DH200Y driver. No register map |
| Dysun | [Dysun.md](Dysun.md) | `dysun_hybrid_inverter` | Stub | Wiring, serial settings and control modes. No registers |
| EnBrilion (KorONE 233) | [Enbrilion.md](Enbrilion.md) | `enbrilion_korone_233` | Stub | Modbus TCP, RS485 and curtailment support, the RS485 wiring, and the addressing advice. No serial settings or registers are given |
| Energreen Stor | [Energreen.md](Energreen.md) | `energreen_stor` | Stub | Supported interfaces (Modbus TCP and RS485) and the Eniris configuration steps. No serial settings or registers are given |
| Enerlution HYTH | [Enerlution.md](Enerlution.md) | `enerlution_hyth` | Stub | Supported interfaces (RS485 only) and the Eniris configuration steps. No serial settings or registers are given |
| EnjoyPowers PCS | [Enjoypowers.md](Enjoypowers.md) | `enjoypowers_pcs` | Stub | Supported interfaces (Modbus TCP and RS485) and the Eniris configuration steps. No serial settings or registers are given |
| ESY (Sunhome HM6) | [ESY.md](ESY.md) | `esy_sunhome_hybrid_inverter_inverter_single_phase` | Partial | The HM6 listing with RS485 and curtailment support and no Modbus TCP. The registers come from two community projects, not from Eniris |
| Fairland (Inverx Elite XLiT5) | [Fairland.md](Fairland.md) | `fairland_inverx_elite_xlit5` | Partial | The XLiT5 listing with RS485 and curtailment support, no Modbus TCP, and the 9600 baud 8N1 default. The registers come from a transcribed vendor table and a community ESPHome package, not from Eniris |
| Fortona (48TL200 FZSoNick) | [Fortona.md](Fortona.md) | `fortona_48tl200_fzsonick` | Partial | The RS485-only listing, the RJ45 wiring and the unique-address rule. The registers come from the Victron driver, not from Eniris |
| GoodWe | [GoodWe.md](GoodWe.md) | `goodwe_energy_storage` | Map | RS485 wiring for the Energy Storage line. The map itself comes from GoodWe's own protocol PDF |
| Gotion PCS cabinets | [Gotion.md](Gotion.md) | `gotion_esc_r100_211_ce` | Stub | Supported interfaces (Modbus TCP and RS485). No registers are given |
| Growatt (MID, MIN, MOD, SPA, SPH, UE, WIT) | [Growatt.md](Growatt.md) | `growatt_mid_series` and six more | Map | The list of RS485-capable series; registers come from Growatt documents |
| HYXiPower | [Hyxipower.md](Hyxipower.md) | `hyxipower_all_in_one_ess` | Map | The hybrid inverter page, as a source reference |
| Kehua | [Kehua.md](Kehua.md) | `kehua_bcs1725k_b_hud` | Stub | Serial settings for Kehua string inverters, which may not apply to this product |
| Kostal (older PIKO / Pico) | [Kostal.md](Kostal.md) | `kostal_pico_inverters` | Stub | The page for older RS485 units. The Kostal SunSpec map comes from Kostal's own interface document |
| KSTAR | [KSTAR.md](KSTAR.md) | `kstar_bluepulse_hybrid_inverter`, `kstar_blue_series`, `kstar_bluespark_series`, `kstar_ksg_series` | Partial | The four RS485 product lines |
| LitiOT (LHE34D) | [LitiOT.md](LitiOT.md) | `litiot_lhe34d` | Stub | The white-label statement (Chint DTSU666 for Afore) and the RS485 terminals |
| Mastervolt (SunMaster ES4.6) | [Mastervolt.md](Mastervolt.md) | `mastervolt_sunmaster_es4_6` | Map | RS485 support. The registers come from the CEL-MAR converter manual, not from Eniris |
| Metcom (MCS301) | [Metcom.md](Metcom.md) | `metcom_mcs301` | Stub | The COM350 (Modbus TCP) and COM450 (Modbus RTU) communication modules, recorded in the protocol note |
| MidTeQ (PrimePower hybrid) | [MidTeQ.md](MidTeQ.md) | `midteq_primepower_hybrid` | Stub | Default addresses (247 RTU, 255 TCP), recorded in the protocol note |
| Motoma (Elite) | [Motoma.md](Motoma.md) | `motoma_elite_inverter` | Stub | RS485 support and the Modbus Card requirement |
| Raedian | [Raedian.md](Raedian.md) | `raedian_neo` | Map | RS485 only for the NEO, and its serial settings |
| Regitec | [Regitec.md](Regitec.md) | `regitec_hybrid_inverter` | Stub | Modbus TCP and RTU support at 9600 baud |
| Ritar | [Ritar.md](Ritar.md) | `ritar_enercube` | Stub | Listing as a supported device |
| SAV | [SAV.md](SAV.md) | `sav_storage_elf_l1` | Stub | Listing as a supported RS485 device |
| Schneider (SunEzy) | [Schneider.md](Schneider.md) | `schneider_sunezy` | Stub | RS485 models and terminal mapping. No registers. The ComPacT NSX map does not use Eniris |
| Sigenergy | [Sigenergy.md](Sigenergy.md) | `sigenergy_plant`, `sigenergy_hybrid` | Map | A notes page, as a source reference. The maps come from Sigenergy's Modbus protocol document |
| Sinexcel (Isuna) | [Sinexcel.md](Sinexcel.md) | `sinexcel_isuna` | Partial | RS485 settings, two battery inputs and the meter port warning. No registers |
| Sofar | [Sofar.md](Sofar.md) | `sofar_g3`, `sofar_hyd3000`, `sofar_sofar_ev11k_ac_02` | Partial | The three RS485 devices: G3 hybrids, HYD 3000 to 6000-ES, and the EV11k-AC-02 charger |
| Solarwatt | [Solarwatt.md](Solarwatt.md) | `solarwatt_vision_one` | Map | Modbus TCP and RS485 support and the minimum firmware (master 1.62, manager 1.34). The map comes from the FoxESS H3-Smart register set |
| Solinteg | [Solinteg.md](Solinteg.md) | `solinteg_integ_mht_25_50_k` | Partial | The statement that all Solinteg inverters share one protocol, and the default unit IDs |
| Sungrow | [Sungrow.md](Sungrow.md) | `sungrow_hybrid`, `sungrow_sg` | Map | Connection notes, as a source reference |
| Sunwoda (SunESS) | [Sunwoda.md](Sunwoda.md) | `sunwoda_energy_meter` | Stub | Serial settings, RJ45 pinout, the PCS protocol setting, and the statement that the register maps must be requested from the vendor |
| Zetara (Inspiration-T) | [Zetara.md](Zetara.md) | `zetara_inspiration` | Map | The Sofar EMS manual page stating the Inspiration-T is a whitelabeled AlphaESS Smile, which is why the map is the AlphaESS one |

## 4. Shared Defaults

The Eniris pages for several brands that use the same bus profile give the same defaults:

| Setting | Value | Brands citing it |
| --- | --- | --- |
| Modbus RTU unit ID | 247 | Solinteg, Ampowr, MidTeQ |
| Modbus TCP unit ID | 255 | Solinteg, Ampowr, MidTeQ |

Check a unit before relying on these. MPG's Modbus transports take the unit address from `config.cfg`, not from the protocol JSON, so the value in the JSON is informational (see [Ampowr.md](Ampowr.md)).

## 5. Where Eniris Disagrees With Other Sources

| Device | Disagreement | What MPG does |
| --- | --- | --- |
| Sunwoda SunESS | One revision of the Eniris page gives 9600 or 19200 baud and another gives 57600 | The protocol file keeps 9600; check the unit ([Sunwoda.md](Sunwoda.md)) |
| ABB B-series meters | Eniris gives 19200 baud, even parity, 2 stop bits. ABB's charger guide gives 19200 even with 1 stop bit, and the EV-meter document used for the map gives 9600 even with 1 stop bit | The guide tells the reader to check the meter ([ABB.md](ABB.md)) |
| Ampowr and Sofar | Eniris lists the AmpiHome next to Sofar hybrids | Treated as a hint only. No Sofar map is reused ([Ampowr.md](Ampowr.md)) |

## 6. Eniris Citations in Protocol Files

Protocol files carry short citations so the source stays with the data:

| File | Where | Text, in brief |
| --- | --- | --- |
| `protocols/ampowr/ampowr_ampihome.json` | `note` | Default addresses per the Eniris documentation |
| `protocols/carlo/carlo_em530_em540.json` | `note` | Teleport, Eniris and Victron support the meter over RS-485 |
| `protocols/enbrilion/enbrilion_korone_233.json` | `note` | The Eniris documentation lists Modbus TCP, RS485 and curtailment support |
| `protocols/energreen/energreen_stor.json` | `note` | The Eniris documentation lists Modbus TCP and RS485 |
| `protocols/enerlution/enerlution_hyth.json` | `note` | The Eniris documentation lists RS485 only |
| `protocols/enjoypowers/enjoypowers_pcs.json` | `note` | The Eniris documentation lists Modbus TCP and RS485 |
| `protocols/esy/esy_sunhome_hybrid_inverter_inverter_single_phase.holding_registry_map.csv` | header comment | Eniris confirms RS485 but lists no registers |
| `protocols/esy/esy_sunhome_hybrid_inverter_inverter_single_phase.input_registry_map.csv` | header comment | Eniris confirms RS485 but lists no registers |
| `protocols/fairland/fairland_inverx_elite_xlit5.coil_registry_map.csv` | header comment | The XLiT5 listing with RS485 and no Modbus TCP |
| `protocols/fairland/fairland_inverx_elite_xlit5.discrete_registry_map.csv` | header comment | The XLiT5 listing with RS485 and no Modbus TCP |
| `protocols/fairland/fairland_inverx_elite_xlit5.holding_registry_map.csv` | header comment | The XLiT5 listing with RS485 and no Modbus TCP |
| `protocols/fairland/fairland_inverx_elite_xlit5.input_registry_map.csv` | header comment | The XLiT5 listing with RS485 and no Modbus TCP |
| `protocols/fairland/fairland_inverx_elite_xlit5.json` | `note` | The XLiT5 is listed with RS485 only |
| `protocols/fortona/fortona_48tl200_fzsonick.input_registry_map.csv` | header comment | The RS485-only listing and RJ45 wiring |
| `protocols/litiot/litiot_lhe34d.json` | `note` | White label of the Chint DTSU666 for Afore |
| `protocols/metcom/metcom_mcs301.json` | `note` | The COM350 and COM450 modules, per the Teleport and Eniris documentation |
| `protocols/midteq/midteq_primepower_hybrid.json` | `note` | Default addresses per the Eniris documentation |
| `protocols/raedian/raedian_neo.holding_registry_map.csv` | `# SOURCES` row | Cites docs.eniris.com |
| `protocols/sinexcel/sinexcel_isuna.holding_registry_map.csv` | header comment | RS485 settings; no registers |
| `protocols/sinexcel/sinexcel_isuna.json` | `note` | RS485 settings |
| `protocols/solarwatt/solarwatt_vision_one.holding_registry_map.csv` | `# SOURCES` row | The Vision One listing with Modbus TCP and RS485 and the minimum firmware |
| `protocols/zetara/zetara_inspiration.holding_registry_map.csv` | `# SOURCES` row | The Sofar EMS manual page that identifies the Inspiration-T as an AlphaESS Smile |

## 7. Reading an Eniris Page

- A product listed with RS485 means the controller can talk to it. It does not mean a register map is public.
- A page that names a vendor app and menu path (Ampowr's ESS Link, for example) describes how to turn the RS485 port on. Follow it before debugging polls.
- Pages are revised. Where two revisions disagree (Sunwoda), the guide records both values and the protocol file keeps one of them.
- Eniris's own device grouping does not always match MPG's. Growatt and KSTAR each appear as several product lines on one Eniris page and as several MPG protocols.

## 8. Adding a Device That Cites Eniris

1. Put the link in the device guide's source list, and cite the hostname the page was read on.
2. If the page is the only source, create a stub: a JSON file with the transport, the bus settings, and a `note` that starts with "Stub only" and says no register map is public.
3. Record connection facts (default address, baud rate, app steps, firmware) in the guide, and mark any value that another source contradicts.
4. Add a row to the table in section 3 and, if the protocol file cites Eniris, to section 6.
5. Do not reuse another vendor's register map on the strength of an Eniris listing alone. Wait for a second source that confirms the layout.
