"""SPICE checks of the P1-BASE v3 circuit (ngspice, shipped with KiCad).

Run:  python tools/sim/run_sims.py      (needs numpy and matplotlib)
Writes plots and a summary to docs/simulation/.

The models are generic approximations (VDMOS/diode parameters close to the
datasheets, a behavioural Schmitt trigger). They are good enough to check
levels, timing margins and inrush, not to predict exact waveforms.
"""
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ngspice  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "docs", "simulation")
os.makedirs(OUT, exist_ok=True)

MODELS = """
.model N2N7002 VDMOS(Vto=1.8 Kp=0.25 Rd=1.2 Rs=0.3 Rg=10 Cgs=22p Cgdmax=12p Cgdmin=2p Cjo=15p Is=1e-14)
.model PAO3401 VDMOS(pchan Vto=-0.9 Kp=8 Rd=0.02 Rs=0.01 Rg=5 Cgs=550p Cgdmax=150p Cgdmin=40p Cjo=120p Is=1e-12)
.model DBAT54 D(Is=2e-7 N=1.04 Rs=2.5 Cjo=10p)
.model D5819 D(Is=3e-6 N=1.1 Rs=0.05 Cjo=110p)
.model DTVS D(Is=1e-12 N=1.2 Rs=0.2 Cjo=60p Bv=6.4 Ibv=1m)
.subckt LVC14 a y vcc
* behavioural Schmitt inverter: VT+ / VT- scale with VCC (typ. values TI SN74LVC1G14)
Bq yi 0 V = v(y) > v(vcc)/2 ? ( v(a) > 0.55*v(vcc) ? 0 : v(vcc) ) : ( v(a) < 0.33*v(vcc) ? v(vcc) : 0 )
Ro yi y 25
Co y 0 3p
Ci a 0 4p
.ends
.subckt LVC17 a y vcc
* behavioural Schmitt buffer (non-inverting), thresholds as LVC14 (TI SN74LVC1G17)
Bq yi 0 V = v(y) > v(vcc)/2 ? ( v(a) < 0.33*v(vcc) ? 0 : v(vcc) ) : ( v(a) > 0.55*v(vcc) ? v(vcc) : 0 )
Ro yi y 25
Co y 0 3p
Ci a 0 4p
.ends
"""

BAUD = 115200
TB = 1 / BAUD


def uart_pwl(byts, t0=20e-6, inverted=True, vhi=1.0):
    """PWL control voltage for the meter's output transistor: 1 = transistor on (line low)."""
    bits = []
    for b in byts:
        bits += [0] + [(b >> i) & 1 for i in range(8)] + [1]  # start, data LSB first, stop
    # idle = mark = 1. P1 is inverted: mark -> transistor ON -> line low
    pts = [(0, 1)]
    t = t0
    for bit in bits:
        on = bit if inverted else 1 - bit
        pts.append((t, pts[-1][1]))
        pts.append((t + 50e-9, on))
        t += TB
    pts.append((t + 20e-6, 1))
    s = " ".join(f"{p[0]:.9g} {p[1] * vhi:g}" for p in pts)
    return s, t + 20e-6


def sim_data_path():
    pwl, tend = uart_pwl([0x2F, 0x55])  # "/" starts a telegram, 0x55 = alternating bits
    results = {}
    cases = [("strong meter output (transistor 20 ohm)", "Rm mdrv 0 20", "1k", "50p"),
             ("weak meter output (opto, 4 mA, slow)", "Gm p1raw_m 0 cur='4m*v(ctl)'\nRm mdrv 0 1g", "1k", "50p"),
             ("strong meter, existing reader 10k pull-up, 2 m cable", "Rm mdrv 0 20", "10k", "100p")]
    fig, axs = plt.subplots(len(cases), 1, figsize=(10, 9), sharex=True)
    for ax, (label, meter, rpu_reader, ccable) in zip(axs, cases):
        weak = "opto" in label
        net = f"""* data path
{MODELS}
Vctl ctl 0 PWL({pwl})
V5 v5 0 4.7
{'* weak opto: current-limited sink with 2 us rise' if weak else ''}
{'Bdrv mdrv 0 V=0' if weak else 'Sm p1raw_m mdrv ctl 0 swm'}
{meter}
.model swm SW(Vt=0.5 Vh=0.1 Ron=1 Roff=1e9)
Ccab_m p1raw_m 0 50p
Rcab_m p1raw_m p1raw 0.2
Cesd3 p1raw 0 35p
R2 p1raw p1data 100
R3 p1data v5 1k
XU1 p1data splitdrv v5 LVC14
* U4: Schmitt buffer (74LVC1G17) at the CoreInk's 3.3 V, fed from U1's output, drives G13
V3 coreink3v3 0 3.3
XU4 splitdrv g13 coreink3v3 LVC17
Cg13 g13 0 6p
* LED1 + R7 load on U1 output (R7 fed from VLED = V5 at full brightness)
R7 v5 led1a 2.2k
DLED led1a splitdrv DLEDM
.model DLEDM D(Is=1e-20 N=1.8 Rs=10)
* LED2 + R20 via Q11 on the same output, worst case: the reader requests (EXT_REQ_G at 3.6 V)
R20 v5 led2a 2.2k
DLED2 led2a led2k DLEDM
M11 led2k vreqg splitdrv N2N7002
Vreqg vreqg 0 3.6
* splitter
M2 extfet splitdrv 0 N2N7002
R5 extfet extout 47
Cesd4 extout 0 35p
Rcab_r extout rdr 0.3
Ccab_r rdr 0 {ccable}
Rpu_r rdr vrdr {rpu_reader}
Vrdr vrdr 0 3.3
"""
        if weak:
            net = net.replace("Gm p1raw_m 0 cur='4m*v(ctl)'", "Bm p1raw_m 0 I=4m*v(ctlf)\nRf ctl ctlf 1k\nCf ctlf 0 2n")
        d = ngspice.run(net, f"tran 20n {tend:.6g}")
        t = d["time"] * 1e6
        ax.plot(t, d["p1raw"], label="P1 data at J2 pin 5", lw=0.9)
        ax.plot(t, d["g13"], label="G13 (ESP32 RX)", lw=0.9)
        ax.plot(t, d["rdr"], label="existing reader input (J3 pin 5)", lw=0.9)
        ax.set_title(label, fontsize=9)
        ax.set_ylabel("V")
        ax.grid(alpha=0.3)
        # timing: compare G13 edges to ideal bit edges
        results[label] = edge_stats(d["time"], d["g13"], d["rdr"], d["p1raw"])
    axs[0].legend(fontsize=7, loc="upper right")
    axs[-1].set_xlabel("time [µs]")
    fig.suptitle("P1 data path at 115 200 Bd: bytes 0x2F 0x55")
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "data-path.png"), dpi=110)
    plt.close(fig)
    return results


def edge_stats(t, g13, rdr, raw):
    def widths(v, th):
        hi = v > th
        idx = np.nonzero(np.diff(hi.astype(int)))[0]
        if len(idx) < 3:
            return None
        w = np.diff(t[idx]) / TB
        return w
    w13 = widths(g13, 1.6)
    wr = widths(rdr, 1.65)
    out = {"min_low_P1_V": float(raw.min()), "G13_high_V": float(g13.max())}
    for name, w in (("G13", w13), ("reader", wr)):
        if w is None:
            out[name] = "no edges"
            continue
        err = np.abs(w - np.round(w)) * 100
        out[name + "_max_bit_error_pct"] = round(float(err.max()), 2)
    return out


def sim_request():
    rows = []
    cases = [
        ("DSMR 5, CoreInk requests (G26 high)", 5.0, 5.0, 3.3, 0.0),
        ("DSMR 5, existing reader requests", 5.0, 5.0, 0.0, 5.0),
        ("DSMR 5, both request", 5.0, 5.0, 3.3, 5.0),
        ("DSMR 5, nobody requests", 5.0, 5.0, 0.0, 0.0),
        ("DSMR 2/3, CoreInk on, requests", 0.0, 5.0, 3.3, 0.0),
        ("DSMR 2/3, CoreInk off, reader requests", 0.0, 0.0, 0.0, 5.0),
        ("DSMR 5, CoreInk off, reader requests", 5.0, 0.0, 0.0, 5.0),
        ("DSMR 5, reader requests with weak 4.5 V output (1 k)", 5.0, 5.0, 0.0, 4.5),
    ]
    for label, vmeter, v5out, g26, vreq in cases:
        v3 = 3.3 if v5out > 0 else 0.0  # the CoreInk's 3V3 is on exactly when its 5V_OUT is
        net = f"""* request
{MODELS}
Vm vmeter 0 {vmeter}
Vo c5vout 0 {v5out}
D2a vmeter v5 DBAT54
D2b c5vout v5 DBAT54
* power-off isolation: Q13 / Q15 feed the G36 / G34 dividers only while the CoreInk's 3V3 is on
V3 c3v3 0 {v3}
M13 vmsw q13g vmeter PAO3401
R35 vmeter q13g 100k
M12 q13g c3v3 0 N2N7002
R21 vmsw g36 100k
R22 g36 0 68k
C3 v5 0 1u
Rload_v5 v5 0 20k
M3 metreq reqgate v5 PAO3401
R10 reqgate v5 100k
M4 reqgate reqen 0 N2N7002
Vg26 g26 0 {g26}
R11 g26 reqen 1k
R12 reqen 0 100k
Vrd rdrsrc 0 {vreq}
Rrd rdrsrc extreqraw 1k
R16 extreqraw extreq 100
R13 extreq extreqg 2.2k
R14 extreqg 0 15k
M5 reqgate extreqg 0 N2N7002
D7 extreq metreq D5819
M15 extreqsw q15g extreq PAO3401
R36 extreq q15g 100k
M14 q15g c3v3 0 N2N7002
R18 extreqsw g34 47k
R19 g34 0 68k
R9 metreq 0 100k
R8 metreq j2p2 47
* meter request input: 1 mA at 5 V
Rmeter j2p2 0 4.7k
"""
        d = ngspice.run(net, "op")
        rows.append((label, float(d["j2p2"][0]), float(d["g34"][0]), float(d["g36"][0])))
    return rows


def d7_leak(leaks_uA=(10, 20, 40, 60, 80), r13=2.2e3, r14=15e3, others=()):
    """No reader on J3, our request high: D7's reverse leakage flows into EXT_REQ, which R13+R14 and `others` (other
    resistances from EXT_REQ to GND) hold low. Returns EXT_REQ_G for each leakage current (DC, linear; Q5 turns on
    above its threshold, 1.0 to 2.5 V)."""
    g = 1 / (r13 + r14) + sum(1 / x for x in others)
    return [(i, i * 1e-6 / g * r14 / (r13 + r14)) for i in leaks_uA]


ESP_CLAMP = ".model DCLAMP D(Is=1e-14 N=1.05 Rs=50)"


def sim_offstate():
    """CoreInk switched off, P1-BASE powered by the meter: how much current flows from our nets into the ESP32's pins,
    and how far does that lift the CoreInk's unpowered 3V3 rail? Each bus pin that we drive is modelled as the ESP32's
    protection diode to its 3V3 rail (G36, G34; G13 is driven by U4, whose output is high-impedance when unpowered:
    74LVC Ioff). The switched-off rail is a resistive load `rleak`: its real value is unknown; the user measured a slow
    decay (5-10 s from 3.2 V), so it is high-ohmic. Circuits: v3 of November 2026 (dividers fed directly), option A
    (dividers fed through Q13 / Q15) and option C (dividers 10x more high-ohmic, no switches), with and without the
    bleeder R37."""
    rows = []
    cases = [("DSMR 5 meter 5.0 V, reader idle", 5.0, 0.0),
             ("DSMR 5 meter 5.5 V, reader idle", 5.5, 0.0),
             ("DSMR 5 meter 5.0 V, reader requests", 5.0, 5.0),
             ("DSMR 5 meter 5.5 V, reader requests", 5.5, 5.0),
             ("battery only (no meter supply), reader idle", 0.0, 0.0),
             ("battery only (no meter supply), reader with its own supply requests", 0.0, 5.0)]
    for label, vmeter, vreq in cases:
        for cname, gated, bleeder, highohm in CIRCUITS:
            res = {}
            for rleak in (100e3, 1e6):
                d = ngspice.run(offstate_net(vmeter, vreq, gated, bleeder, rleak, highohm=highohm), "op")
                res[rleak] = (float(d["r3v3"][0]), float(d["vi36#branch"][0]) * 1e6,
                              float(d["vi34#branch"][0]) * 1e6)
            rows.append((label, cname, res[100e3], res[1e6]))
    return rows


CIRCUITS = [("v3 Nov 2026 (ungated)", False, False, False),
            ("A: gated, no R37", True, False, False),
            ("A: gated + R37 4k7", True, True, False),
            ("C: high-ohmic, no R37", False, False, True),
            ("C: high-ohmic + R37 4k7", False, True, True)]


def offstate_net(vmeter, vreq, gated, bleeder, rleak, crail=None, highohm=False):
    """Netlist of the off state (see sim_offstate); `crail` adds the rail capacitance at 3.3 V for a transient.
    highohm: option C, R21/R22 1M/680k and R18/R19 470k/680k (with 100 nF on G34), R14 15k, no switches."""
    r14 = "15k" if (gated or highohm) else "20k"
    r21, r22, r18, r19 = ("1Meg", "680k", "470k", "680k") if highohm else ("100k", "68k", "47k", "68k")
    feed36 = "M13 vmsw q13g vmeter PAO3401\nR35 vmeter q13g 100k\nM12 q13g r3v3 0 N2N7002" if gated \
        else "Rsw36 vmeter vmsw 1m"
    feed34 = "M15 extreqsw q15g extreq PAO3401\nR36 extreq q15g 100k\nM14 q15g r3v3 0 N2N7002" if gated \
        else "Rsw34 extreq extreqsw 1m"
    net = f"""* off state
{MODELS}
{ESP_CLAMP}
Vm vmeter 0 {vmeter}
Rmload vmeter 0 10k
{feed36}
R21 vmsw g36div {r21}
R22 g36div 0 {r22}
C6 g36div 0 100n
Vi36 g36div g36 0
Dc36 g36 r3v3 DCLAMP
Vrd rdrsrc 0 {vreq}
Rrd rdrsrc extreqraw 1k
R16 extreqraw extreq 100
R13 extreq extreqg 2.2k
R14 extreqg 0 {r14}
{feed34}
R18 extreqsw g34div {r18}
R19 g34div 0 {r19}
{'C13 g34div 0 100n' if highohm else ''}
Vi34 g34div g34 0
Dc34 g34 r3v3 DCLAMP
Rleak r3v3 0 {rleak:g}
{'R37 r3v3 0 4.7k' if bleeder else ''}
{f'Crail r3v3 0 {crail:g} IC=3.3' if crail else ''}
"""
    return net


def sim_battery_on(eff_boost=0.85, eff_buck=0.9, vbat=3.8, t_on=20.0, cycles_per_day=144):
    """Battery only: no meter supply (DSMR 2/3, or a meter whose P1 port gives no power), the CoreInk on its LiPo
    (charged by a BatteryBASE), requesting a telegram. The P1-BASE then runs on the CoreInk's 5V_OUT (boost from the
    cell) through D2; the bleeder R37 and the G26 drive on its 3V3 (buck after the boost). Returns the P1-BASE's load
    per state of the P1 data line and per LED setting, and the worst case per day."""
    rows = []
    for line, sw in (("meter holds the data line low (idle)", 1), ("data line released (high)", 0)):
        for leds, vled in (("LEDs full", "v5"), ("LEDs off (U5)", "0")):
            net = f"""* battery only, CoreInk on
{MODELS}
.model DLEDM D(Is=1e-20 N=1.8 Rs=10)
.model swm SW(Vt=0.5 Vh=0.1 Ron=20 Roff=1e9)
Vo c5vout 0 5.0
D2b c5vout v5 DBAT54
C3 v5 0 1u
* data input: meter output transistor, R2, R3; U1 as an ideal Schmitt inverter (output low when P1_DATA is high)
Vsw ctl 0 {sw}
Sm p1raw 0 ctl 0 swm
R2 p1raw p1data 100
R3 p1data v5 1k
Bu1 splitdrv 0 V = v(p1data) > 0.55*v(v5) ? 0 : v(v5)
* LED1 from VLED (= V5 at full brightness, 0 when U5 switches VLED off)
Rvled vled {vled} 0.1
R7 vled led1a 2.2k
DLED1 led1a splitdrv DLEDM
* request: G26 high (3.3 V from the CoreInk), Q4 -> Q3 -> R8 -> meter request input (1 mA at 5 V)
V3 c3v3 0 3.3
R11 c3v3 reqen 1k
R12 reqen 0 100k
M4 reqgate reqen 0 N2N7002
R10 reqgate v5 100k
M3 metreq reqgate v5 PAO3401
R9 metreq 0 100k
R8 metreq j2p2 47
Rmeter j2p2 0 4.7k
* LED dimmer supply (U6, U5, R33, R34): 0.1 mA (design-v3.md section 6)
Idim v5 0 0.1m
* on the CoreInk's 3V3: the bleeder R37 (U4 is static CMOS)
R37 c3v3 0 4.7k
"""
            d = ngspice.run(net, "op")
            i5 = float(-d["vo#branch"][0])
            i3 = float(-d["v3#branch"][0])
            i_bat = (5.0 * i5 + 3.3 * i3 / eff_buck) / eff_boost / vbat
            rows.append((line, leds, i5 * 1e3, i3 * 1e3, i_bat * 1e3))
    per_day = {k: max(r[4] for r in rows if r[1] == k) * t_on / 3600 * cycles_per_day
               for k in ("LEDs full", "LEDs off (U5)")}
    return rows, per_day


def sim_poweroff(crail=22e-6, rleak=1e6, tend=60.0):
    """Transient: the CoreInk switches off at t = 0 with its 3V3 rail at 3.3 V (rail capacitance `crail`, an assumed
    value), DSMR 5 meter at 5.5 V and a requesting reader. Does the rail fall to 0?"""
    out = []
    fig, ax = plt.subplots(figsize=(9, 4))
    for cname, gated, bleeder, highohm in CIRCUITS:
        d = ngspice.run(offstate_net(5.5, 5.0, gated, bleeder, rleak, crail, highohm), f"tran 10m {tend} uic")
        t, v = d["time"], d["r3v3"]
        below = np.nonzero(v < 0.6)[0]
        out.append((cname, float(v[-1]), float(t[below[0]]) if len(below) else None))
        ax.plot(t, v, label=cname)
    ax.axhline(0.6, color="k", ls="--", lw=0.8, label="0.6 V (ESP32 EN / rail must fall below)")
    ax.set_xlabel("time after power-off [s]"); ax.set_ylabel("CoreInk 3V3 [V]"); ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
    ax.set_title(f"CoreInk off, meter 5.5 V, reader requests (rail {crail * 1e6:.0f} µF, {rleak / 1e3:.0f} kΩ load)",
                 fontsize=9)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "power-off.png"), dpi=110)
    plt.close(fig)
    return out


def sim_softstart():
    net = f"""* charger soft start
{MODELS}
* meter supply: 5 V, 0.5 ohm
Vm vsrc 0 5
Rsrc vsrc vmeter 0.5
C1 vmeter 0 1u
C2 vmeter 0 100n
M6 chgin chggate vmeter PAO3401
R23 chggate vmeter 100k
C7 chggate chgin 22n
R24 chggate chgdrv 47k
M7 chgdrv chgen 0 N2N7002
Vg25 g25 0 PWL(0 0 1m 0 1.001m 3.3)
R25 g25 chgen 1k
R26 chgen 0 100k
C8 chgin 0 10u
* TP4056: draws 120 mA once its input is above 4 V
Bchg chgin 0 I = v(chgin) > 4.0 ? 0.12 : 0
"""
    d = ngspice.run(net, "tran 1u 8m")
    t = d["time"] * 1e3
    i = (5.0 - d["vmeter"]) / 0.5 * 1e3
    fig, ax = plt.subplots(2, 1, figsize=(9, 5), sharex=True)
    ax[0].plot(t, d["vmeter"], label="VMETER")
    ax[0].plot(t, d["chgin"], label="CHG_IN")
    ax[0].set_ylabel("V"); ax[0].legend(fontsize=8); ax[0].grid(alpha=0.3)
    ax[1].plot(t, i, color="C3", label="current from the meter")
    ax[1].axhline(260, color="k", ls="--", lw=0.8, label="DSMR 5 fold-back threshold (260 mA)")
    ax[1].set_ylabel("mA"); ax[1].set_xlabel("time [ms]"); ax[1].legend(fontsize=8); ax[1].grid(alpha=0.3)
    fig.suptitle("Switching on P1 charging (G25 high at 1 ms)")
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "charger-soft-start.png"), dpi=110)
    plt.close(fig)
    return float(i.max())


def sim_reversed():
    """Crossed cable: meter 5 V arrives on our pin 6 (GND), meter GND on our pin 1."""
    net = f"""* crossed cable, meter ground floats at -5 V relative to our ground
{MODELS}
Vm 0 mgnd 5
* our J2: pin1 <- meter GND, pin2 <- meter data (OC, on), pin5 <- meter request input (4.7k)
Rp1 mgnd j2p1 0.1
Moc j2p2 1 mgnd N2N7002
Voc 1 mgnd 5
Rreq j2p5 mgnd 4.7k
* our side, CoreInk on battery, 5V_OUT present
Vo c5vout 0 5
M1 j2p1 q1g vmeter PAO3401
R1 q1g 0 10k
D1 0 vmeter DTVS
C1 vmeter 0 1u
D2a vmeter v5 DBAT54
D2b c5vout v5 DBAT54
R21 vmeter g36 100k
R22 g36 0 68k
Desd5a j2p2 e5 DTVS
Desd5b 0 e5 DTVS
R8 j2p2 metreq 47
R9 metreq 0 100k
D7 extreq metreq D5819
R18 extreq g34 47k
R19 g34 0 68k
Desd3a j2p5 e3 DTVS
Desd3b 0 e3 DTVS
R2 j2p5 p1data 100
R3 p1data v5 1k
"""
    d = ngspice.run(net, "op")
    return {k: float(d[k][0]) for k in ("vmeter", "metreq", "p1data", "g36", "extreq") if k in d} | {
        "I_meter_mA": float(-d.get("vm#branch", [0])[0] * 1e3)}


def sim_led_dimmer():
    """LED dimmer (U5 PCA9633 LED0 -> Q10 -> Q9 -> VLED) at the 190 Hz group PWM, both LEDs lit."""
    period = 1 / 190.0
    res = []
    fig, ax = plt.subplots(2, 1, figsize=(9, 5), sharex=True)
    for duty in (1.0, 0.5, 0.1, 0.02, 0.0):
        if duty >= 1.0:
            src = "DC 3.3"
        elif duty <= 0.0:
            src = "DC 0"
        else:
            src = f"PULSE(0 3.3 0 1u 1u {duty * period - 2e-6} {period})"
        net = f"""* LED dimmer, duty {duty}
{MODELS}
.model DLEDG D(Is=1e-20 N=1.8 Rs=10)
V5 v5 0 5
V3 v3led 0 3.3
* U5 LED0, totem pole (OUTDRV = 1, INVRT = 1: high = LEDs on)
Vu u5 0 {src}
Ru u5 led_dim 25
R34 v3led led_dim 100k
M10 vled_g led_dim 0 N2N7002
R33 v5 vled_g 100k
M9 vled vled_g v5 PAO3401
* LED1 green (R7 2k2, next to J2) and LED2 green (R20 2k2, next to J3), each switched on by its own circuit
R7 vled a1 2.2k
D1 a1 0 DLEDG
R20 vled a2 2.2k
D2 a2 0 DLEDG
"""
        d = ngspice.run(net, f"tran 2u {2 * period}")
        t = d["time"]
        i_led = (d["vled"] - d["a1"]) / 2.2e3 * 1e3
        m = t >= period
        integ = np.trapezoid if hasattr(np, "trapezoid") else np.trapz
        avg = float(integ(i_led[m], t[m]) / (t[m][-1] - t[m][0]))
        frac = float(integ((d["vled"][m] > 2.5).astype(float), t[m]) / (t[m][-1] - t[m][0]))
        rise = None
        if 0 < duty < 1:
            # time from the rising PWM edge at t = period until VLED is above 4.5 V
            idx = np.where((t >= period) & (d["vled"] > 4.5))[0]
            rise = float((t[idx[0]] - period) * 1e6) if len(idx) else float("nan")
        res.append((duty, avg, frac, rise))
        if duty in (0.5, 0.1):
            ax[0].plot(t * 1e3, d["vled"], label=f"VLED, duty {duty:.0%}", lw=0.9)
            ax[1].plot(t * 1e3, d["led_dim"], label=f"LED_DIM (U5 LED0), duty {duty:.0%}", lw=0.9)
    ax[0].set_ylabel("V"); ax[0].legend(fontsize=8, loc="upper right"); ax[0].grid(alpha=0.3)
    ax[1].set_ylabel("V"); ax[1].set_xlabel("time [ms]"); ax[1].legend(fontsize=8, loc="upper right"); ax[1].grid(alpha=0.3)
    fig.suptitle("LED dimmer: group PWM 190 Hz")
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "led-dimmer.png"), dpi=110)
    plt.close(fig)
    return res


def main():
    lines = ["# Simulation results", "",
             "Generated by `tools/sim/run_sims.py` with ngspice (KiCad 10). Generic models: check levels and margins, "
             "not exact waveforms.", ""]
    dp = sim_data_path()
    lines += ["## 1. Data path at 115 200 Bd", "", "![data path](data-path.png)", "",
              "| Case | Lowest level at J2 pin 5 [V] | G13 high [V] | Max bit-width error G13 [%] | Max bit-width error reader [%] |",
              "|---|---:|---:|---:|---:|"]
    for k, v in dp.items():
        lines.append(f"| {k} | {v['min_low_P1_V']:.2f} | {v['G13_high_V']:.2f} | {v.get('G13_max_bit_error_pct', v.get('G13'))} | "
                     f"{v.get('reader_max_bit_error_pct', v.get('reader'))} |")
    rq = sim_request()
    lines += ["", "## 2. Data request levels (DC)", "",
              "DSMR: the request must be ≥ 4.0 V to make the meter send. The existing reader is modelled as 5 V behind "
              "1 kΩ (a weak request output) and the meter's request input as 1 mA at 5 V (4.7 kΩ).", "",
              "| Case | Request at meter (J2 pin 2) [V] | ≥ 4.0 V? | G34 [V] | G36 [V] |", "|---|---:|:---:|---:|---:|"]
    for label, vreq, g34, g36 in rq:
        ok = "– (idle)" if "nobody" in label else ("yes" if vreq >= 4.0 else "**no** (see note)")
        lines.append(f"| {label} | {vreq:.2f} | {ok} | {g34:.2f} | {g36:.2f} |")
    v_off = next(v for label, v, _, _ in rq if "CoreInk off" in label)
    lines += ["", "Note: with a DSMR 2/3 meter and the CoreInk off the BASE has no supply, so the reader's request only "
              f"reaches the meter through D7 (passive path). With the weak 1 kΩ reader modelled here that gives ≈ {v_off:.1f} V, "
              "below 4.0 V; a reader with a stiff 5 V output gives ≈ 4.6 V. With the CoreInk on, the active path "
              "(Q5 → Q3) restores the full level. Known limitation, see design-v3.md § 4.4 (D7); to be measured with "
              "real readers and DSMR 2/3 meters (design-v3.md § 10, items 6 and 7)."]
    lines += ["", "D7 leakage with no reader on J3 and our request high (reverse biased D7, about 4.7 V): the leakage "
              "flows into EXT_REQ, held low only by R13+R14 and R18+R19. If EXT_REQ_G reaches Q5's threshold "
              "(2N7002: 1.0 to 2.5 V), Q5 keeps Q3 on after G26 goes low and the request latches. R13 = 2.2 kΩ and "
              "R14 = 20 kΩ keep EXT_REQ_G under 1.0 V up to about 60 µA (a 1N5819WS-class Schottky leaks a few µA "
              "at 25 °C, doubling about every 10 °C). Test on the prototype: no reader, pulse G26, warm D7 to about "
              "60 °C, check that TP4 (METER_REQ) drops.", "",
              "Since December 2026 the G34 divider (R18 + R19) is fed through Q15 and is only there while the "
              "CoreInk's 3V3 is on (power-off isolation, section 6). With the CoreInk off only R13 + R14 hold EXT_REQ "
              "low, so R14 went from 20 kΩ to 15 kΩ: EXT_REQ_G stays under 1.0 V up to about 65 µA in both states. "
              "Q5's gate still gets 0.87 × the reader's request.", "",
              "| D7 leakage [µA] | CoreInk on: R13 2.2k / R14 15k, R18+R19, R36 [V] | CoreInk off: R13 2.2k / R14 15k only [V] "
              "| before (16 Nov): R14 20k, R18+R19 always [V] | first values R13 10k / R14 100k [V] |",
              "|---:|---:|---:|---:|---:|"]
    for (i, v_on), (_, v_off), (_, v_prev), (_, v_old) in zip(
            d7_leak(others=(115e3, 100e3)), d7_leak(), d7_leak(r14=20e3, others=(115e3,)),
            d7_leak(r13=10e3, r14=100e3, others=(115e3,))):
        lines.append(f"| {i} | {v_on:.2f} | {v_off:.2f} | {v_prev:.2f} | {v_old:.2f} |")
    ipk = sim_softstart()
    lines += ["", "## 3. Switching on P1 charging", "", "![soft start](charger-soft-start.png)", "",
              f"Peak current drawn from the meter: **{ipk:.0f} mA** (DSMR 5 fold-back starts at 260 mA; "
              "the steady state is the 120 mA charge current plus the rest of the board)."]
    rv = sim_reversed()
    lines += ["", "## 4. Crossed (1-to-6) cable", "", "Meter powered, cable crossed, CoreInk on battery.", "",
              "| Node | Value |", "|---|---:|"]
    for k, v in rv.items():
        lines.append(f"| {k} | {v:.3f} |")
    ld = sim_led_dimmer()
    lines += ["", "## 5. LED dimmer", "", "![LED dimmer](led-dimmer.png)", "",
              "U5 (PCA9633) LED0 at the 190 Hz group PWM switches VLED through Q10 and Q9 (design-v3.md § 4.7). "
              "Without U5 (variant without dimming) LED_DIM sits at 3.3 V through R34: the 100 % row.", "",
              "| Group PWM duty | Average current LED1 (green) [mA] | Fraction of time VLED > 2.5 V | VLED rise time to 4.5 V [µs] |",
              "|---:|---:|---:|---:|"]
    for duty, avg, frac, rise in ld:
        lines.append(f"| {duty:.0%} | {avg:.3f} | {frac:.3f} | {'-' if rise is None else f'{rise:.0f}'} |")
    off = sim_offstate()
    lines += ["", "## 6. CoreInk switched off: back-feed into its 3V3 rail", "",
              "After a power-off the CoreInk's 3V3 rail (bus pin 3V3, the ESP32's supply) is unpowered and has almost no "
              "load: it decays in 5–10 s. Any current that the P1-BASE pushes into an ESP32 pin flows through the "
              "pin's protection diode into that rail and can hold it partly up; an ESP32 whose rail and EN do not fall "
              "below about 0.6 V may hang or latch half on at the next power-on (design-v3.md § 12, finding A). "
              "Model: the ESP32 pins G36 and G34 as protection diodes to the rail, the rail as a resistive load "
              "(100 kΩ and 1 MΩ: its real value is unknown, but the slow decay says it is high-ohmic). G13 is driven "
              "by U4 (74LVC1G17 on the CoreInk's 3V3): unpowered, its output is high-impedance (Ioff), so no current "
              "is modelled there. The reader's request is 5 V behind 1 kΩ.", "",
              "| Case | Circuit | 3V3 rail, 100 kΩ load [V] | I into G36 [µA] | I into G34 [µA] | 3V3 rail, 1 MΩ load [V] |",
              "|---|---|---:|---:|---:|---:|"]
    for label, cname, (v100, i36, i34), (v1m, _, _) in off:
        lines.append(f"| {label} | {cname} | {v100:.2f} | {i36:.1f} | {i34:.1f} | {v1m:.2f} |")
    po = sim_poweroff()
    lines += ["", "**Gating alone is not enough.** Q12 and Q14 take their gate from the very rail they protect, so "
              "the switch-off is a loop: while back-fed current holds the rail above the 2N7002's threshold, Q14 (or "
              "Q12) stays on and keeps feeding it. Without R37 the solver finds that state (≈ 1.7 V, the rows "
              "\"gated, no R37\" with a requesting reader, or with 1 MΩ). With R37 it cannot exist: both dividers "
              "together can push at most ≈ 0.1 mA into the rail, which R37 turns into ≤ 0.5 V, below the "
              "2N7002's minimum threshold (1.0 V), so the switches open and the rail falls to 0. **R37 is "
              "therefore part of the isolation, not an option.**", "",
              "![power-off](power-off.png)", "",
              "Transient: the CoreInk switches off at t = 0 (rail capacitance 22 µF and load 1 MΩ are assumptions; "
              "the real rail decayed in 5–10 s without the P1-BASE).", "",
              "| Circuit | 3V3 after 60 s [V] | Time to fall below 0.6 V [s] |", "|---|---:|---:|"]
    for cname, vend, t06 in po:
        lines.append(f"| {cname} | {vend:.2f} | {'never' if t06 is None else f'{t06:.2f}'} |")
    lines += ["", "**Option C**: no switches, but R21/R22 1 MΩ / 680 kΩ (G36) and R18/R19 470 kΩ / 680 kΩ "
              "(G34) with 100 nF on G34, R14 15 kΩ, plus R37. A few µA still reach the pins of a switched-off CoreInk, "
              "but only while a source feeds a divider: G36 only while the meter supplies power, G34 only while a "
              "reader requests. R37 turns that into 20–60 mV, far below 0.6 V, and the rail falls as fast as with "
              "option A. Without R37 the rail would still sit at 0.3–1.8 V. C needs two small parts on the board "
              "(R37 and the G34 capacitor) instead of seven, and has no loop."]
    lines += ["", "With R37 the rail falls with a time constant of 4.7 kΩ × the rail capacitance (0.1 s for 22 µF) "
              "and the bleeder also absorbs leakage that is not modelled (D2's reverse current into 5V_OUT, U4's "
              "Ioff). R37 costs 0.70 mA while the CoreInk is on."]
    bat, per_day = sim_battery_on()
    lines += ["", "## 7. Battery only: CoreInk LiPo + BatteryBASE, no power from the P1 port", "",
              "A DSMR 2/3 meter (or any meter whose P1 port gives no power), with the CoreInk on its own cell, which a "
              "BatteryBASE (3 × AAA) charges. With the CoreInk **off**, the P1-BASE is unpowered: V5 only comes from "
              "the CoreInk's 5V_OUT and VMETER is 0, so nothing feeds the G36 divider. Only a reader with its own "
              "supply that requests can feed the G34 divider (section 6, rows 'battery only'). The cell then only "
              "sees the TP4056's reverse current (< 2 µA, datasheet).", "",
              "With the CoreInk **on** and requesting a telegram, the P1-BASE runs on 5V_OUT (boost from the cell, "
              "85 % assumed) and on its 3V3 (buck, 90 % assumed); cell at 3.8 V:", "",
              "| P1 data line | LEDs | From 5V_OUT [mA] | From 3V3 [mA] | From the cell [mA] |",
              "|---|---|---:|---:|---:|"]
    for line, leds, i5, i3, ib in bat:
        lines.append(f"| {line} | {leds} | {i5:.2f} | {i3:.2f} | {ib:.1f} |")
    lines += ["", "A DSMR 2/3 meter sends a telegram every 10 s, so the CoreInk is on for about 20 s per reading. "
              f"Worst case per day at one reading every 10 minutes: **{per_day['LEDs full']:.1f} mAh** (data line held "
              "low all the time; LED1 is dark then, so the LED setting does not change the worst case). While the line "
              "is released, the LEDs at full brightness add 1.3 mA; without meter power U5 loses its setting whenever "
              "the CoreInk switches off, so the firmware must write it at every wake-up to keep them off. The "
              "CoreInk itself uses about 0.4 mAh per reading (≈ 58 mAh per day, design-v3.md § 6). Most of the "
              "P1-BASE's share is the 1 kΩ pull-up R3 while the meter holds its line low; R37 adds 0.7 mA at 3.3 V."]
    with open(os.path.join(OUT, "README.md"), "w", encoding="utf8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    print("done")


if __name__ == "__main__":
    main()
