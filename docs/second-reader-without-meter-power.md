# A second reader on a meter without 5 V

What we saw on 24 December 2026 when the meter gave no 5 V, why it probably happens, and what to do next. Status: the observations are real, the explanation is calculated, not measured.

## In short

* The CoreInk **as the only reader** works on a meter without 5 V.
* A **second reader** in the lower socket (J3) that asks for data all the time does not work reliably while the CoreInk is off.
* Probable cause: the splitter part of the P1-BASE then has no supply of its own. It has to run on the reader's *data request*, and the P1-BASE draws so much from it that the request at the meter falls below the 4.0 V that DSMR asks for.

## What was tested

Meter: Kaifa, DSMR 5.0, 115 200 Bd. The missing 5 V was imitated with a 4-wire cable: pins 2 to 5 connected, pin 1 (+5 V) and pin 6 (power ground) open. The CoreInk ran on its own LiPo (about 3.9 V). Firmware v2.0.0-rc.14.

| Set-up | Time | 5 V pin | Result |
|---|---|---:|---|
| 4 wires, straight on the meter, only the CoreInk | 23:19, 23:30, 23:32 | 0.70–0.77 V | all three read and uploaded |
| 4 wires, straight on the meter, SmartEVSE in J3 | about 23:50, 23:52 | 0.35 V | the CoreInk read well; the SmartEVSE did not get its data continuously |
| 6 wires, straight on the meter, SmartEVSE in J3 | from 23:56 | 4.92 V | the CoreInk reads and charges |

Notes:

* Three readings are a good sign, not an endurance test. A real DSMR 2/3 meter (9600 Bd, a telegram every 10 s) has not been tested.
* The set-up in the second row is derived from the time and the user's report; the firmware does not upload whether a reader is in J3. That the SmartEVSE missed data was seen by the user, not measured.
* A 4-wire cable through an active splitter (IUNGO) gave restarts of the CoreInk on battery. That is a different problem, not explained by this document.

## Why the only reader works

The CoreInk switches on for a reading and then feeds the P1-BASE from its own 5 V output (`5V_OUT`). The request is strong (4.7 V at the meter, simulated) and the data path has its supply. After the reading everything goes off, which is fine: nobody needs data then.

## Why the second reader probably does not

A second reader asks continuously, also in the 14 of 15 minutes that the CoreInk is off. Then neither the meter nor the CoreInk supplies `V5`:

1. The reader's request reaches the meter through D7, and also pushes current back into `V5` through Q3.
2. With only that light load the request can be high enough, so the meter starts to send.
3. As soon as the meter pulls the data line low, R3 (1 kΩ to `V5`) draws up to 5 mA; when the line is high, the two LEDs draw current. All of it now comes out of the reader's request output.
4. The request at the meter drops below 4.0 V. The meter may then stop, after which the load disappears and it can start again: data with interruptions, not a continuous stream.

Simulated level of the request at the meter, with a reader that gives 5.0 V ([`tools/sim/second_reader.py`](../tools/sim/second_reader.py), DC, generic models, LED branches approximated):

| Output resistance of the reader's request | Light load [V] | Data line low [V] | Data line high, LEDs on [V] |
|---:|---:|---:|---:|
| 1 Ω | 4.62 | 4.19 | 4.33 |
| 100 Ω | 4.47 | **3.77** | 4.01 |
| 330 Ω | 4.17 | **3.06** | **3.48** |
| 1 kΩ | **3.48** | **2.01** | **2.66** |
| 2.2 kΩ | **2.68** | **1.53** | **2.08** |

Bold: below 4.0 V. So only a reader with an almost ideal 5 V request output has enough. The earlier simulation (docs/simulation § 2) had only the light load, and was therefore too optimistic for this case. What the SmartEVSE's output can deliver is not known. Many meters accept less than 4.0 V, so this can differ per meter and per reader.

Other possible causes that are not ruled out: a reader that needs the 5 V of pin 1 (J3 pin 1 has none here; the SmartEVSE sensor box gets 12 V from the charging station, so this is unlikely for that one), and the thinner ground of the 4-wire cable (only pin 3).

## How to prove it

With the 4-wire cable, a reader in J3 and the CoreInk **off**, measure with a scope or multimeter:

| Where | Expected if this explanation is right |
|---|---|
| TP4 (`METER_REQ`) | below 4.0 V, or dipping while the meter sends |
| TP2 (`V5`) | about the same as TP4, dipping along |
| TP5 (`EXT_DATA_OUT`) | data with gaps |
| Request output of the reader, unplugged and plugged in | the drop gives its output resistance |

A test without instruments: put USB on the CoreInk. If the second reader then gets its data without gaps, also between two readings, the missing supply is the cause.

## Solutions

| Solution | For | Against |
|---|---|---|
| Use a cable with 5 V where the meter has it | nothing to change; the normal case for DSMR 4 and 5 | does not help with an old meter |
| An active splitter with its own supply before the P1-BASE | works now, in principle | extra box and adapter; the combination still has to be tested |
| USB adapter on the CoreInk | no change to board or firmware (see below) | needs a socket |
| Keep the CoreInk on without USB | firmware only | on batteries it is empty too soon |
| Next board: less load on `V5` when only the reader feeds it (R3 much higher at 9600 Bd, LEDs off) | few parts, no battery use | still depends on the reader's output |
| Next board: feed `V5` from the battery while a reader asks | does not depend on the reader | with R3 = 1 kΩ about 7 mA from the LiPo all day (≈ 175 mAh per day), so only together with a much higher R3 |

### Why a USB adapter should be enough

From the [CoreInk schematic](https://m5stack.oss-cn-shenzhen.aliyuncs.com/resource/docs/schematic/Core/coreink/coreink_sch.pdf) (M5Stack): USB 5 V drives the gate of the power switch directly (D19, R51 to Q5; about 2.9 V with R33). Q5 then holds Q4 on, Q4 enables the 5 V converter (`PS_EN`, U5), and that feeds `5V_OUT` through D11. The firmware can only hold the switch on (GPIO12 through D14), not switch it off against USB. So with USB, `5V_OUT` stays on while the CoreInk is in deep sleep between readings.

After the drops of D11 and the P1-BASE's own diode about 4.4 V is left for the request at the meter: an estimate, above 4.0 V but with less margin than the 4.71 V simulated earlier, which assumed 5.0 V at `5V_OUT`. Not yet tried with a second reader.

**Advice:** measure first. Until then, state that the P1-BASE supports a second reader only on meters that supply 5 V. Whether a hardware change is worth it depends on how many homes have both an old meter without 5 V and a second reader that has to run all the time.
