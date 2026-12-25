# P1-BASE v3.1: economy mode for a second reader <!-- omit in toc -->

Design document, 25 December 2026. **Status: designed, simulated and laid out; not built or measured.** Background and tests: [A second reader on a meter without 5 V](second-reader-without-meter-power.md). Everything not mentioned here is as in [design-v3.md](design-v3.md).

## Goal

A second reader in J3 that asks for data all the time keeps getting it when the meter gives no 5 V **and** the CoreInk is off, on the CoreInk's own cell, for weeks instead of days. With 5 V from the meter nothing changes.

Why 3.1 and not 4.0: same connectors, enclosure, firmware interface and CoreInk pins. A v3.0 and a v3.1 can be used interchangeably; the firmware does not need to know which one it is on.

## Circuit

| Part | Function |
|---|---|
| **D8** (1N5819WS) between `V5` and Q3 | the reader's request, which reaches the meter through D7, can no longer leak through Q3's body diode into the dead `V5` rail |
| **D9** (1N5819WS) above R3 | a dead `V5` rail can no longer hold the data line down through R3 |
| **R38** (4.7 kΩ) from the data line to `VS` | light pull-up that is always there; enough for 9600 Bd |
| **R3** 1 kΩ → 1.2 kΩ | R3 and R38 together load the meter's output as much as the single 1 kΩ did |
| **`VS`**, new supply of U1 | from `V5` through **D10**, or from the cell through **Q12** and **D11** (both 1N5819WS) |
| **Q12** (AO3401A), **R40** (1 MΩ), **Q13** (2N7002), **R39** (100 kΩ) | connect the cell only while the reader requests (`EXT_REQ_RAW` high) |
| **U7** (HE61CN3302MR, 3.3 V detector, 1 µA) | pulls Q13's gate low below 3.3 V, so the economy mode cannot drain the cell. The CoreInk cannot guard this: it is off most of the time |
| **Q2** 2N7002 → AO3400A | 2N7002 may need up to 2.5 V at its gate, too close to `VS` = 3.0 V at a nearly empty cell; AO3400A at most 1.45 V |

There is no switch between a "fast" and a "slow" data path. The strong pull-up R3 hangs on `V5`: with 5 V it takes part, without 5 V D9 takes it out of the circuit. The LEDs hang on `V5` too, so they stay dark in the economy mode.

| Situation | `V5` | `VS` | Pull-up | From the cell |
|---|---|---|---|---|
| Meter gives 5 V (DSMR 4/5) | meter | `V5` | R3 and R38 | only the CoreInk's own use |
| No 5 V, CoreInk on | `5V_OUT` | `V5` | R3 and R38 | as v3.0 |
| No 5 V, CoreInk off, reader requests | – | cell | R38 | ≈ 0.75 mA |
| No 5 V, CoreInk off, no request | – | – | – | U7: ≈ 1 µA |

## Simulation

Script `tools/sim/economy_mode.py`, results in [simulation/economy-mode.md](simulation/economy-mode.md). Generic models.

* **Request at the meter** (≥ 4.0 V needed), no 5 V, CoreInk off: 4.5 V with a reader output of 100 Ω (v3.0: 3.8 V) and 4.3 V with 330 Ω (v3.0: 3.1 V). With 1 kΩ it stays too low, 3.65 V: see limits.
* **With 5 V** the request is 4.5–4.6 V, 0.1–0.2 V lower than in v3.0 because of D8.
* **Data at 9600 Bd** in the economy mode: largest edge shift 8 % of a bit, also with a weak meter output, 400 pF per cable and a cell at 3.4 V.
* **Data at 115 200 Bd with 5 V:** as v3.0 (within 6 % of a bit).
* **Data at 115 200 Bd without 5 V** (a fast meter with a 4-wire cable): 21 % with a strong meter output and about 2 m of cable, 45 % with 400 pF. Outside the design goal, but it means that the economy mode can probably be tried on a DSMR 5 meter with a short 4-wire cable.
* **Battery:** ≈ 0.07 Wh per day for the second reader; with the CoreInk's own work about 9 days on the LiPo and 3 weeks with a BatteryBASE (3 × LADDA). R38 = 10 kΩ would give 12 days and 4 weeks, but halves the margin on long cables. This is a choice of one resistor value.

## Board

The routed v3.0 board stays the basis: only the tracks that had to change were routed again (`tools/pcb_v31_place.py`, `tools/route_missing.py`, `tools/pcb_v31_finish.py`). Same outline, connectors, peg holes and LEDs, so the enclosure of v3.0 fits (checked with the 3D models). The new parts sit in space that was free: D11, Q12, U7, Q13, R39 and R40 between J3 and J1, D8 left of the meter jack, D9 on the old place of R6, D10 and R38 in the middle. R6 (not fitted) moved to the right edge.

### Checks

KiCad on GitHub (`.github/workflows/kicad.yml`) checks every push: ERC, DRC with schematic parity, the connections rebuilt from the gerber files alone, and the fit of board, CoreInk and enclosure in 3D. By hand: the pads of every part against the footprint of LCSC, and the highest voltage on every pin against its limit. Reports: [checks/](checks). They found one real mistake: Q13 touched a foot of the lid; it was moved.

A few cosmetic warnings remain (ends of old tracks that go nowhere, one silkscreen distance).

## Extra parts and cost

10 more parts (4 × 1N5819WS, AO3401A, 2N7002, HE61CN3302MR, 4.7 kΩ, 100 kΩ, 1 MΩ; and AO3400A instead of a 2N7002). All were in stock at JLCPCB on 25 December 2026. Together less than € 0.40 per board. New order lines: AO3400A and 1.2 kΩ (basic parts) and HE61CN3302MR (extended part, one loading fee per order).

## Limits

* **A weak request of the second reader** (about 500 Ω or more) still does not reach 4.0 V: the cell is only 3.0–4.2 V, so it cannot help without a converter.
* The second reader needs its own supply: without 5 V from the meter, J3 pin 1 is dead too.
* No supply at all when the cell is below 3.3 V. The CoreInk itself stops earlier or at about the same level.
* U7 is from a small brand; the well-known equivalent XC61CN3302MR has the same function, but check its pin order before replacing it.

## To check on a prototype

1. v3.0 test list ([design-v3.md § 10](design-v3.md#10-open-points-to-verify)) with 5 V: data, request, charging, isolation when the CoreInk is off.
2. 4-wire cable, CoreInk off, second reader requesting: request at TP4 ≥ 4.0 V, reader gets every telegram.
3. Current out of the cell in that state (≈ 0.75 mA expected) and without a request (a few µA).
4. U7: lab supply instead of the cell, slowly down: off at 3.23–3.37 V.
5. A DSMR 2/3 meter with a second reader for a few days.
