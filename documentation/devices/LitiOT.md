# LitiOT Meters - MQTT Integration Guide

> **Supported Models:** LHE34D three-phase direct-connect meter, 3x230/400 V, 5(80) A (`litiot_lhe34d`)  
> **Protocol:** Modbus RTU over RS485  
> **Status:** Stub only. No public Modbus register map was found (searched December 2026)

---

## Table of Contents

1. [What Was Found](#1-what-was-found)
2. [Why No Map Is Reused](#2-why-no-map-is-reused)
3. [Contributing a Map](#3-contributing-a-map)
4. [Source Documents](#4-source-documents)

---

## 1. What Was Found

- The LHE34D is an energy meter, not a battery.
- Eniris states that the Litiot LHE34D is a white label of the Chint DTSU666 for Afore, with RS485 A on terminal 24 and B on terminal 25.
- Livoltek sells a meter with the same model number and lists 1200 to 38400 baud.

---

## 2. Why No Map Is Reused

MPG reuses another vendor's map only when a second source confirms the register layout. Only Eniris states the equivalence, and MPG has no DTSU666 for Afore map (`chint_ddsu666` is the single-phase DDSU666, a different layout).

---

## 3. Contributing a Map

If you own one, follow [Analyze.md](../usage/Analyze.md): create a protocol and a scraper, run the Live Analysis tool, and compare the values with the device display. A vendor register document is welcome as a pull request.

---

## 4. Source Documents

- [Eniris, Litiot](https://docs.eniris.io/en/Controller/Devices/Energy-meter/Litiot)
- [Livoltek LHE34D](https://cl.livoltek.com/en/product/new-energy-meter-three-phase-2/)
- `protocols/litiot/litiot_lhe34d.json`
