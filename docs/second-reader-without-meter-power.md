# A second reader on a meter without 5 V

What we saw on 24 December 2026 when the meter gave no 5 V, why it probably happens, and what to do next. Status: the observations are real, the explanation is calculated, not measured.

## In short

* The CoreInk **as the only reader** works on a meter without 5 V.
* A **second reader** in the lower socket (J3) that asks for data all the time does not work reliably while the CoreInk is off.
* Probable cause: the splitter part of the P1-BASE then has no supply of its own. It has to run on the reader's *data request*, and the P1-BASE draws so much from it that the request at the meter falls below the 4.0 V that DSMR asks for.

## What was tested

Meter: Kaifa, DSMR 5.0, 115 200 Bd. The missing 5 V was imitated with a 4-wire cable: pins 2 to 5 connected, pin 1 (+5 V) and pin 6 (power ground) open. The CoreInk ran on its own LiPo (about 3.9 V). Firmware v2.0.0-rc.14.

| Set-up | 5 V pin | Result |
|---|---:|---|
| 4 wires, straight on the meter, only the CoreInk | 0.70–0.77 V | three readings, all read and uploaded |
| 4 wires, straight on the meter, SmartEVSE in J3 | 0.35 V | the CoreInk read well; the SmartEVSE did not get its data continuously |
| 6 wires, straight on the meter, SmartEVSE in J3 | 4.92 V | the CoreInk reads and charges |

Notes:

* Three readings are a good sign, not an endurance test. A real DSMR 2/3 meter (9600 Bd, a telegram every 10 s) has not been tested.
* The set-up in the second row is derived from the user's report; the firmware does not upload whether a reader is in J3. That the SmartEVSE missed data was seen by the user, not measured.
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
| Next board: an economy mode for the splitter part, fed from the battery | about € 0.30–0.60 per board, readers stay buffered (see below) | new layout; only for 9600 Bd meters |
| Next board: connect data and request straight through | no energy at all | the readers are no longer separated: a faulty or unpowered second reader can disturb the line |

### Why a USB adapter should be enough

From the [CoreInk schematic](https://m5stack.oss-cn-shenzhen.aliyuncs.com/resource/docs/schematic/Core/coreink/coreink_sch.pdf) (M5Stack): USB 5 V drives the gate of the power switch directly (D19, R51 to Q5; about 2.9 V with R33). Q5 then holds Q4 on, Q4 enables the 5 V converter (`PS_EN`, U5), and that feeds `5V_OUT` through D11. The firmware can only hold the switch on (GPIO12 through D14), not switch it off against USB. So with USB, `5V_OUT` stays on while the CoreInk is in deep sleep between readings.

After the drops of D11 and the P1-BASE's own diode about 4.4 V is left for the request at the meter: an estimate, above 4.0 V but with less margin than the 4.71 V simulated earlier, which assumed 5.0 V at `5V_OUT`. Not yet tried with a second reader.

## What it costs in energy, and what is achievable

Estimate for a reader that asks all day, the CoreInk off between its rounds. Calculated, not measured.

With the present board the splitter part draws about 6 mA at 5 V while a reader asks:

| Part | Current |
|---|---:|
| R3 (1 kΩ pull-up): the data line is low when idle, so this flows all the time | ≈ 4.7 mA |
| Request input of the meter (modelled as 4.7 kΩ) | ≈ 1 mA |
| LEDs during telegrams, logic, gate resistors | ≈ 0.3 mA |

R3 is low-ohmic for the fast edges of 115 200 Bd. DSMR 2/3 meters send at 9600 Bd (104 µs per bit): 10 kΩ with about 1 nF gives τ ≈ 10 µs, which is enough.

| Design | Energy for the second reader per day | LiPo only | LiPo + BatteryBASE (3 × LADDA) |
|---|---:|---:|---:|
| 1. Present circuit, fed from the battery by a 5 V converter (85 %) | 0.85 Wh | 1.5 days | 4 days |
| 2. As 1, R3 = 10 kΩ, LEDs off | 0.23 Wh | 4–5 days | 11 days |
| 3. As 2, fed straight from the LiPo, and the reader's request passed on without load | 0.04 Wh | 11 days | 27 days |
| 4. Data and request connected straight through | 0 | 16 days | 38 days |

Assumptions: LiPo 390 mAh (1.44 Wh); about 2 Wh useful from a set of LADDA cells (from a run of the living room module); 0.09 Wh per day for the CoreInk's own readings and an upload every 3 hours, in every row.

## Which meters this is about

P1 ports come in three electrical variants ([dsmr-info, `dsmr-p1-specs.csv`](https://github.com/energiegedrag-nl/dsmr-info/blob/main/dsmr-p1-specs.csv)). In the specifications, no 5 V always goes together with 9600 Bd:

| DSMR version | Contacts | 5 V from the meter | Speed | Mode of design 3 | Share of checked meters |
|---|---|---|---|---|---:|
| 2.x and 3.0 | 4 (6P4C) | none | 9600 Bd, 7E1 | economy | 6.5 % (0.47 million) |
| 4.x | 6 (6P6C) | up to 100 mA | 115 200 Bd, 8N1 | as now | 29 % (2.1 million) |
| 5.x | 6 (6P6C) | up to 250 mA | 115 200 Bd, 8N1 | as now | 63 % (4.6 million) |
| not known | | | | | 1.4 % (0.1 million) |

So design 3 is meant to serve all three. The hardware looks at whether there is 5 V, not at the speed. The only combination it does not serve is 115 200 Bd without 5 V: a DSMR 4 or 5 meter with a 4-wire cable, a broken 5 V contact or a splitter that does not pass the 5 V on. The CoreInk still reads such a meter; the second reader needs a 6-wire cable then.

The shares are our own count from the public population decisions of 2017–2025 in [`dsmr-e-meters-populations.csv`](https://github.com/energiegedrag-nl/dsmr-info/blob/main/dsmr-e-meters-populations.csv): the latest known size of every checked population, 7.25 million meters. They are an indication: the sizes are from different years, the newest meters are missing, and meters that have been replaced since are still included. The last two make the real share of DSMR 2/3 lower rather than higher, except for the meters of unknown version (at most 8 % together). Grid operators are replacing meters that communicate over 2G, which includes many DSMR 3 models, so the share keeps falling. How many of these homes also have a second reader is not known.

## Sketch of design 3: the economy mode

Not drawn or simulated yet. With 5 V from the meter or the CoreInk nothing changes. Without it:

| Change | Extra parts |
|---|---|
| R3 in series with a Schottky diode and connected to the strong supply only (meter or `5V_OUT`), plus 10 kΩ to the splitter's own supply | 1 diode, 1 resistor |
| The splitter's own supply comes from the strong supply, or from `BAT` while the reader asks (`EXT_REQ`) | 2 diodes, 1 PMOS, 1 NMOS, 2 resistors |
| Q3 back to back with a second PMOS, and Q5 only active with the strong supply: the reader's request goes to the meter through D7 and nothing leaks into `V5` | 1 PMOS, 1 NMOS, 1–2 resistors |
| Cut-off when the cell is nearly empty: the CoreInk is off most of the time and cannot guard it | 1 voltage detector, 1 capacitor, 1 resistor |

The LEDs hang on the strong supply, so they stay dark in this mode.

* **Cost:** about 14 parts, € 0.30–0.60 per board. All but the voltage detector are basic parts already on the board; the detector probably adds one extended-part fee per order (€ 1.50–3). The real cost is the new layout and a prototype order: about € 95 for 5 boards at the prices in the [README](../README.md), without shipping and VAT.
* **Space:** the board is full; expect a partial re-route.
* **Only for 9600 Bd.** 10 kΩ is too slow for 115 200 Bd (8.7 µs per bit). A DSMR 5 meter with a 4-wire cable therefore cannot test this mode; use a DSMR 2/3 meter or a simulated signal.
* **The reader's request must be strong enough for the meter** after the drop of D7 (light load in the table above: up to a few hundred ohms).

**Advice:** measure first. Until then, state that the P1-BASE supports a second reader only on meters that supply 5 V. For a home that needs both, use a USB adapter on the CoreInk. Do not make a new board for this alone, but take design 3 along if a next version is made anyway. Whether that is worth it depends on how many homes have both an old meter without 5 V and a second reader that has to run all the time.
