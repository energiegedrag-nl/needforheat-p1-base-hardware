"""Request level at the meter with a second reader in J3, no meter 5 V and the CoreInk off: see
docs/second-reader-without-meter-power.md. DC only; the LED branches are approximations. Run: python tools/sim/second_reader.py
"""
import ngspice
import run_sims as r


def go(rs, state, vreq=5.0, rm=4700):
    load = {'light':'Rl v5 0 20k',
          # telegram bit with the meter's output on: line held low through R3; LEDs off
          'low':'Rl v5 0 20k\nR3 v5 dl 1k\nVl dl 0 0.2',
          # line high: R3 idle; U1 out low: LED1 and LED2 on through their resistors (about 1.4 mA each at 4.7 V)
          'high':'Rl v5 0 20k\nRa v5 a 2k\nDa a 0 DLEDX\nRb v5 b 2k\nDb b 0 DLEDX\n.model DLEDX D(IS=1e-18 N=1.9 RS=10)'}[state]
    net = f"""* req
{r.MODELS}
{load}
C3 v5 0 1u
M3 metreq reqgate v5 PAO3401
R10 reqgate v5 100k
M5 reqgate extreqg 0 N2N7002
Vrd rdrsrc 0 {vreq}
Rrd rdrsrc extreqraw {rs}
R16 extreqraw extreq 100
R13 extreq extreqg 2.2k
R14 extreqg 0 15k
D7 extreq metreq D5819
R18 extreq g34 470k
R19 g34 0 680k
R9 metreq 0 100k
R8 metreq j2p2 47
Rmeter j2p2 0 {rm}
"""
    d = ngspice.run(net, "op")
    return float(d['j2p2'][0]),float(d['v5'][0])


print("reader's source resistance [ohm]: request at the meter [V] with light load, data line low, data line high")
for rs in (1, 100, 330, 1000, 2200):
    print(rs, *(f"{go(rs, state)[0]:.2f}" for state in ("light", "low", "high")))
