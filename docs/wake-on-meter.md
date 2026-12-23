# Switching the module on when the meter is plugged in

Study for a next version (23 December 2026). Nothing here has been built or measured yet. Source for the CoreInk: its schematic (M5Stack, `coreink_sch.pdf`); component names below with "CoreInk" are from that drawing. It shows the CP2104 version; newer CoreInks have a CH9102.

## Problem

In the first test of the P1-BASE v3 the module was off when it was plugged into the meter, and it stayed off until its next round, up to 15 minutes later. Firmware can only soften this: it stays on for 10 minutes when the meter disappears (needforheat-p1-reader-firmware#35). A module that is really off needs hardware.

## What can switch a CoreInk on

The CoreInk's main switch is a P-channel MOSFET (CoreInk Q4) from the cell to `PS_EN`, the enable of its 5 V boost converter. Its gate, `PWR_TRIG`, has a 100 kΩ pull-up to the cell, and is pulled low by:

| Source | Path |
|---|---|
| Firmware, to stay on | GPIO12 → D14 → Q5 |
| USB | USB 5 V → D19 → Q5 |
| Power button | D6 |
| Alarm of the clock (BM8563) | INT → D13 |

**None of these is on the bus** (GND, BAT, 5V_IN, 5V_OUT, RST, 3V3, G13, G14, G18, G21, G22, G23, G25, G26, G34, G36) or on the header at the top edge.

## Options

| | Option | Verdict |
|---|---|---|
| A | A short 3.0 V pulse on the bus pin `3V3`, taken from the cell, when the meter's 5 V appears | **most promising**, see below |
| B | Meter 5 V on `5V_IN` | **does not work**: `5V_IN` sits behind CoreInk D8, so it does not reach Q5, and the boost converter stays disabled. It would also make the meter carry the CoreInk's whole load, and USB would flow out to the meter |
| C | `RST` | does not work: only resets an ESP32 that already has power |
| D | A small controller on the P1-BASE that sets the alarm of the CoreInk's clock over I²C (the clock always runs from the cell) | rejected: the I²C pull-ups and the ESD diodes go to the CoreInk's 3V3, so this lifts that rail half way while it is off. That is what hangs the ESP32 (design-v3.md § 4.8) |
| E | A wire or contact to the power button | rejected: means opening every CoreInk |
| F | Deep sleep instead of off, while the ESP32's low-power core looks at G36 | firmware only, but the boost and buck converters and the P1-BASE (R3, R37) stay powered: a few mA by estimate, so days instead of weeks on battery. Useful at most to stretch the 10 minutes |
| G | A later design with its own ESP32 (decision D1) | best place for it: the meter's 5 V directly on a wake-up pin |

## Option A: a pulse on 3V3

The ESP32 starts as soon as 3V3 is there. Its firmware then makes GPIO12 high, which switches the CoreInk's own supply on; that takes over and the pulse can end.

```
BAT ──► LDO 3.0 V, blocks reverse current ──► bus 3V3
              ▲ EN
VMETER ─ C ───┼─── R ─ GND       (about 1.5 s after the meter's 5 V appears)
              └─ diode to GND    (for the negative edge)
```

About five small parts, for example 1 µF and 1 MΩ. The LDO must have a low input current while off (it is on the cell all the time), a real block against current from 3V3 to BAT, and an enable input that tolerates the meter's 5 V.

### Three supplies at once

The rule: **the meter only gives the signal, the energy comes from the cell.** No new path connects the meter, USB and the BatteryBASE.

| Situation | What happens |
|---|---|
| USB connected | The CoreInk is already on (USB holds Q5), its 3V3 is 3.2 V, higher than 3.0 V: the LDO gives nothing. Nothing touches `5V_IN`, so USB cannot flow to the meter, nor the meter to USB |
| BatteryBASE charging the cell | The pulse takes a short peak from the cell, as every round does. The BatteryBASE's charger only sees a slightly lower voltage. Who charges stays a firmware decision (one charger at a time) |
| Meter charging the cell | Not possible at that moment: P1 charging only starts after the firmware has read the meter |
| Another P1 reader draws from the meter | No extra load on the meter: the signal takes microamps |
| Cell (almost) empty | The LDO cannot make 3 V: no start, or a start that fails. Needs a lower limit for the cell voltage (about 3.4 V), so it does not end in a half start |
| DSMR 2/3 | No 5 V, so no signal: the next round or the power button, as now |
| Loose plug, power cut | At most one start per rise; C first has to discharge again |

### What the firmware has to do

* Recognise the start: power-on, no alarm, button not pressed, meter voltage on G36. Then read the meter at once (now such a start opens the menu).
* **A module that is not paired yet switches off again without touching the screen**, so the QR code of the manual stays: with the pairing code already on it, the participant would miss the manual, and its 15 minutes would run. The same for a module that was switched off on purpose.
* Make GPIO12 high as the first thing at start; the pulse must last longer than the start of the ESP32.

### To find out first

1. **Does it start this way?** Bench test, no new board needed: CoreInk off, on its cell, and 3.0 V (limited to 500 mA) on 3V3 for 2 s. 3V3 is also on the header at the top edge.
2. How long does the pulse have to be (time until GPIO12 is high)?
3. How much current flows back through the CoreInk's 3.3 V converter into its 5 V rail (C19, C31, `5V_OUT`)? This decides the size of the LDO.
4. 20 to 50 starts in a row, also with a half-discharged rail: never a hang, as seen in December 2026.
5. The choice of the LDO, a simulation, and room on the board.

## Side finding: the open meter input reads 0.5 V

Without a meter the firmware read 0.51 V on G36. Probably the reverse leakage of D2 (BAT54C, from `5V_OUT`), about 0.3 µA through the 1.68 MΩ divider; it is ten times more visible since the dividers became ten times more high-ohmic (decision D14), and grows with temperature. Harmless, but "no meter" needs a limit well above it: 3.0 V in the firmware. Option A needs a signal that ignores it too.
