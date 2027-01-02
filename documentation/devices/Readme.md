# MultiProtocolGateway — Device Integration Index

> **Project:** MultiProtocolGateway (MPG) — RS485 / CAN / Modbus to MQTT  
> **Repository:** <https://github.com/BuxtonCalvin/MultiProtocolGateway>  
> **Wiki / Config Examples:** <https://github.com/BuxtonCalvin/MultiProtocolGateway/wiki>

---

## Table of Contents

1. [Supported Devices](#supported-devices)
   - [Batteries](#batteries)
   - [Energy Storage Systems](#energy-storage-systems)
   - [EV Chargers](#ev-chargers)
   - [Heat Pumps and Boilers](#heat-pumps-and-boilers)
   - [Inverters](#inverters)
   - [Other Devices](#other-devices)
   - [Power / Energy Meters](#power--energy-meters)
2. [Common Hardware Reference](#common-hardware-reference)
3. [Quick Start](#quick-start)
4. [General Wiring Tips](#general-wiring-tips)
5. [A/B Wire Reversal](#ab-wire-reversal)
6. [Protocol & Interface Comparison](#protocol--interface-comparison)

---

## Supported Devices

> **Public preview coverage:** [Modbus_Monitor_Previews.md](Modbus_Monitor_Previews.md) lists where each preview is handled.

### Batteries

| Manufacturer | Key Models | Interface | Protocol | Guide |
| --- | --- | --- | --- | --- |
| [AlphaESS](AlphaESS.md) | SMILE and Storion batteries, read through the hybrid inverter | RS485 / Modbus TCP | Modbus RTU / TCP | [AlphaESS.md](AlphaESS.md) |
| [ANT BMS](ANT.md) | ANT BMS | Bluetooth | `serial_bluetooth_ant` (read-only) | [ANT.md](ANT.md) |
| [AOLithium](AOLithium.md) | AOLithium 48V rack batteries | RS485A RJ45 / CAN RJ45 | Voltronic RS485 / Victron CAN | [AOLithium.md](AOLithium.md) |
| [Bluetooth batteries](Bluetooth.md) | JBD, EG4, PACEEX, JK-PB, Daly, Renogy, LiTime, ANT (Bluetooth Low Energy) | Bluetooth | `serial_bluetooth_*` transports (read-only) | [Bluetooth.md](Bluetooth.md) |
| [Daly](Daly.md) | Daly smart BMS, older and newer boards | Bluetooth / serial server | Daly Modbus RTU (read-only) | [Daly.md](Daly.md) |
| [ECO-WORTHY](EcoWorthy.md) | 48V server rack and wall-mount batteries (JBD BMS) | RS485 / Bluetooth | JBD serial (read-only) | [EcoWorthy.md](EcoWorthy.md) |
| [EG4](EG4.md) | LL, LL-S and LifePower4 batteries | RS485 / Bluetooth / serial server | Modbus RTU | [EG4.md](EG4.md) |
| [Fortona](Fortona.md) | FZSoNick 48TL200 sodium-nickel battery (partial map) | RS485 RJ45 | Modbus RTU | [Fortona.md](Fortona.md) |
| [Gotion](Gotion.md) | ESC-R100-211-CE 100 kW / 211 kWh storage cabinet | RS485 / Ethernet | Modbus RTU / TCP (stub, no public register map) | [Gotion.md](Gotion.md) |
| [Growatt](Growatt.md) | ESS battery BMS | RS485 / CAN | Modbus RTU / CAN bus | [Growatt.md](Growatt.md) |
| [JBD / Xiaoxiang / Overkill](JBD.md) | JBD smart BMS (UART / RS232 / RS485) | UART / RS485 | JBD serial protocol (read-only) | [JBD.md](JBD.md) |
| [JK (Jikong) BMS](JK.md) | JK-B / JK-BD / JK-PB | UART1 / RS485 | Modbus RTU / JK 4G-GPS serial | [JK.md](JK.md) |
| [LiTime](LiTime.md) | LiTime, Redodo, ECO-WORTHY T-series, Starry Sea | Bluetooth | `serial_bluetooth_litime` (read-only) | [LiTime.md](LiTime.md) |
| [Marstek](Marstek.md) | Venus C, Venus E v1/v2 (generation 2) batteries | RS485 / Modbus TCP gateway | Modbus RTU / TCP | [Marstek.md](Marstek.md) |
| [PACE BMS](PACE.md) | PACE RS485 v1.3 compatible batteries | RS485 | PACE BMS Modbus RTU | [PACE.md](PACE.md) |
| [Power-Sonic](Power_Sonic.md) | PSL-CP, PSL-ES, PSL-HV | RS485 (model-specific) | Stub, no public register map | [Power_Sonic.md](Power_Sonic.md) |
| [Pylon / Pylontech](Pylon.md) | Low-voltage (US2000 / US3000 / US5000) and high-voltage (Force H, Dyness) batteries | RS485 / CAN | Pylon serial / CAN | [Pylon.md](Pylon.md) |
| [Renogy](Renogy.md) | Smart Lithium with BT-1 / BT-2 | Bluetooth / serial server | Renogy Modbus RTU (read-only) | [Renogy.md](Renogy.md) |
| [Renon Power](Renon.md) | Xcellent, Xtreme HV | CAN / RS485 | Stub, no public register map | [Renon.md](Renon.md) |
| [Seplos](Seplos.md) | Seplos V2 BMS | Bluetooth / serial server | Seplos V2 serial (read-only) | [Seplos.md](Seplos.md) |
| [SOK / PACE BMS](SOK.md) | SOK 48V 100AH, Jakiper 48V 100AH | RS485A RJ45 | PACE BMS Modbus RTU | [SOK.md](SOK.md) |
| [Voltronic](Voltronic.md) | Axpert, Infinisolar, VM II/III/IV compatible BMS | RS485 | Voltronic BMS Modbus RTU | [Voltronic.md](Voltronic.md) |
| [Wi-Fi and Ethernet batteries](Network.md) | JBD, EG4, PACEEX, JK-PB, Daly, Renogy, Seplos (behind a Wi-Fi or Ethernet serial server) | TCP / UDP | `serial_network_*` transports (read-only) | [Network.md](Network.md) |
| [Zetara](Zetara.md) | 48V (15S/16S) battery modules | RS485 / Ethernet | Modbus RTU / TCP | [Zetara.md](Zetara.md) |

### Energy Storage Systems

| Manufacturer | Key Models | Interface | Protocol | Guide |
| --- | --- | --- | --- | --- |
| [Dyness](Dyness.md) | EnerCore EC100 commercial / industrial storage cabinet | RS485 / Ethernet | Modbus RTU / TCP (stub, no public register map) | [Dyness.md](Dyness.md) |
| [EnBrilion](Enbrilion.md) | KorONE 233 all-in-one 120 kW / 233 kWh storage cabinet | RS485 / Modbus TCP | Modbus RTU / TCP (stub) | [Enbrilion.md](Enbrilion.md) |
| [Energreen](Energreen.md) | Stor (also PV Max and Hybrid listed) | RS485 / Modbus TCP | Modbus RTU / TCP (stub) | [Energreen.md](Energreen.md) |
| [Enjoypowers](Enjoypowers.md) | PCS cabinet | RS485 / Modbus TCP | Modbus RTU / TCP (stub) | [Enjoypowers.md](Enjoypowers.md) |
| [Kehua](Kehua.md) | BCS1725K-B-HUD PCS | RS485 / Ethernet | Modbus (stub) | [Kehua.md](Kehua.md) |
| [Ritar](Ritar.md) | EnerCube storage cabinets | RS485 / Ethernet | Stub, no public register map | [Ritar.md](Ritar.md) |
| [SAV](SAV.md) | Storage Elf L1 | RS485 / Ethernet | Stub, no public register map | [SAV.md](SAV.md) |
| [Sunwoda](Sunwoda.md) | SunESS-5H, 10H, 15H, 20H hybrid energy storage | RS485 | Modbus RTU (stub) | [Sunwoda.md](Sunwoda.md) |

### EV Chargers

| Manufacturer | Key Models | Interface | Protocol | Guide |
| --- | --- | --- | --- | --- |
| [Autel](Autel.md) | MaxiCharger AC Wallbox / Elite, AC Ultra, AC Single Charger; DC chargers (DH, DS, DT, DC Compact, DC Fast, DC HiPower) | Ethernet / Wi-Fi | Modbus TCP | [Autel.md](Autel.md) |
| [Mennekes](Mennekes.md) | AMTRON 4You 300, Compact 2.0s, Start 2.0s, Xtra, Premium, Charge Control, Professional, AMEDIO wallboxes | RS485, Ethernet / WiFi | Modbus RTU / TCP | [Mennekes.md](Mennekes.md) |
| [RAEDIAN](Raedian.md) | NEO AC wallbox | RS485 | Modbus RTU | [Raedian.md](Raedian.md) |
| [Teltonika](Teltonika.md) | TeltoCharge EVC2 EV chargers | RS485 / Ethernet | Modbus RTU / TCP | [Teltonika.md](Teltonika.md) |

### Heat Pumps and Boilers

| Manufacturer | Key Models | Interface | Protocol | Guide |
| --- | --- | --- | --- | --- |
| [Fairland](Fairland.md) | InverX / Inverter Plus pool heat pumps (Inverx Elite XLiT5, partial map) | RS485 header | Modbus RTU | [Fairland.md](Fairland.md) |
| [Itho Daalderop](Itho_Daalderop.md) | WPU heat pumps with I²C Modbus Module | RS485 | Modbus RTU | [Itho_Daalderop.md](Itho_Daalderop.md) |
| [NIBE](Nibe.md) | F-series heat pumps | MODBUS 40 (RS485) | Modbus RTU | [Nibe.md](Nibe.md) |
| [Remeha](Remeha.md) | Heat pumps and boilers (GTW-08) | RS485 | Modbus RTU | [Remeha.md](Remeha.md) |

### Inverters

| Manufacturer | Key Models | Interface | Protocol | Guide |
| --- | --- | --- | --- | --- |
| [ABB / FIMER](ABB_Fimer.md) | TRIO, REACT2, VSN300 / VSN700, legacy PVI / UNO | RS485 / Ethernet | Modbus RTU / TCP (SunSpec) | [ABB_Fimer.md](ABB_Fimer.md) |
| [Afore](Afore.md) | AF-SL single-phase hybrids, BNT string inverters (two-MPPT) | RS485 | Modbus RTU | [Afore.md](Afore.md) |
| [AlphaESS](AlphaESS.md) | SMILE-G3, S5 / SMILE5, Hi, M5, T10 hybrids and batteries | RS485 / Modbus TCP | Modbus RTU / TCP | [AlphaESS.md](AlphaESS.md) |
| [Ampowr](Ampowr.md) | AmpiHome single-phase, three-phase, hybrid | RS485 / TCP | Modbus RTU (stub) | [Ampowr.md](Ampowr.md) |
| [Angile](Angile.md) | AE10K-H-T, AESCB20, AES5.1-M | RS485 | Modbus RTU (stub) | [Angile.md](Angile.md) |
| [APsystems](APsystems.md) | ECU-R, ECU-C gateways | Ethernet / RS485 | SunSpec Modbus | [APsystems.md](APsystems.md) |
| [A-Tronix](A_Tronix.md) | Hybridpower AX2 Gen3, AX / AX Plus hybrids | RS485 / Modbus TCP | Modbus RTU / TCP | [A_Tronix.md](A_Tronix.md) |
| [Autarco](Autarco.md) | OX-series on-grid, S2 hybrids (S2.MH3600 to S2.LQH20000) | RS485 / Modbus TCP (LAN stick) | Modbus RTU (stub; reported Solis-based) | [Autarco.md](Autarco.md) |
| [Chisage](Chisage.md) | Jup hybrid inverter | RS485 | Modbus RTU | [Chisage.md](Chisage.md) |
| [Danfoss](Danfoss.md) | TripleLynx TLX, TLX Pro, TLX Pro+, FLX (uses the TLX map), SLX, UniLynx ULX (RS485 or, for TLX Pro, FLX and SLX, Ethernet) | RS485 | ComLynx (serial_comlynx) | [Danfoss.md](Danfoss.md) |
| [Delta](Delta.md) | RPI M6 to M50A, H3 to H5A | RS485 | Delta protocol (serial_delta), SunSpec Modbus RTU | [Delta.md](Delta.md) |
| [Deye / Sunsynk](Deye_Sunsynk.md) | SUN-xK-SG04LP3, SG05LP3, Sunsynk 5–16kW | RS485 RJ45 / Solarman TCP 8899 | Modbus RTU | [Deye_Sunsynk.md](Deye_Sunsynk.md) |
| [Diehl AKO](Diehl_AKO.md) | Platinum string inverters (2100 S to 4601 S, TL, TLD, TL3, R3-S, C) | RS485 | Proprietary DIEHL_AKO, not Modbus (stub) | [Diehl_AKO.md](Diehl_AKO.md) |
| [Dysun](Dysun.md) | Dysun Hybrid inverters | RS485 / Ethernet | Modbus RTU / TCP (stub, no public register map) | [Dysun.md](Dysun.md) |
| [EASUN / ISolar](Easun.md) | SMG II inverters and compatible white-label units | RS-232 RJ45 port | Modbus RTU | [Easun.md](Easun.md) |
| [ECO-WORTHY](EcoWorthy.md) | Synch 12KP, Liber 10KP / 18KT, ECO3000W / ECO5000W inverters | RS485 | SRNE Modbus RTU | [EcoWorthy.md](EcoWorthy.md) |
| [EG4](EG4.md) | 6000XP, 12000XP, 18KPV, 3000EHV | RS485 RJ45 | Modbus RTU | [EG4.md](EG4.md) |
| [Enerlution](Enerlution.md) | HYTH 5-15 kW hybrid inverter | RS485 | Modbus RTU (stub) | [Enerlution.md](Enerlution.md) |
| [Enphase](Enphase.md) | IQ7/IQ8 Microinverters, IQ Battery, IQ Gateway | Ethernet (LAN REST API) | HTTP JSON API | [Enphase.md](Enphase.md) |
| [ESY](ESY.md) | Sunhome HM6 single-phase hybrid inverter (partial map) | RS485 RJ45 | Modbus RTU | [ESY.md](ESY.md) |
| [FoxESS](FoxESS.md) | H1, KH, H3-style inverters | LAN / RS485 | Modbus TCP / RTU | [FoxESS.md](FoxESS.md) |
| [Fronius](Fronius.md) | Primo GEN24, Symo GEN24, Symo, Primo | Ethernet / RS485 (GEN24) | Modbus TCP / JSON API | [Fronius.md](Fronius.md) |
| [GoodWe](GoodWe.md) | Energy storage / hybrid (controller documentation RS485) | RS485 EMS | Modbus RTU | [GoodWe.md](GoodWe.md) |
| [Growatt](Growatt.md) | SPF off-grid; MIN, MOD, MID, SPH, SPA, WIT and UE series | USB / RS485 | Modbus RTU | [Growatt.md](Growatt.md) |
| [Huawei](Huawei.md) | SUN2000 residential/commercial inverters; preview-based maps for SmartLogger | Ethernet / RS485 | Modbus TCP / RTU | [Huawei.md](Huawei.md) |
| [Hypontech](Hypontech.md) | HPS, HPK, HPT on-grid inverters | RS485 | Modbus RTU | [Hypontech.md](Hypontech.md) |
| [HYXiPower](Hyxipower.md) | HYX-H three-phase hybrid inverters | RS485 | Modbus RTU | [Hyxipower.md](Hyxipower.md) |
| [Kostal](Kostal.md) | PIKO IQ, PLENTICORE plus / G3 / BI | Ethernet (port 1502) | Modbus TCP (SunSpec) | [Kostal.md](Kostal.md) |
| [KSTAR](KSTAR.md) | BluePulse, BluE-S, BlueSpark, KSG | RS485 / TCP | Modbus RTU (BluE-S map; other lines stub) | [KSTAR.md](KSTAR.md) |
| [LuxPower](LuxPower.md) | LXP-LB 12K and related hybrids | RS485 RJ45 | Modbus RTU | [LuxPower.md](LuxPower.md) |
| [Mastervolt](Mastervolt.md) | SunMaster ES, XS, WM, XL, QS, CS TL (through ADA-4040PC3) | RS485 | Modbus RTU | [Mastervolt.md](Mastervolt.md) |
| [MidTeQ](MidTeQ.md) | PrimePower Hybrid inverter | RS485 / Ethernet | Modbus RTU / TCP (stub) | [MidTeQ.md](MidTeQ.md) |
| [Motoma](Motoma.md) | Elite and Axpert-based inverters | RS485 (Modbus Card) | Modbus RTU (stub) | [Motoma.md](Motoma.md) |
| [Next Power](Next_Power.md) | Victor NM-ECO-LV 3.6KW/6.2KW Plus | RS485 communication port | Modbus RTU | [Next_Power.md](Next_Power.md) |
| [Power-One](Power_One.md) | PVI,Aurora Central | RS485 | Modbus RTU (not hardware tested) | [Power_One.md](Power_One.md) |
| [PowMr](PowMr.md) | POW-SunSmart and SRNE-platform hybrids (RS485), POW-HVM with the WIFI-VM dongle (RS-232) | RS485 RJ45, dongle RS-232 port | Modbus RTU | [PowMr.md](PowMr.md) |
| [Regitec](Regitec.md) | Hybrid inverters | RS485 / Ethernet | Modbus RTU / TCP (stub, no public register map) | [Regitec.md](Regitec.md) |
| [Schüco](Schuco.md) | SGI string inverters (SMA-built units use the SMA maps) | RS485 | Kaco serial | [Schuco.md](Schuco.md) |
| [Sigenergy](Sigenergy.md) | SigenStor EC, Sigen Hybrid, Sigen PV Max | Ethernet / RS485 | Modbus TCP / RTU | [Sigenergy.md](Sigenergy.md) |
| [Sigineer](Sigineer.md) | Sigineer inverter/charger series; Grid Inverter (third-party map) | USB | Modbus RTU | [Sigineer.md](Sigineer.md) |
| [Sinexcel](Sinexcel.md) | Isuna single-phase hybrid inverters (partial map) | RS485 | Modbus RTU | [Sinexcel.md](Sinexcel.md) |
| [SMA](SMA.md) | Sunny Boy, Sunny Tripower, Sunny Island | Ethernet / RS485 (add-on) | Modbus TCP | [SMA.md](SMA.md) |
| [Sofar](Sofar.md) | G3, HYD 3000–6000-ES | RS485 | Modbus RTU | [Sofar.md](Sofar.md) |
| [SolarEdge](SolarEdge.md) | HD-Wave SE series, StorEdge, Home Hub | Ethernet / RS485 terminal block | Modbus TCP / RTU (SunSpec) | [SolarEdge.md](SolarEdge.md) |
| [Sol-Ark](SolArk.md) | 5K, 8K, 12K, 15K-2P | RS485 RJ45 / terminal block | Modbus RTU | [SolArk.md](SolArk.md) |
| [SolarMax](Solarmax.md) | SMT 6-15, SP 5000SP string inverters | Wi-Fi / LAN | Modbus TCP | [Solarmax.md](Solarmax.md) |
| [Solarwatt](Solarwatt.md) | Inverter vision one (VSN ONE) | RS485 / Ethernet | Modbus RTU / TCP | [Solarwatt.md](Solarwatt.md) |
| [SolaX](SolaX.md) | X1/X3 Hybrid G4-style inverters | Ethernet / RS485 | Modbus TCP / RTU | [SolaX.md](SolaX.md) |
| [Solinteg](Solinteg.md) | INTEG MHT-(4–50)K | RS485 / Ethernet | Modbus RTU / TCP | [Solinteg.md](Solinteg.md) |
| [Solis / Ginlong](Solis.md) | String and hybrid inverters | Ethernet logger / RS485 | Modbus TCP / RTU | [Solis.md](Solis.md) |
| [Solplanet](Solplanet.md) | ASW 110-125K-LT string inverters | RS485 | Modbus RTU | [Solplanet.md](Solplanet.md) |
| [SRNE](SRNE.md) | ASF/ASP, HYP, HESP, HF/HFP | RS485 | Modbus RTU | [SRNE.md](SRNE.md) |
| [Sungrow](Sungrow.md) | SG Series, SHxxRT, SG350HX | RS485 / Ethernet | Modbus RTU / TCP | [Sungrow.md](Sungrow.md) |
| [Sunmart](Sunmart.md) | VMII, MKSII, Max, MPS, PS, VII (SRNE platform) | RS485 RJ45 | Modbus RTU | [Sunmart.md](Sunmart.md) |
| [Sunwaytech](Sunwaytech.md) | STH 4-12KTL-HT hybrid inverters | RS485 | Modbus RTU | [Sunwaytech.md](Sunwaytech.md) |
| [Vacon](Vacon.md) | Vacon 8000 Solar NXV0010-NXV1200 | RS485 / Ethernet | Modbus RTU / TCP | [Vacon.md](Vacon.md) |
| [Victron Energy](Victron.md) | MultiPlus, MultiPlus-II, Quattro, Cerbo GX | Ethernet / VE.Bus / VE.Direct | MQTT native (Venus OS); VE.Bus via MK3-USB serial (`serial_vebus`, read-only unless writes are enabled) | [Victron.md](Victron.md) |
| [Zetara](Zetara.md) | Inspiration-T hybrid inverter | RS485 / Ethernet | Modbus RTU / TCP | [Zetara.md](Zetara.md) |

### Other Devices

| Manufacturer | Key Models | Interface | Protocol | Guide |
| --- | --- | --- | --- | --- |
| [Cadis](Cadis.md) | AquaVision Control water module | RS485 / Ethernet | Modbus RTU / TCP (stub) | [Cadis.md](Cadis.md) |
| [Epever](Epever.md) | B Series | RS485 | Modbus RTU (not hardware tested) | [Epever.md](Epever.md) |
| [Epsolar](Epsolar.md) | LS-B Series | RS485 | Modbus RTU (not hardware tested) | [Epsolar.md](Epsolar.md) |
| [Lovato Electric](Lovato_Electric.md) | RGK800 | RS485 | Modbus RTU (not hardware tested) | [Lovato_Electric.md](Lovato_Electric.md) |
| [Odenberg](Odenberg.md) | HALO Sorter | RS485 | Modbus RTU (not hardware tested) | [Odenberg.md](Odenberg.md) |
| [Omega](Omega.md) | CN7200,CN7500,CN7600,CN7800 | RS485 | Modbus RTU (not hardware tested) | [Omega.md](Omega.md) |
| [OutBack Power](OutBack_Power.md) | MATE3S | RS485 | Modbus RTU (not hardware tested) | [OutBack_Power.md](OutBack_Power.md) |
| [Schneider](Schneider.md) | ComPacT NSX100-630 circuit breakers with MicroLogic 5/6/7 trip units (SunEzy inverters: no register map) | RS485 (IFM / BSCM) or Ethernet (IFE) | Modbus RTU / TCP | [Schneider.md](Schneider.md) |
| [SEL](SEL.md) | SEL-351A, SEL-710, SEL-735, SEL-751A | RS485 | Modbus RTU (not hardware tested) | [SEL.md](SEL.md) |

### Power / Energy Meters

| Manufacturer | Key Models | Interface | Protocol | Guide |
| --- | --- | --- | --- | --- |
| [ABB B-series](ABB.md) | B21 (`abb_b21`), B23 and B24 (`abb_b23`) energy meters; A41 / A42 (`abb_a41_a42`) and M4M (`abb_m4m`) | RS485 terminal | Modbus RTU | [ABB.md](ABB.md) |
| [Accuenergy](Accuenergy.md) | Acuvim II, IIR, IIE, IIW power quality meters | RS485 terminal / AXM-WEB2 Ethernet | Modbus RTU | [Accuenergy.md](Accuenergy.md) |
| [Acrel](Acrel.md) | DTSD1352-C three-phase DIN-rail energy meter; ACR10R, ADL100, PZ72-E3,P80-E3,PZ96-E3; PZ300 (third-party table); PZ80 single phase; preview-based map for ADL300 | RS485 terminal | Modbus RTU | [Acrel.md](Acrel.md) |
| [Algodue](Algodue.md) | UPM209 three-phase DIN-rail network analyzer | RS485 terminal | Modbus RTU | [Algodue.md](Algodue.md) |
| [Allen-Bradley](Allen_Bradley.md) | PowerMonitor 3000 (partial map) | RS485 | Modbus RTU (not hardware tested) | [Allen_Bradley.md](Allen_Bradley.md) |
| [Anexo](Anexo.md) | EMH LZQJ-XC / DMTZ-XC with Interface Module XC Modbus | RS485 | Modbus RTU | [Anexo.md](Anexo.md) |
| [Baker Hughes](Baker_Hughes.md) | SureSens SDA | RS485 | Modbus RTU (not hardware tested) | [Baker_Hughes.md](Baker_Hughes.md) |
| [BMR](BMR.md) | PLA33RX, PLA33RX E DL network analyzers | RS485 / Ethernet | Modbus RTU | [BMR.md](BMR.md) |
| [Bytronic](Bytronic.md) | By4100, By6150, By8700 | RS485 | Modbus RTU (not hardware tested) | [Bytronic.md](Bytronic.md) |
| [Carlo Gavazzi](CarloGavazzi.md) | EM330 / EM340 / ET330 / ET340, EM24-DIN (maps); EM530 / EM540, EM111 / ET112, EM24 E1 (maps) | RS485 / Ethernet | Modbus RTU | [CarloGavazzi.md](CarloGavazzi.md) |
| [Cewe](Cewe.md) | CDM, Prometer, Prometer 100 | RS485 | Modbus RTU (not hardware tested) | [Cewe.md](Cewe.md) |
| [Chint](Chint.md) | DDSU666, DDSU666-CT single-phase meters; CPS inverters; DSU666,DTSU666 core block; DDSU666-H partial map | RS485 | Modbus RTU | [Chint.md](Chint.md) |
| [Continental Control Systems](Continental_Control_Systems.md) | WattNode | RS485 | Modbus RTU (not hardware tested) | [Continental_Control_Systems.md](Continental_Control_Systems.md) |
| [Delab](Delab.md) | PQM | RS485 | Modbus RTU (not hardware tested) | [Delab.md](Delab.md) |
| [Delta](Delta.md) | DPM 520, DPM 530 | RS485 | Modbus RTU (not hardware tested) | [Delta.md](Delta.md) |
| [DENT Instruments](Dent.md) | PowerScout 3037, PowerScout 3, 18 | RS485 | Modbus RTU (not hardware tested) | [Dent.md](Dent.md) |
| [Dornscheidt (KDK)](Dornscheidt.md) | PRO380 Modbus three-phase meters, KDK3D-100AM43 / KDK3D-06AM43 | RS485 terminal | Modbus RTU | [Dornscheidt.md](Dornscheidt.md) |
| [Eastron](Eastron.md) | SDM120M single-phase energy meter | RS485 terminal | Modbus RTU | [Eastron.md](Eastron.md) |
| [Eaton](Eaton.md) | 93PM, BladeUPS, EM19 M, EM20, EM22-DIN, IQ100 Series / IQ130 / IQ140 / IQ150, IQ250, IQ260, IQ DP 4000, Power Xpert Meter,PXM 1000, PXM2000, PXM3000, PXM4000 | RS485 | Modbus RTU / TCP (not hardware tested) | [Eaton.md](Eaton.md) |
| [EDME](EDME.md) | Genius Mk6 | RS485 | Modbus RTU (not hardware tested) | [EDME.md](EDME.md) |
| [EDMI](EDMI.md) | Atlas MK10, Atlas MK7 | RS485 | Modbus RTU (not hardware tested) | [EDMI.md](EDMI.md) |
| [Electrex](Electrex.md) | Est / Plus, Exa, Flash 96 | RS485 | Modbus RTU (not hardware tested) | [Electrex.md](Electrex.md) |
| [Electro Industries](Electro_Industries.md) | Shark 200 / 200T, Shark 50 | RS485 | Modbus RTU (not hardware tested) | [Electro_Industries.md](Electro_Industries.md) |
| [Electropribor](Electropribor.md) | SHCH 02,72,96,120 | RS485 | Modbus RTU (not hardware tested) | [Electropribor.md](Electropribor.md) |
| [Elmeasure](Elmeasure.md) | Basic Power Meters,Alpha Plus,Omega, Energy Process Monitor, Little Genius Plus, MPS8000,MPU5110, Prepaid 1P,Prepaid 3P | RS485 | Modbus RTU (not hardware tested) | [Elmeasure.md](Elmeasure.md) |
| [Elster](Elster.md) | A110C,A1100, A1140,A1700 (two converter modules) | RS485 | Modbus RTU (not hardware tested) | [Elster.md](Elster.md) |
| [Enerdis](Enerdis.md) | Enerium 100-200, Enerium 30, Enerium 50-150, Enerium Power Monitor 100-200-300 | RS485 | Modbus RTU (not hardware tested) | [Enerdis.md](Enerdis.md) |
| [ENTES](ENTES.md) | EMM, EPM-07, EPR04, ES32, MPR1 Series, MPR60, MPR7 Series | RS485 | Modbus RTU (not hardware tested) | [ENTES.md](ENTES.md) |
| [F&F](FandF.md) | LE-03MQ | RS485 | Modbus RTU (not hardware tested) | [FandF.md](FandF.md) |
| [Farnell](Farnell.md) | iEM3100, iEM3200 (uses an existing protocol) | RS485 | Modbus RTU (not hardware tested) | [Farnell.md](Farnell.md) |
| [Finder](Finder.md) | Series 7E,7E64,7E68,7E78,7E86 | RS485 | Modbus RTU (not hardware tested) | [Finder.md](Finder.md) |
| [Forlong](Forlong.md) | DRS 202M, DRT 301C-II, DRT 301M | RS485 | Modbus RTU (not hardware tested) | [Forlong.md](Forlong.md) |
| [Frako](Frako.md) | EMA1496 | RS485 | Modbus RTU (not hardware tested) | [Frako.md](Frako.md) |
| [GE](GE.md) | EPM 7000 / EPM 7100 | RS485 | Modbus RTU (not hardware tested) | [GE.md](GE.md) |
| [Hager](Hager.md) | EC series: ECR / ECA single-phase, three-phase, CT and triple single-phase meters | RS485 terminal / RJ45 | Modbus RTU | [Hager.md](Hager.md) |
| [HDHK](HDHK.md) | 16-channel AC current/frequency module | RS485 terminal | Modbus RTU | [HDHK.md](HDHK.md) |
| [Herholdt Controls](Herholdt_Controls.md) | ECS, ECSEM,ECSAN,ECSPM, M1PRO,M3PRO | RS485 | Modbus RTU (not hardware tested) | [Herholdt_Controls.md](Herholdt_Controls.md) |
| [Hiking](Hiking.md) | DDS238-1-ZN | RS485 | Modbus RTU (not hardware tested) | [Hiking.md](Hiking.md) |
| [Hobut](Hobut.md) | M550,M560, M553, M850 DC, M850 LTHN, M880 | RS485 | Modbus RTU (not hardware tested) | [Hobut.md](Hobut.md) |
| [Honeywell](Honeywell.md) | EEM230 | RS485 | Modbus RTU (not hardware tested) | [Honeywell.md](Honeywell.md) |
| [I-Real](I_Real.md) | WS0101 | RS485 | Modbus RTU (not hardware tested) | [I_Real.md](I_Real.md) |
| [Inepro](Inepro.md) | PRO380-Mod three-phase energy meter, direct and CT | RS485 terminal | Modbus RTU | [Inepro.md](Inepro.md) |
| [Integra](Integra.md) | Ci1, Ci3, Ri3 | RS485 | Modbus RTU (not hardware tested) | [Integra.md](Integra.md) |
| [Iskra](Iskra.md) | ECS3, MT880,CM-f3e | RS485 | Modbus RTU (not hardware tested) | [Iskra.md](Iskra.md) |
| [Janitza](Janitza.md) | RMU 301-CBM; preview-based maps for B21,B23,B24 | RS485 | Modbus RTU | [Janitza.md](Janitza.md) |
| [Kamstrup](Kamstrup.md) | Multical, Multical Comm Module | RS485 | Modbus RTU (not hardware tested) | [Kamstrup.md](Kamstrup.md) |
| [Kraft](Kraft.md) | FlexKraft Dual, FlexKraft Single | RS485 | Modbus RTU (not hardware tested) | [Kraft.md](Kraft.md) |
| [Larsen & Toubro](Larsen_and_Toubro.md) | ER300P, Quasar, Vega | RS485 | Modbus RTU (not hardware tested) | [Larsen_and_Toubro.md](Larsen_and_Toubro.md) |
| [Legrand](Legrand.md) | EMDX3 multifunction meter 146 69 | RS485 | Modbus RTU | [Legrand.md](Legrand.md) |
| [Lifasa](Lifasa.md) | Master Control Var, MCA PLUS II | RS485 | Modbus RTU (not hardware tested) | [Lifasa.md](Lifasa.md) |
| [LitiOT](LitiOT.md) | LHE34D three-phase meter | RS485 | Modbus RTU (stub, no confirmed register map) | [LitiOT.md](LitiOT.md) |
| [Masibus](Masibus.md) | PM2160-3P3W, PM2160-3P4W | RS485 | Modbus RTU (not hardware tested) | [Masibus.md](Masibus.md) |
| [Meatrol](Meatrol.md) | ME237, ME437 | RS485 | Modbus RTU (not hardware tested) | [Meatrol.md](Meatrol.md) |
| [Metcom](Metcom.md) | MCS301 meter | COM350 / COM450 module | Modbus TCP / RTU (stub) | [Metcom.md](Metcom.md) |
| [Metering Dynamics](Metering_Dynamics.md) | SmartHub | RS485 | Modbus RTU (not hardware tested) | [Metering_Dynamics.md](Metering_Dynamics.md) |
| [Mikro](Mikro.md) | DPM380, DPM680, PFRLCD | RS485 | Modbus RTU (not hardware tested) | [Mikro.md](Mikro.md) |
| [Mitsubishi Electric](Mitsubishi.md) | 9900A UPS | Ethernet | Modbus TCP (not hardware tested) | [Mitsubishi.md](Mitsubishi.md) |
| [National Meter Industries](National_Meter_Industries.md) | Series 3000, Series 4000 | RS485 | Modbus RTU (not hardware tested) | [National_Meter_Industries.md](National_Meter_Industries.md) |
| [Northern Design](Northern_Design.md) | Cube 350, Cube 400, Rail 350, Modbus, MultiCube Modbus, PM390 | RS485 | Modbus RTU (not hardware tested) | [Northern_Design.md](Northern_Design.md) |
| [NZIF](NZIF.md) | SET-4TM | RS485 | Modbus RTU (not hardware tested) | [NZIF.md](NZIF.md) |
| [Obvius](Obvius.md) | A90DC-12 | RS485 | Modbus RTU (not hardware tested) | [Obvius.md](Obvius.md) |
| [Ohio Semitronics](Ohio_Semitronics.md) | WVx,WTx,WMx | RS485 | Modbus RTU (not hardware tested) | [Ohio_Semitronics.md](Ohio_Semitronics.md) |
| [Orno](Orno.md) | OR-WE-514,OR-WE-515 | RS485 | Modbus RTU (not hardware tested) | [Orno.md](Orno.md) |
| [Owen Brothers](Owen_Brothers.md) | OB115, OB418, OB737 | RS485 | Modbus RTU (not hardware tested) | [Owen_Brothers.md](Owen_Brothers.md) |
| [Phoenix Contact](Phoenix_Contact.md) | EEM-EM3xx,EM325,EM355,EM375,EM327,EM357,EM377, EEM-MA,EEM-MA3xx | RS485 | Modbus RTU (not hardware tested) | [Phoenix_Contact.md](Phoenix_Contact.md) |
| [Pilot](Pilot.md) | SPM33 three-phase meter | RS485 | Modbus RTU | [Pilot.md](Pilot.md) |
| [Saci](Saci.md) | AHM1, ANG96, M2DL2, TCIL2 | RS485 | Modbus RTU (not hardware tested) | [Saci.md](Saci.md) |
| [Saia Burgess (SBC)](Saia_Burgess.md) | ALD1, ALE3, AWD3 | RS485 | Modbus RTU (not hardware tested) | [Saia_Burgess.md](Saia_Burgess.md) |
| [SATEC](SATEC.md) | Powermeters | RS485 | Modbus RTU (not hardware tested) | [SATEC.md](SATEC.md) |
| [Schneider Electric](Schneider.md) | CM2000, EM4800, InRow RC, EM6400, EM7290, iEM3000, ION7400, ION7500 / ION7550, ION8800, PM200, PM210, PM5000 / PM5100 / PM5300, PM5500 / PM5560 / PM5580, PM5650 / PM5760, PM8000, Symmetra PX | RS485 | Modbus RTU (not hardware tested) | [Schneider.md](Schneider.md) |
| [Schrack](Schrack.md) | NA96 | RS485 | Modbus RTU (not hardware tested) | [Schrack.md](Schrack.md) |
| [Selec](Selec.md) | EM2M-1P-C-100A, MFM383A-C | RS485 | Modbus RTU (not hardware tested) | [Selec.md](Selec.md) |
| [Siemens](Siemens.md) | SENTRON PAC2200, PAC3200, PAC3220 / PAC3120 and PAC4200 power monitoring devices; SICAM P; map for SEM3 Series | Ethernet | Modbus TCP | [Siemens.md](Siemens.md) |
| [Sinotimer](Sinotimer.md) | DDS578 | RS485 | Modbus RTU (not hardware tested) | [Sinotimer.md](Sinotimer.md) |
| [SmartProcess](SmartProcess.md) | SMARTRAIL X835 | RS485 | Modbus RTU (not hardware tested) | [SmartProcess.md](SmartProcess.md) |
| [Socomec](Socomec.md) | DIRIS A-10, A-20, A14, A-40, A-100 (also with SunSpec), B-10 and Digiware S-135 multifunction meters, Digiware I-31 and U-10/20/30 modules, Masterys and NETYS/ITYS UPS, Multis L40, ATyS aM0 transfer switch controller; Countis E-series, ECi2 and P-series meters; Countis ECi3; Countis E63 (partial map); DIRIS D-30/D-50/D-70 displays (use the module maps) | RS485 / Ethernet / M-Bus | Modbus RTU / TCP, M-Bus | [Socomec.md](Socomec.md) |
| [Tense](Tense.md) | TPM 05 | RS485 | Modbus RTU (not hardware tested) | [Tense.md](Tense.md) |
| [Trinity](Trinity.md) | EM9400, Goblin, Infinity, NF29, PowerPro, Xpert | RS485 | Modbus RTU (not hardware tested) | [Trinity.md](Trinity.md) |
| [Tyco Electronics](Tyco_Electronics.md) | Integra 1630 | RS485 | Modbus RTU (not hardware tested) | [Tyco_Electronics.md](Tyco_Electronics.md) |
| [Ulys](Ulys.md) | MD45 (uses an existing protocol) | RS485 | Modbus RTU (not hardware tested) | [Ulys.md](Ulys.md) |
| [Unbranded (DDM18SD)](Unbranded.md) | DDM18SD,MMD18SD | RS485 | Modbus RTU (not hardware tested) | [Unbranded.md](Unbranded.md) |
| [Veris](Veris.md) | E23, E34, E50, E51, H8035,H8036 | RS485 | Modbus RTU (E23 and E34 partial; not hardware tested) | [Veris.md](Veris.md) |
| [Weidmüller](Weidmueller.md) | Energy Meter 610 (-24, -230, -PB) | RS485 | Modbus RTU | [Weidmueller.md](Weidmueller.md) |
| [YTL](YTL.md) | 5300, DDS353H,5281,5282,5283 | RS485 | Modbus RTU (not hardware tested) | [YTL.md](YTL.md) |
| [Ziegler](Ziegler.md) | Delta Energy | RS485 | Modbus RTU (not hardware tested) | [Ziegler.md](Ziegler.md) |

---

## Common Hardware Reference

### USB to RS485 Adapters (Direct Connection)

| Product | Chipset | Isolation | Protection | Best For |
| --- | --- | --- | --- | --- |
| Generic CH340 USB RS485 | CH340 | ❌ | ❌ | Budget, temporary setups |
| EG4-branded USB RS485 | Varies | ❌ | ❌ | EG4 plug-and-play |
| **DSD TECH SH-U11F** | FTDI | ✅ | TVS, fuse, GND | Sol-Ark, EG4, Deye/Sunsynk — widely endorsed |
| **Waveshare USB TO RS485 (B)** | FT232RNL | ✅ | TVS, fuse | All RS485 devices — recommended for permanent installs |
| **Waveshare USB TO RS485/422** | FT232RNL | ✅ | TVS, 120Ω | Dual-protocol, long cable runs |

### RS485 to Network Serial Bridges (Waveshare)

| Product | Interface | PoE | Isolation | Best For |
| --- | --- | --- | --- | --- |
| **RS485 TO ETH (B)** | Ethernet | ❌ | ✅ | Wired LAN, single inverter |
| **RS485 TO POE ETH (B)** | Ethernet | ✅ | ✅ | Single-cable clean installs |
| **RS485 TO WIFI ETH** | Wi-Fi + Ethernet | ❌ | Partial | Wireless environments |
| **RS232/485 TO WIFI ETH (B)** | Wi-Fi + Ethernet | Optional | ✅ | Mixed RS232/RS485 environments |

> All Waveshare bridges support Modbus TCP gateway mode. Initial IP configuration requires VirCom (Windows). Default IP: `192.168.1.200`.

### CAN Bus Adapters (For Battery BMS)

| Product | Compatibility | Notes |
| --- | --- | --- |
| **Waveshare USB-CAN-A** | CANable-compatible, Linux/macOS/Windows | Open-source firmware; good choice |
| **PEAK PCAN-USB** | Industrial grade, all platforms | Premium option |
| Generic CANable 1.0 | Linux/macOS | Community use, lower cost |

### Victron-Specific Hardware

| Product | Purpose |
| --- | --- |
| **Victron MK3-USB** | VE.Bus (MultiPlus/Quattro) to USB — required, never bypass |
| **Victron VE.Direct to USB** | Per-device cable for MPPT/BMV to USB host |
| **Cerbo GX** | Central GX hub with built-in MQTT; recommended for new Victron installs |

---

## Quick Start

1. Identify your device in the tables above and open its guide
2. Select a hardware interface option:
   - **No hardware needed**: Enphase (LAN API), Victron with Cerbo GX already installed
   - **USB cable only**: Growatt SPF, Sigineer
   - **USB + RS485 adapter**: EG4, Deye/Sunsynk, Sol-Ark, SOK, AOLithium, Growatt (RS485 path)
   - **Ethernet only**: SMA, SolarEdge (Modbus TCP), Fronius, Victron (via GX), Enphase
3. Wire per the pinout table in the guide
4. Follow the [Modbus RTU to MQTT configuration example](https://github.com/BuxtonCalvin/MultiProtocolGateway/wiki/Configuration-Examples#modbus-rtu-to-mqtt) for RS485 devices
5. Set `protocol_version` per the device guide
6. Start the gateway and verify MQTT messages are publishing

---

## General Wiring Tips

- **Always use shielded cable** for RS485 runs longer than 3 meters; standard CAT5e/CAT6 is adequate for shorter runs
- **Termination resistors** (120Ω) should be placed at each physical end of an RS485 bus — most quality adapters include built-in termination
- **Electrical isolation** is strongly recommended in high-power environments — use isolated adapters (Waveshare, DSD SH-U11F)
- **Ferrule crimp connectors** dramatically improve reliability at screw terminals compared to bare wire ends
- **DHCP reservation or static IP** for all network-connected devices (SMA, SolarEdge, Fronius, Victron GX, Enphase IQ Gateway) prevents integration breakage when IPs change
- **Long RS485 runs** (>30m): reduce baud to 9600 bps; use shielded twisted-pair; ensure 120Ω termination at both ends

---

## A/B Wire Reversal

Reversed A/B wiring is the single most common RS485 error across all brands. If you see consistent `ModbusIOException` timeouts with no response:

1. **Swap the A and B wires** at the adapter end (not the inverter end)
2. Re-test

This resolves the majority of "no response" issues and should always be the first debugging step. Especially common with Raspberry Pi RS485 HATs (orientation often inverted vs. USB adapters) and custom-crimped RJ45 cables.

---

## Protocol & Interface Comparison

Every manufacturer is listed. ✅ means the guide describes the interface; ❌ means it is not available or the guide does not document it. A ✅ on a stub describes the hardware only: there is no register map yet.

| Brand | RS485 Direct | Modbus TCP (LAN) | Native MQTT | Local REST API |
| --- | --- | --- | --- | --- |
| [ABB B-series meter](ABB.md) | ✅ | ❌ | ❌ | ❌ |
| [ABB / FIMER](ABB_Fimer.md) | ✅ | ✅ (REACT2, VSN300 / VSN700) | ❌ | ❌ |
| [Accuenergy](Accuenergy.md) | ✅ | ❌ (AXM-WEB2 module, not mapped) | ❌ | ❌ |
| [Acrel](Acrel.md) | ✅ | ❌ | ❌ | ❌ |
| [Afore](Afore.md) | ✅ | ❌ (bridge needed) | ❌ | ❌ |
| [Algodue](Algodue.md) | ✅ | ✅ (Ethernet version, Modbus TCP) | ❌ | ❌ |
| [AlphaESS](AlphaESS.md) | ✅ | ✅ (enable Modbus TCP in the app) | ❌ | ❌ |
| [Ampowr (stub)](Ampowr.md) | ✅ | ✅ (hybrids) | ❌ | ❌ |
| [Anexo](Anexo.md) | ✅ | ❌ | ❌ | ❌ |
| [Angile (stub)](Angile.md) | ✅ | ❌ | ❌ | ❌ |
| [ANT BMS](ANT.md) | ❌ (Bluetooth) | ❌ | ❌ | ❌ |
| [AOLithium](AOLithium.md) | ✅ RS485 + CAN | ❌ | ❌ | ❌ |
| [APsystems](APsystems.md) | ✅ | ✅ | ❌ | ❌ |
| [A-Tronix](A_Tronix.md) | ✅ | ✅ (via bridge or inverter Ethernet) | ❌ | ❌ |
| [Autarco (stub)](Autarco.md) | ✅ | ✅ (hybrids, LAN stick) | ❌ | ❌ |
| [Autel](Autel.md) | ❌ | ✅ (enable the EMS Modbus server, port 502) | ❌ | ❌ |
| [BMR](BMR.md) | ✅ | ✅ (E DL) | ❌ | ❌ |
| [Cadis (stub)](Cadis.md) | ✅ | ✅ | ❌ | ❌ |
| [Carlo Gavazzi](CarloGavazzi.md) | ✅ | ✅ (EM24 E1) | ❌ | ❌ |
| [Chint](Chint.md) | ✅ | ❌ | ❌ | ❌ |
| [Chisage](Chisage.md) | ✅ | ❌ | ❌ | ❌ |
| [Daly](Daly.md) | ❌ (Bluetooth or serial server) | ❌ | ❌ | ❌ |
| [Danfoss](Danfoss.md) | ✅ (ComLynx, not Modbus) | ❌ (EtherLynx over UDP) | ❌ | ❌ |
| [Delta](Delta.md) | ✅ (Delta protocol or SunSpec) | ❌ | ❌ | ❌ |
| [Deye / Sunsynk](Deye_Sunsynk.md) | ✅ | ❌ (bridge needed) | ❌ | ❌ |
| [Diehl AKO (stub)](Diehl_AKO.md) | ✅ (not Modbus) | ❌ | ❌ | ❌ |
| [Dornscheidt](Dornscheidt.md) | ✅ | ❌ | ❌ | ❌ |
| [Dyness (stub)](Dyness.md) | ✅ | ✅ | ❌ | ❌ |
| [Dysun (stub)](Dysun.md) | ✅ | ✅ | ❌ | ❌ |
| [Eastron](Eastron.md) | ✅ | ❌ | ❌ | ❌ |
| [EASUN / ISolar](Easun.md) | ✅ | ❌ | ❌ | ❌ |
| [ECO-WORTHY](EcoWorthy.md) | ✅ | ❌ | ❌ | ❌ |
| [EG4](EG4.md) | ✅ | ❌ | ❌ | ❌ |
| [EnBrilion (stub)](Enbrilion.md) | ✅ | ✅ | ❌ | ❌ |
| [Energreen (stub)](Energreen.md) | ✅ | ✅ | ❌ | ❌ |
| [Enerlution (stub)](Enerlution.md) | ✅ | ❌ | ❌ | ❌ |
| [Enjoypowers (stub)](Enjoypowers.md) | ✅ | ✅ | ❌ | ❌ |
| [Enphase](Enphase.md) | ❌ | ❌ | ❌ | ✅ JSON (IQ Gateway) |
| [ESY](ESY.md) | ✅ | ❌ | ❌ | ❌ |
| [Fairland](Fairland.md) | ✅ | ❌ | ❌ | ❌ |
| [Fortona](Fortona.md) | ✅ | ❌ | ❌ | ❌ |
| [FoxESS](FoxESS.md) | ✅ | ✅ | ❌ | ❌ |
| [Fronius](Fronius.md) | ✅ (GEN24 only) | ✅ | ❌ | ✅ Solar API |
| [GoodWe](GoodWe.md) | ✅ | ✅ (some firmware) | ❌ | ❌ |
| [Gotion](Gotion.md) | ✅ | ✅ (registers not published) | ❌ | ❌ |
| [Growatt](Growatt.md) | ✅ USB + RS485 | ❌ | ❌ | ❌ |
| [Hager](Hager.md) | ✅ | ❌ (bridge needed) | ❌ | ❌ |
| [HDHK](HDHK.md) | ✅ | ❌ | ❌ | ❌ |
| [Huawei](Huawei.md) | ✅ | ✅ | ❌ | ❌ |
| [Hypontech](Hypontech.md) | ✅ | ❌ | ❌ | ❌ |
| [HYXiPower](Hyxipower.md) | ✅ | ❌ | ❌ | ❌ |
| [Inepro](Inepro.md) | ✅ | ❌ | ❌ | ❌ |
| [Itho Daalderop](Itho_Daalderop.md) | ✅ (I²C Modbus Module) | ❌ | ❌ | ❌ |
| [Janitza RMU 301-CBM](Janitza.md) | ✅ | ❌ | ❌ | ❌ |
| [JBD BMS](JBD.md) | ✅ UART / RS485 | ❌ | ❌ | ❌ |
| [JK (Jikong)](JK.md) | ✅ UART / RS485 | ❌ | ❌ | ❌ |
| [Kehua (stub)](Kehua.md) | ✅ | ✅ | ❌ | ❌ |
| [Kostal](Kostal.md) | ❌ | ✅ (port 1502) | ❌ | ❌ |
| [KSTAR](KSTAR.md) | ✅ | ✅ (some models) | ❌ | ❌ |
| [Legrand EMDX3](Legrand.md) | ✅ | ❌ | ❌ | ❌ |
| [LiTime](LiTime.md) | ❌ (Bluetooth) | ❌ | ❌ | ❌ |
| [LitiOT (stub)](LitiOT.md) | ✅ | ❌ | ❌ | ❌ |
| [LuxPower](LuxPower.md) | ✅ | ❌ | ❌ | ❌ |
| [Marstek](Marstek.md) | ✅ | ✅ (via an RS485 to TCP gateway) | ❌ | ❌ |
| [Mastervolt](Mastervolt.md) | ✅ (via ADA-4040PC3) | ❌ | ❌ | ❌ |
| [Mennekes](Mennekes.md) | ✅ | ✅ (Xtra, Premium, Charge Control, or an RS485 to TCP gateway) | ❌ | ❌ |
| [Metcom (stub)](Metcom.md) | ✅ (COM450 module) | ✅ (COM350 module) | ❌ | ❌ |
| [MidTeQ (stub)](MidTeQ.md) | ✅ | ✅ | ❌ | ❌ |
| [Mitsubishi Electric](Mitsubishi.md) | ❌ | ✅ | ❌ | ❌ |
| [Motoma (stub)](Motoma.md) | ✅ (Modbus Card) | ❌ | ❌ | ❌ |
| [Next Power](Next_Power.md) | ❌ (RS-232) | ❌ | ❌ | ❌ |
| [NIBE](Nibe.md) | ✅ (MODBUS 40) | ❌ | ❌ | ❌ |
| [PACE](PACE.md) | ✅ | ❌ | ❌ | ❌ |
| [Pilot](Pilot.md) | ✅ | ❌ | ❌ | ❌ |
| [Power-Sonic (stub)](Power_Sonic.md) | ✅ (model-specific) | ❌ | ❌ | ❌ |
| [PowMr](PowMr.md) | ✅ | ❌ | ❌ | ❌ |
| [Pylon / Pylontech](Pylon.md) | ✅ RS485 / CAN | ❌ | ❌ | ❌ |
| [RAEDIAN](Raedian.md) | ✅ | ❌ | ❌ | ❌ |
| [Regitec (stub)](Regitec.md) | ✅ | ✅ | ❌ | ❌ |
| [Remeha](Remeha.md) | ✅ | ❌ | ❌ | ❌ |
| [Renogy](Renogy.md) | ❌ (Bluetooth or serial server) | ❌ | ❌ | ❌ |
| [Renon Power (stub)](Renon.md) | ✅ RS485 / CAN | ❌ | ❌ | ❌ |
| [Ritar (stub)](Ritar.md) | ✅ | ✅ | ❌ | ❌ |
| [SAV (stub)](SAV.md) | ✅ | ✅ | ❌ | ❌ |
| [Schneider](Schneider.md) | ✅ (IFM or BSCM Modbus SL, even parity) | ✅ (IFE interface) | ❌ | ❌ |
| [Schüco](Schuco.md) | ✅ (Kaco serial) | ❌ (serial server only) | ❌ | ❌ |
| [Seplos](Seplos.md) | ❌ (Bluetooth or serial server) | ❌ | ❌ | ❌ |
| [Siemens](Siemens.md) | ❌ | ✅ (switch the meter from SEAbus TCP to Modbus TCP) | ❌ | ❌ |
| [Sigenergy](Sigenergy.md) | ✅ | ✅ | ❌ | ❌ |
| [Sigineer](Sigineer.md) | ✅ USB | ❌ | ❌ | ❌ |
| [Sinexcel](Sinexcel.md) | ✅ | ❌ | ❌ | ❌ |
| [SMA](SMA.md) | ❌ (add-on only) | ✅ | ❌ | ❌ |
| [Socomec](Socomec.md) | ✅ | ✅ (some models) | ❌ | ❌ |
| [Sofar](Sofar.md) | ✅ | ❌ | ❌ | ❌ |
| [SOK](SOK.md) | ✅ | ❌ | ❌ | ❌ |
| [SolarEdge](SolarEdge.md) | ✅ | ✅ (port 1502) | ❌ | ❌ |
| [Sol-Ark](SolArk.md) | ✅ | ❌ | ❌ | ❌ |
| [SolarMax](Solarmax.md) | ✅ (MaxComm) | ✅ | ❌ | ❌ |
| [Solarwatt](Solarwatt.md) | ✅ | ✅ | ❌ | ❌ |
| [SolaX](SolaX.md) | ✅ | ✅ | ❌ | ❌ |
| [Solinteg](Solinteg.md) | ✅ | ✅ | ❌ | ❌ |
| [Solis / Ginlong](Solis.md) | ✅ | ✅ | ❌ | ❌ |
| [Solplanet](Solplanet.md) | ✅ | ❌ | ❌ | ❌ |
| [SRNE](SRNE.md) | ✅ | ❌ | ❌ | ❌ |
| [Sungrow](Sungrow.md) | ✅ | ✅ (many models) | ❌ | ❌ |
| [Sunmart](Sunmart.md) | ✅ | ❌ | ❌ | ❌ |
| [Sunwaytech](Sunwaytech.md) | ✅ | ❌ | ❌ | ❌ |
| [Sunwoda (stub)](Sunwoda.md) | ✅ | ❌ | ❌ | ❌ |
| [Teltonika](Teltonika.md) | ✅ | ✅ | ❌ | ❌ |
| [Vacon](Vacon.md) | ✅ (OPTC2 board) | ✅ (OPTCI board) | ❌ | ❌ |
| [Victron](Victron.md) | ❌ (MK3-USB required) | ✅ (via GX) | ✅ Venus OS | ✅ VRM API |
| [Voltronic](Voltronic.md) | ✅ | ❌ | ❌ | ❌ |
| [Weidmüller](Weidmueller.md) | ✅ | ❌ | ❌ | ❌ |
| [Zetara](Zetara.md) | ✅ | ✅ (inverter only) | ❌ | ❌ |
