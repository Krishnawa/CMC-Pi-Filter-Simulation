"""Run all simulations of the 32 V input filter with KiCad's own ngspice.

Steps (see ../README.md):
  1. kicad-cli exports the SPICE netlist of ../input_filter.kicad_sch
     to sim/input_filter.cir  (done by run_all.sh)
  2. this script (run inside the KiCad flatpak python, which ships
     libngspice + numpy) takes that netlist unchanged except for the
     analysis line / small variant edits, runs every case and stores the
     waveforms in sim/results/*.npz plus a numeric summary in results.json
  3. plot_results.py (host python + matplotlib) draws the figures

    flatpak run --command=python org.kicad.KiCad sim/run_sims.py
"""
import json, os, re, sys, time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ngspice_shared import NgSpice

RES = os.path.join(HERE, "results")
os.makedirs(RES, exist_ok=True)
BASE = open(os.path.join(HERE, "input_filter.cir")).read()
LIB = os.path.join(os.path.dirname(HERE), "models", "input_filter.lib")
FSW = 1.46e6
ng = NgSpice()
# optional arguments select sections, e.g.  run_sims.py ac tran_base parts ring cm
# (no argument = everything); results are merged into results.json
SEL = set(sys.argv[1:])
want = lambda k: not SEL or k in SEL
RJ = os.path.join(RES, "results.json")
summary = json.load(open(RJ)) if SEL and os.path.exists(RJ) else {}

DAMP = "XCD1 VBUCK GNDF CDAMP_47U"             # optional CD1 (excluded in schematic)


IDEAL_MODELS = ("CMC_1MH_1A", "C_22U_50V", "C_10U_50V", "L_1U_3A")   # test setup stays real
# The supply side is the CISPR 25 conducted-emission bench: supply -> artificial network
# (5 uH / 50 ohm, one per line) -> 200 mm harness -> 0 V ammeter VDUT1 -> board.
# I(VDUT1) = current drawn by the board, V(LISNP)/V(LISNN) = the two AN measuring ports.


def variant(analysis, extra=(), derated=False, no_cmc=False, en=None, ideal=False, v1=None, swap=None,
            no_filter=False):
    s = re.sub(r"^\.(tran|ac|op|dc|noise)\b.*$", analysis, BASE, flags=re.M)
    if derated:
        s = s.replace("C_22U_50V\n", "C_22U_50V_DERATED\n").replace("C_10U_50V\n", "C_10U_50V_DERATED\n")
    if ideal:   # every real part replaced by its parasitic-free version (cable unchanged)
        s = re.sub(r"\b(%s)$" % "|".join(IDEAL_MODELS), r"\1_IDEAL", s, flags=re.M)
    for old, new in (swap or {}).items():
        s = re.sub(r"\b%s$" % old, new, s, flags=re.M)
    if no_filter:  # no CMC, no pi filter: the buck pulses go straight into the harness
        no_cmc = True
        s = re.sub(r"^XL1 (\S+) (\S+) \S+$", r"RL1 \1 \2 1u", s, flags=re.M)
        s = re.sub(r"^XC[12] .*$", "", s, flags=re.M)
    if no_cmc:  # pi filter alone: choke replaced by two short links
        s = re.sub(r"^XFL1 (\S+) (\S+) (\S+) (\S+) \S+$", r"RFL1A \1 \2 1u\nRFL1B \3 \4 1u", s, flags=re.M)
    if en:
        s = re.sub(r"^(VEN1 EN 0) PWL\(.*\)\s*$", r"\1 PWL( %s )" % en, s, flags=re.M)
    if v1:
        s = re.sub(r"^(V1 \S+ 0) PWL\(.*\)\s*$", r"\1 PWL( %s )" % v1, s, flags=re.M)
    s = s.replace("\n.end", "\n" + "\n".join(extra) + "\n.end")
    return s


def run(netlist):
    ng.load(netlist)
    ng.run()
    return ng.vectors()


# ------------------------------------------------------------------ AC
AC = ".ac dec 200 100 200Meg"
ac_cases = {
    "base": dict(),
    "ideal": dict(ideal=True),
    "pi_only": dict(no_cmc=True),
    "no_filter": dict(no_filter=True),
    "damped": dict(extra=[DAMP]),
    "derated": dict(derated=True),
    "derated_damped": dict(derated=True, extra=[DAMP]),
}
if want("ac"):
    summary["ac"] = {}
    for name, kw in ac_cases.items():
        v = run(variant(AC, **kw))
        f = v["frequency"].real
        zout = v["vbuck"] - v["gndf"]                 # V per 1 A injected = output impedance
        isup = v["vdut1#branch"]                       # board input current per 1 A of buck current
        np.savez(os.path.join(RES, f"ac_{name}.npz"), f=f, zout=zout, isup=isup,
                 lisnp=v["lisnp"], lisnn=v["lisnn"])  # AN port voltages per 1 A of buck current
        att = 20 * np.log10(np.abs(isup))
        pk = np.argmax(att)
        band = f < 1e6                                 # filter resonances (above ~1 MHz it is only cap ESL)
        zpk = np.argmax(np.abs(zout) * band)
        harm = {}
        for h in (1, 2, 3, 5, 10, 20, 50):
            k = np.argmin(abs(f - h * FSW))
            harm[f"{h * FSW / 1e6:.2f} MHz"] = round(float(att[k]), 1)
        summary["ac"][name] = {
            "attenuation_dB_at_harmonics": harm,
            "max_gain_dB": round(float(att[pk]), 2), "max_gain_freq_kHz": round(float(f[pk] / 1e3), 2),
            "zout_peak_ohm": round(float(abs(zout[zpk])), 3), "zout_peak_freq_kHz": round(float(f[zpk] / 1e3), 2),
            "buck_input_impedance_ohm": round(32 ** 2 / 5.5, 1),
        }
        print("AC", name, summary["ac"][name], flush=True)

    # ------------------------------------------------------------------ transient
    # One run covers everything (same as the KiCad TRAN tab): hot-plug at t=0,
    # soft-start 0.1-0.6 ms, load released at 1.5 ms, worst-case 0->1.5 A step in
# 1 us at 2.0 ms, steady-state ripple in the last 200 us.
TRAN = ".tran 2n 3m 0 20n"
T_END, T_REL, T_STEP = 3e-3, 1.5003e-3, 2.0003e-3
tran_cases = {
    "base": dict(),
    "damped": dict(extra=[DAMP]),
    "derated": dict(derated=True),
}


def period_avg(t, x, t0, t1, dt=5e-9):
    """Moving average over one switching period on a uniform grid -> removes ripple."""
    tg = np.arange(t0, t1, dt)
    n = int(round(1 / FSW / dt))
    xa = np.convolve(np.interp(tg, t, x), np.ones(n) / n, mode="same")
    return tg[n:-n], xa[n:-n]


summary.setdefault("tran", {})
for old in [k for k in summary["tran"] if k not in tran_cases]:   # cases from older versions
    del summary["tran"][old]
for name, kw in tran_cases.items():
    if not want("tran_" + name):
        continue
    t0 = time.time()
    v = run(variant(TRAN, **kw))
    t = v["time"].real
    if t[-1] < T_END * 0.999:
        raise RuntimeError(f"{name}: simulation stopped early at {t[-1]*1e3:.3f} ms:\n" + "".join(ng.log[-5:]))
    vb = (v["vbuck"] - v["gndf"]).real
    vf = (v["vfin"] - v["gndf"]).real
    isup = v["vdut1#branch"].real                     # current drawn by the board
    lp, ln = v["lisnp"].real, v["lisnn"].real
    # decimate for storage: keep a uniform 20 ns grid
    tg = np.arange(0, t[-1], 20e-9)
    np.savez(os.path.join(RES, f"tran_{name}.npz"), t=tg, vbuck=np.interp(tg, t, vb),
             vfin=np.interp(tg, t, vf), isup=np.interp(tg, t, isup))
    hp = t < 100e-6
    d = {"sim_seconds": round(time.time() - t0, 1), "t_end_ms": round(float(t[-1] * 1e3), 3),
         "hotplug_peak_vbuck_V": round(float(vb[hp].max()), 2),
         "hotplug_peak_vfin_V": round(float(vf[hp].max()), 2),
         "hotplug_inrush_peak_A": round(float(isup[hp].max()), 1)}
    # load release and load step, ripple averaged out
    tr, vr = period_avg(t, vb, T_REL - 50e-6, T_REL + 400e-6)
    before = vr[tr < T_REL - 5e-6].mean()
    d.update(release_vbuck_before_V=round(float(before), 3),
             release_peak_vbuck_V=round(float(vr.max()), 3),
             release_overshoot_V=round(float(vr.max() - before), 3))
    ts, vs = period_avg(t, vb, T_STEP - 50e-6, T_STEP + 400e-6)
    before = vs[ts < T_STEP - 5e-6].mean()
    d.update(step_vbuck_before_V=round(float(before), 3),
             step_min_vbuck_V=round(float(vs.min()), 3),
             step_undershoot_V=round(float(before - vs.min()), 3))
    # steady state ripple over the last 200 us (load at full power)
    tgs = np.arange(t[-1] - 200e-6, t[-1], 1e-9)
    ib = np.interp(tgs, t, isup)
    vbs = np.interp(tgs, t, vb)
    vfs = np.interp(tgs, t, vf)
    # harmonic amplitudes of supply current (Hann-windowed FFT)
    win = np.hanning(len(ib))
    spec = 2 * np.abs(np.fft.rfft((ib - ib.mean()) * win)) / win.sum()
    fr = np.fft.rfftfreq(len(ib), 1e-9)
    harm = {}
    for h in (1, 2, 3, 5):
        k = np.argmin(abs(fr - h * FSW))
        harm[f"{h * FSW / 1e6:.2f} MHz"] = float(spec[k - 3:k + 4].max())
    np.savez(os.path.join(RES, f"tran_{name}_ss.npz"), t=tgs, vbuck=vbs, vfin=vfs, isup=ib,
             lisnp=np.interp(tgs, t, lp), lisnn=np.interp(tgs, t, ln))

    # 20 MHz bandwidth (what a scope with BW limit shows): 1st-order low-pass
    def bwlim(x, fc=20e6, dt=1e-9):
        a = dt / (dt + 1 / (2 * np.pi * fc)); y = np.empty_like(x); acc = x[0]
        for i, xi in enumerate(x):
            acc += a * (xi - acc); y[i] = acc
        return y
    # ripple = peak-to-peak over the last 5 switching periods (3.4 us)
    r5 = slice(-int(5 / FSW / 1e-9), None)
    d.update(ss_vbuck_mean_V=round(float(vbs.mean()), 3),
             ss_vbuck_ripple_mVpp=round(float(np.ptp(vbs[r5]) * 1e3), 1),
             ss_vbuck_ripple_20MHz_mVpp=round(float(np.ptp(bwlim(vbs)[r5]) * 1e3), 1),
             ss_vfin_ripple_mVpp=round(float(np.ptp(vfs[r5]) * 1e3), 2),
             ss_vfin_ripple_20MHz_mVpp=round(float(np.ptp(bwlim(vfs)[r5]) * 1e3), 2),
             ss_isup_mean_A=round(float(ib.mean()), 4),
             ss_isup_ripple_mApp=round(float(np.ptp(ib[r5]) * 1e3), 4),
             ss_lf_wander_vbuck_mVpp=round(float(np.ptp(np.convolve(vbs, np.ones(685) / 685, "valid")) * 1e3), 1),
             ss_isup_harmonics_A=harm)
    summary["tran"][name] = d
    print("TRAN", name, d, flush=True)
    json.dump(summary, open(RJ, "w"), indent=2)

# ------------------------------------------------------------------ parasitics check
# (a) impedance of every real part, with parasitics and ideal
lib_txt = open(LIB).read()
parts = {  # name: (subckt, pins as wired for the test, test is 1 A AC into node A, B grounded)
    "C1": "XP A 0 C_22U_50V", "C1_ideal": "XP A 0 C_22U_50V_IDEAL",
    "C2": "XP A 0 C_10U_50V", "C2_ideal": "XP A 0 C_10U_50V_IDEAL",
    "L1": "XP A 0 L_1U_3A", "L1_ideal": "XP A 0 L_1U_3A_IDEAL",
    # CMC common mode: both windings in parallel, same direction
    "CMC_cm": "XP A 0 A 0 CMC_1MH_1A", "CMC_cm_ideal": "XP A 0 A 0 CMC_1MH_1A_IDEAL",
    # CMC differential mode: current goes out on line A and comes back on line B
    "CMC_dm": "XP A M 0 M CMC_1MH_1A", "CMC_dm_ideal": "XP A M 0 M CMC_1MH_1A_IDEAL",
}
def lossless(sub, new):
    m = re.search(r"^\.subckt %s .*?^\.ends %s" % (sub, sub), lib_txt, flags=re.M | re.S).group(0)
    m = m.replace(sub, new)
    return re.sub(r"^(R(CP|WA|WB)\s+\S+\s+\S+)\s+20\s*$", r"\1 1m", m, flags=re.M)
LOSSLESS = [lossless("L_1U_3A", "L_1U_3A_LL"), lossless("CMC_1MH_1A", "CMC_1MH_1A_LL")]

if want("parts"):
    zparts = {}
    for name, inst in parts.items():
        v = run(f".title Z {name}\n.include \"{LIB}\"\nIT 0 A DC 0 AC 1\n{inst}\nRM M 0 1G\n"
                f".ac dec 100 1k 1G\n.end")
        zparts[name] = v["a"]
    zparts["f"] = v["frequency"].real
    # (b) lossless winding capacitance (no 20 ohm) for the L1 and CMC models
    for name in ("L1", "CMC_cm"):
        inst = parts[name].replace("L_1U_3A", "L_1U_3A_LL").replace("CMC_1MH_1A", "CMC_1MH_1A_LL")
        v = run(f".title Z {name} lossless\n.include \"{LIB}\"\n" + "\n".join(LOSSLESS) +
                f"\nIT 0 A DC 0 AC 1\n{inst}\nRM M 0 1G\n.ac dec 100 1k 1G\n.end")
        zparts[name + "_lossless"] = v["a"]
    np.savez(os.path.join(RES, "zparts.npz"), **zparts)
    summary["parts"] = {}
    for name in ("C1", "C2", "L1", "CMC_cm", "CMC_dm"):
        z = np.abs(zparts[name]); f = zparts["f"]
        k = np.argmin(abs(f - FSW))
        ent = {"Z_at_1.46MHz_ohm": float(f"{z[k]:.4g}"),
               "ideal_Z_at_1.46MHz_ohm": float(f"{abs(zparts[name + '_ideal'][k]):.4g}")}
        if name in ("C1", "C2"):          # capacitor: SRF = impedance minimum
            ent["self_resonance_MHz"] = round(float(f[np.argmin(z)] / 1e6), 2)
        else:
            ent["self_resonance_MHz"] = round(float(f[np.argmax(z * (f < 3e8))] / 1e6), 2)
            ent["Z_peak_ohm"] = float(f"{z[np.argmax(z * (f < 3e8))]:.4g}")
        summary["parts"][name] = ent
    for name in ("L1", "CMC_cm"):
        a, b = np.abs(zparts[name]), np.abs(zparts[name + "_lossless"])
        f = zparts["f"]
        m = f <= 100e6
        summary["parts"][name]["max_change_from_20ohm_below_100MHz_pct"] = round(float(np.max(abs(a[m] / b[m] - 1)) * 100), 2)
    print("PARTS", summary["parts"], flush=True)

# (c) does the 20 ohm stop the GHz ringing?  A switching edge rings at every peak of
# the impedance seen at the buck input; the height (Q) of a peak sets how long it
# rings.  Compare |Zout| up to 10 GHz with and without the 20 ohm in L1 and the CMC.
# (An AC check is used because a 0.02 ns-step transient does not converge with the
# ideal 5 ns current edges.)
if want("ring"):
    RING = ".ac dec 200 1Meg 10G"
    ring = {}
    for name, kw in (("with_20ohm", {}),
                     ("lossless", dict(extra=LOSSLESS, swap={"L_1U_3A": "L_1U_3A_LL", "CMC_1MH_1A": "CMC_1MH_1A_LL"}))):
        v = run(variant(RING, **kw))
        f = v["frequency"].real
        ring[name] = v["vbuck"] - v["gndf"]
        z = np.abs(ring[name]); m = f > 100e6
        k = np.argmax(z * m)
        summary.setdefault("ringing", {})[name] = {"zout_peak_above_100MHz_ohm": round(float(z[k]), 2),
                                                   "peak_freq_MHz": round(float(f[k] / 1e6), 1)}
        print("RING", name, summary["ringing"][name], flush=True)
    np.savez(os.path.join(RES, "ringing.npz"), f=f, **ring)

# ------------------------------------------------------------------ common-mode check
# The switch node (32 V, 1.46 MHz, 5 ns edges) couples to chassis/earth through
# ~30 pF of stray capacitance (heatsink, enclosure, transformer-less load).
# That current returns through the supply lines into the two CISPR 25 artificial
# networks (5 uH, 0.1 uF -> 50 ohm port, per line).  Compare with/without choke.
CM = f""".title CM check
.include "{LIB}"
VSW SW 0 DC 0 AC 1
CPAR SW RAIL 30p
* both filter rails are one node for common mode (C1/C2 tie them at HF)
XFL1 LA RAIL LB RAIL CMC_1MH_1A
LANA LA 0 5u
CMAA LA PA 0.1u
RRXA PA 0 50
LANB LB 0 5u
CMAB LB PB 0.1u
RRXB PB 0 50
.ac dec 200 10k 200Meg
.end"""
CM_Y = CM.replace("LANA LA 0 5u", "CY1 RAIL 0 4.7n\nLANA LA 0 5u")   # + Y-caps (2 x 4.7 nF, rails to chassis)
CM_NO = CM.replace("XFL1 LA RAIL LB RAIL CMC_1MH_1A", "RSA LA RAIL 1u\nRSB LB RAIL 1u")
if want("cm"):
    out = {}
    # 30 pF = metal heatsink/enclosure case; 1 pF = per-pF sensitivity (scale: +20 log(C / 1 pF))
    one = lambda n: n.replace("CPAR SW RAIL 30p", "CPAR SW RAIL 1p")
    for name, nl in (("with_cmc", CM), ("no_cmc", CM_NO), ("with_cmc_ycap", CM_Y),
                     ("with_cmc_1p", one(CM)), ("with_cmc_ycap_1p", one(CM_Y))):
        v = run(nl)
        out[name] = v["pa"]
    f = v["frequency"].real
    # insertion loss = AN port voltage without choke / with choke (1 V AC drive)
    np.savez(os.path.join(RES, "cm.npz"), f=f, **out)
    cmh = {}
    for h in (1, 3, 10, 20):
        k = np.argmin(abs(f - h * FSW))
        cmh[f"{h * FSW / 1e6:.2f} MHz"] = {c: round(float(20 * np.log10(abs(out["no_cmc"][k]) / abs(out[c][k]))), 1)
                                           for c in ("with_cmc", "with_cmc_ycap")}
    summary["cm_insertion_loss_dB"] = cmh
    print("CM insertion loss", cmh)

json.dump(summary, open(RJ, "w"), indent=2)
print("done ->", RES)
