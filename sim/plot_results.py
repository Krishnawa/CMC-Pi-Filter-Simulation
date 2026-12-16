"""Draw the figures in docs/img from sim/results/*.npz.
Run with the project venv:  sim/.venv/bin/python sim/plot_results.py
"""
import json, os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, "results")
IMG = os.path.join(os.path.dirname(HERE), "docs", "img")
os.makedirs(IMG, exist_ok=True)
FSW = 1.46e6

# categorical slots in fixed order (reference palette, light mode)
S1, S2, S3, S4 = "#257de0", "#f47230", "#00b894", "#f2a600"   # reference palette slots 1-4, fixed order
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({
    "figure.dpi": 100, "savefig.dpi": 200, "font.size": 10, "axes.edgecolor": "#bbbbbb",
    "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2, "axes.titleweight": "bold",
    "axes.titlesize": 11, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8,
    "axes.spines.top": False, "axes.spines.right": False, "lines.linewidth": 2,
    "legend.frameon": False, "text.color": INK,
})


def load(name):
    return np.load(os.path.join(RES, name + ".npz"))


def harmonics(ax, n=10, label=True):
    for h in range(1, n + 1):
        ax.axvline(h * FSW, color="#999999", lw=0.8, ls=":", zorder=0)
    if label:
        ax.text(FSW * 1.05, 0.97, "1.46 MHz and harmonics", transform=ax.get_xaxis_transform(),
                color=INK2, fontsize=8, va="top")


def save(fig, name):
    fig.tight_layout()
    fig.savefig(os.path.join(IMG, name))
    plt.close(fig)
    print("wrote", name)


ZIN = 32 ** 2 / 5.5          # buck input impedance magnitude (negative resistance), ohm
R = json.load(open(os.path.join(RES, "results.json")))


def note(ax, txt, x=0.99, y=0.03, ha="right", va="bottom"):
    ax.text(x, y, txt, transform=ax.transAxes, ha=ha, va=va, fontsize=8, color=INK2,
            bbox=dict(boxstyle="round,pad=0.3", fc="white", ec=GRID))


def avg(x, n=34):  # one switching period (680 ns) moving average on the 20 ns grid
    y = np.convolve(x, np.ones(n) / n, mode="same")
    y[:n] = np.nan; y[-n:] = np.nan          # edges are not a full period
    return y


# ---------------------------------------------------------------- 1 attenuation
fig, ax = plt.subplots(figsize=(8.5, 4.4))
for case, lab, c in (("base", "CMC + pi filter, real parts (as designed)", S1), ("pi_only", "pi filter alone (no CMC)", S2),
                     ("damped", "as designed + 47 µF / 0.3 Ω damping cap", S3), ("ideal", "same filter, parts without parasitics", S4)):
    d = load("ac_" + case)
    ax.semilogx(d["f"], 20 * np.log10(np.abs(d["isup"])), color=c, label=lab, lw=1.8)
harmonics(ax)
ax.axhline(0, color=INK2, lw=0.8)
ax.set_xlim(100, 200e6); ax.set_ylim(-290, 40)
ax.set_xlabel("Frequency (Hz)")
ax.set_ylabel("Board input current / buck current (dB)")
ax.set_title("Differential-mode attenuation: how much buck noise current leaves the board")
ax.legend(loc="lower left", fontsize=8)
a = R["ac"]["base"]
note(ax, f"as designed at 1.46 MHz: {a['attenuation_dB_at_harmonics']['1.46 MHz']} dB\n"
         f"resonance gain: +{a['max_gain_dB']} dB at {a['max_gain_freq_kHz']:.1f} kHz\n"
         "real boards stop at ~60-80 dB (layout coupling)")
save(fig, "attenuation.png")

# ---------------------------------------------------------------- 2 output impedance
fig, ax = plt.subplots(figsize=(8.5, 4.4))
for case, lab, c in (("base", "as designed (nominal caps)", S1), ("derated", "caps derated for 32 V DC bias", S2),
                     ("damped", "with 47 µF / 0.3 Ω damping", S3), ("ideal", "parts without parasitics", S4)):
    d = load("ac_" + case)
    ax.loglog(d["f"], np.abs(d["zout"]), color=c, label=lab, lw=1.8)
ax.axhline(ZIN, color=INK, ls="--", lw=1.2)
ax.text(150, ZIN * 1.3, f"buck input impedance |Zin| = 32² / 5.5 W = {ZIN:.0f} Ω  (curves must stay well below)",
        color=INK, fontsize=8)
ax.set_xlim(100, 20e6); ax.set_ylim(1e-3, 2e3)
ax.set_xlabel("Frequency (Hz)")
ax.set_ylabel("Filter output impedance |Zout| (Ω)")
ax.set_title("Stability check (Middlebrook): filter output impedance seen by the buck")
ax.legend(loc="lower right", fontsize=8)
note(ax, "peak |Zout|: " + ",  ".join(f"{k} {R['ac'][k]['zout_peak_ohm']:.2f} Ω" for k in ("base", "derated", "damped"))
     + f",  ideal {R['ac']['ideal']['zout_peak_ohm']:.0f} Ω", x=0.01, y=0.03, ha="left")
save(fig, "output_impedance.png")

# ---------------------------------------------------------------- 3 start-up
TR = (("base", "as designed", S1), ("derated", "caps derated", S2), ("damped", "with damping cap", S3))
fig = plt.figure(figsize=(11, 6.6))
gs = fig.add_gridspec(2, 2, height_ratios=[1, 1])
a1, a2, a3 = fig.add_subplot(gs[0, 0]), fig.add_subplot(gs[1, 0]), fig.add_subplot(gs[:, 1])
for case, lab, c in TR:
    d = load("tran_" + case); t = d["t"]; m = t < 150e-6
    a1.plot(t[m] * 1e6, d["vbuck"][m], color=c, label=lab, lw=1.5)
    a2.plot(t[m] * 1e6, d["isup"][m], color=c, label=lab, lw=1.5)
    a3.plot(t * 1e3, avg(d["vbuck"]), color=c, label=lab, lw=1.5)
a1.axhline(32, color=INK2, lw=0.8, ls="--")
a1.set_ylabel("Buck input voltage (V)"); a1.set_title("Hot-plug: 32 V applied in 1 µs")
a1.legend(loc="upper right", fontsize=8)
b = R["tran"]
note(a1, "peak: " + ",  ".join(f"{b[k]['hotplug_peak_vbuck_V']:.1f} V" for k, _, _ in TR))
a2.set_xlabel("Time after plug-in (µs)"); a2.set_ylabel("Board input current (A)")
a2.set_title("Hot-plug inrush current into the board")
note(a2, "peak: " + ",  ".join(f"{b[k]['hotplug_inrush_peak_A']:.0f} A" for k, _, _ in TR))
a3.axhline(32, color=INK2, lw=0.8, ls="--")
a3.set_ylim(31.6, 32.3)
a3.set_xlabel("Time (ms)"); a3.set_ylabel("Buck input voltage, 1-period average (V)")
a3.set_title("Whole 3 ms run (y zoomed; hot-plug spike off scale)")
for x0, txt in ((0.1, "soft-start\n0.1-0.6 ms"), (1.5, "load\nreleased"), (2.0, "0 → 1.5 A\nin 1 µs")):
    a3.axvline(x0, color=INK2, lw=0.8, ls=":")
    a3.text(x0 + 0.03, 32.28, txt, fontsize=8, color=INK2, va="top",
            bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="none", alpha=0.9))
a3.legend(loc="lower right", fontsize=8)
save(fig, "startup.png")

# ---------------------------------------------------------------- 4 load release and load step
fig, axs = plt.subplots(1, 2, figsize=(11, 4), sharey=True)
for ax, t0, title, key in ((axs[0], 1.5003e-3, "Load released: 1.5 A → 0 in 1 µs", "release_overshoot_V"),
                           (axs[1], 2.0003e-3, "Load step: 0 → 1.5 A in 1 µs (no soft start)", "step_undershoot_V")):
    for case, lab, c in TR:
        d = load("tran_" + case); t = d["t"]; m = (t > t0 - 50e-6) & (t < t0 + 400e-6)
        ax.plot((t[m] - t0) * 1e6, avg(d["vbuck"])[m], color=c, label=lab, lw=1.8)
    ax.set_title(title); ax.set_xlabel("Time after the load change (µs)")
    word = "peak rise" if "release" in key else "deepest dip"
    note(ax, f"{word} vs level just before: " + ",  ".join(f"{b[k][key] * 1e3:.0f} mV" for k, _, _ in TR)
         + f"\n(no-load level is {(b['base']['step_vbuck_before_V'] - b['base']['release_vbuck_before_V']) * 1e3:.0f} mV higher: DCR + harness drop)")
axs[0].set_ylabel("Buck input voltage, 1-period average (V)")
axs[1].legend(loc="upper right", fontsize=8)
save(fig, "load_step.png")

# ---------------------------------------------------------------- 5 steady-state ripple
d = load("tran_base_ss"); t = d["t"]
m = t > t[-1] - 3 / FSW
tt = (t[m] - t[m][0]) * 1e9
fig, (a1, a2, a3) = plt.subplots(3, 1, figsize=(8.5, 7), sharex=True)
a1.plot(tt, d["vbuck"][m], color=S1, lw=1.2)
a1.set_ylabel("VBUCK (V)")
a1.set_title("Steady-state ripple at full load, 3 switching periods (as designed)")
note(a1, f"VBUCK (C2, buck input): {b['base']['ss_vbuck_ripple_mVpp']:.0f} mVpp full bandwidth, "
         f"{b['base']['ss_vbuck_ripple_20MHz_mVpp']:.0f} mVpp with 20 MHz scope limit\n(spikes = C2 ESL × 1.5 A in 5 ns)",
     x=0.01, y=0.97, ha="left", va="top")
a2.plot(tt, d["vfin"][m], color=S2, lw=1.2)
a2.set_ylabel("VFIN (V)")
note(a2, f"VFIN (C1, pi-filter input): {b['base']['ss_vfin_ripple_20MHz_mVpp']:.1f} mVpp with 20 MHz limit.  "
         "Single-sample spikes that differ from period to period\nare numerical (2 ns max time step "
         "cannot resolve them) - read the 20 MHz value",
     x=0.01, y=0.97, ha="left", va="top")
a3.plot(tt, (d["isup"][m] - d["isup"][m].mean()) * 1e9, color=S3, lw=1.2)
a3.set_ylabel(f"Board current\nminus {d['isup'].mean() * 1e3:.0f} mA (nA)")
a3.set_xlabel("Time (ns)")
save(fig, "ripple.png")

# ---------------------------------------------------------------- 6 common mode
c = load("cm")
fig, ax = plt.subplots(figsize=(8.5, 4.2))
for k, lab, col in (("no_cmc", "no choke", S2), ("with_cmc", "with 1 mH CMC", S1),
                    ("with_cmc_ycap", "with CMC + 2 x 4.7 nF Y-caps", S3)):
    ax.semilogx(c["f"], 20 * np.log10(np.abs(c[k]) / 1e-6), color=col, label=lab, lw=1.8)
harmonics(ax, 20)
ax.set_xlim(1e4, 2e8)
ax.set_xlabel("Frequency (Hz)")
ax.set_ylabel("CM voltage on CISPR 25 AN port (dBµV per 1 V)")
ax.set_title("Common-mode noise (switch node → 30 pF stray → chassis) reaching the supply line")
ax.legend(loc="lower right", fontsize=8)
cm = R["cm_insertion_loss_dB"]["1.46 MHz"]
note(ax, f"insertion loss at 1.46 MHz: CMC {cm['with_cmc']} dB, CMC + Y-caps {cm['with_cmc_ycap']} dB",
     x=0.01, y=0.97, ha="left", va="top")
save(fig, "common_mode.png")

# ---------------------------------------------------------------- 7 component impedance (parasitics)
z = load("zparts"); f = z["f"]
fig, axs = plt.subplots(2, 2, figsize=(11, 7.5))
panels = ((axs[0, 0], "C1 22 µF and C2 10 µF (ESR 5 mΩ, ESL 1.0 / 0.7 nH)",
           (("C1", "C1 real", S1, "-"), ("C1_ideal", "C1 ideal", S1, "--"), ("C2", "C2 real", S2, "-"), ("C2_ideal", "C2 ideal", S2, "--"))),
          (axs[0, 1], "L1 1 µH (DCR 25 mΩ, Cp 5 pF + 20 Ω, Rp 5 kΩ)",
           (("L1", "L1 real", S1, "-"), ("L1_lossless", "L1 real but Cp without 20 Ω", S4, "-"), ("L1_ideal", "L1 ideal", S1, "--"))),
          (axs[1, 0], "CMC common mode (both lines together)",
           (("CMC_cm", "real", S1, "-"), ("CMC_cm_ideal", "ideal", S1, "--"))),
          (axs[1, 1], "CMC differential mode (= leakage inductance 2 x 4 µH)",
           (("CMC_dm", "real", S1, "-"), ("CMC_dm_ideal", "ideal", S1, "--"))))
for ax, title, traces in panels:
    for k, lab, col, ls in traces:
        ax.loglog(f, np.abs(z[k]), color=col, ls=ls, label=lab, lw=1.6)
    ax.axvline(FSW, color="#999999", lw=0.8, ls=":")
    ax.set_title(title, fontsize=10)
    ax.legend(loc="best", fontsize=8)
    ax.set_xlim(1e3, 1e9)
for ax in axs[1]:
    ax.set_xlabel("Frequency (Hz)")
for ax in axs[:, 0]:
    ax.set_ylabel("|Z| (Ω)")
P = R["parts"]
note(axs[0, 0], f"self-resonance: C1 {P['C1']['self_resonance_MHz']} MHz, C2 {P['C2']['self_resonance_MHz']} MHz\n"
                "above it a capacitor behaves as an inductor (ESL)", x=0.01, y=0.03, ha="left")
note(axs[0, 1], f"SRF {P['L1']['self_resonance_MHz']:.0f} MHz; at 1.46 MHz |Z| = {P['L1']['Z_at_1.46MHz_ohm']:.1f} Ω", x=0.01, y=0.97, ha="left", va="top")
note(axs[1, 0], f"SRF {P['CMC_cm']['self_resonance_MHz']} MHz, peak {P['CMC_cm']['Z_peak_ohm'] / 1e3:.1f} kΩ (core loss)", x=0.01, y=0.97, ha="left", va="top")
note(axs[1, 1], f"|Z| at 1.46 MHz = {P['CMC_dm']['Z_at_1.46MHz_ohm']:.0f} Ω", x=0.01, y=0.97, ha="left", va="top")
fig.suptitle("What the parasitics do: impedance of each real part vs an ideal part (dotted line = 1.46 MHz)",
             fontweight="bold", fontsize=11)
save(fig, "component_impedance.png")

# ---------------------------------------------------------------- 8 GHz ringing check
r = load("ringing")
fig, ax = plt.subplots(figsize=(8.5, 4))
ax.loglog(r["f"], np.abs(r["lossless"]), color=S2, lw=1.6, label="winding capacitances without loss (no 20 Ω)")
ax.loglog(r["f"], np.abs(r["with_20ohm"]), color=S1, lw=1.8, label="with 20 Ω in series with Cp / Cw (model as used)")
ax.set_xlim(1e6, 1e10)
ax.set_xlabel("Frequency (Hz)"); ax.set_ylabel("|Zout| at the buck input (Ω)")
ax.set_title("Why the 20 Ω: a high, narrow impedance peak = ringing on every switching edge")
ax.legend(loc="upper left", fontsize=8)
g = R["ringing"]
note(ax, f"lossless: {g['lossless']['zout_peak_above_100MHz_ohm']:.0f} Ω peak at {g['lossless']['peak_freq_MHz'] / 1e3:.2f} GHz\n"
         "with 20 Ω: peak gone, only the smooth ESL rise")
save(fig, "ringing_check.png")

# ---------------------------------------------------------------- 8b conducted emissions, CISPR 25 Class 5
# CISPR 25 (Ed. 5, 2021) voltage method, Class 5 (strictest class), limits in dBuV.
# Values as reproduced by baltic-lab.com (2025) from the standard - check against your copy.
CL5 = {"Average": [(0.15, 0.3, 50), (0.53, 1.8, 34), (5.9, 6.2, 33), (26, 28, 24), (30, 68, 24), (68, 108, 18)],
       "Quasi-peak": [(0.15, 0.3, 57), (0.53, 1.8, 41), (5.9, 6.2, 40), (26, 28, 31), (30, 54, 31), (54, 68, 25), (68, 108, 25)],
       "Peak": [(0.15, 0.3, 70), (0.53, 1.8, 54), (5.9, 6.2, 53), (26, 28, 44), (30, 41, 44), (41, 88, 34), (88, 108, 38)]}


def spectrum(x, dt):
    """Single-sided amplitude spectrum (peak amplitude per bin) with a Hann window."""
    w = np.hanning(len(x))
    return np.fft.rfftfreq(len(x), dt), 2 * np.abs(np.fft.rfft((x - x.mean()) * w)) / w.sum()


def trapezoid(t, amp, tw, tr=5e-9, per=1 / FSW):
    ph = np.mod(t - t[0], per)
    return np.clip(np.minimum(ph / tr, (tw + 2 * tr - ph) / tr), 0, 1) * amp


d = load("tran_base_ss"); t = d["t"]; dt = t[1] - t[0]
# an EMI receiver reads a steady sine at its rms value: dBuV = 20 log(A / sqrt2 / 1 uV)
dbuv = lambda a: 20 * np.log10(np.maximum(a, 1e-30) / np.sqrt(2) / 1e-6)
fb, sb = spectrum(trapezoid(t, 5.5 / 0.11461 / 32, 73.5e-9), dt)      # buck input current pulses (A)
fs, ss = spectrum(trapezoid(t, 32.0, 73.5e-9), dt)                     # switch node, 32 V
H = np.arange(1, int(108e6 * 684.93e-9) + 1); FH = H / 684.93e-9       # harmonics up to 108 MHz
amp = lambda f, s: np.array([s[np.argmin(abs(f - x)) - 3: np.argmin(abs(f - x)) + 4].max() for x in FH])
IB, VS = amp(fb, sb), amp(fs, ss)
ac, acn, cmr = load("ac_base"), load("ac_no_filter"), load("cm")
zl = lambda dd, k: np.interp(FH, dd["f"], np.abs(dd[k]))
dm_p, dm_n = dbuv(IB * zl(ac, "lisnp")), dbuv(IB * zl(ac, "lisnn"))       # exact (linear AC transfer)
dm_nf = dbuv(IB * zl(acn, "lisnp"))
# common mode: switch node -> stray C -> chassis/ground plane, back through both ANs.
# Per 1 pF of stray capacitance (scales as +20 log(C / 1 pF) while C is small).
cm_est = dbuv(VS * np.interp(FH, cmr["f"], np.abs(cmr["with_cmc_1p"])))
cm_y = dbuv(VS * np.interp(FH, cmr["f"], np.abs(cmr["with_cmc_ycap_1p"])))
ff, fp = spectrum(d["lisnp"], dt)                                        # FFT of the transient
fig, ax = plt.subplots(figsize=(10, 6.6))
band = (ff >= 150e3) & (ff <= 108e6)
ax.semilogx(ff[band & (ff <= 10e6)], dbuv(fp[band & (ff <= 10e6)]), color=S1, lw=0.9, alpha=0.8,
            label="FFT of V(LISNP) from the transient (valid to ~10 MHz)")
ax.semilogx(ff[band & (ff > 10e6)], dbuv(fp[band & (ff > 10e6)]), color=S1, lw=0.6, alpha=0.25,
            label="  above 10 MHz: numerical floor of the 20 ns time step")
ax.plot(FH, dm_nf, "v", color=S2, ms=4, label="no filter at all (buck pulses straight into the harness)")
ax.plot(FH, dm_p, "o", color=S1, ms=5, mec="white", mew=1.2, label="with filter, differential mode, + line (AC, exact)")
ax.plot(FH, cm_est, "s", color=S4, ms=4, mec="white", mew=1, label="common mode per 1 pF stray C, CMC only (as designed)")
ax.plot(FH, cm_y, "D", color=S3, ms=3.5, mec="white", mew=0.8, label="common mode per 1 pF stray C, CMC + 2 x 4.7 nF Y-caps")
sty = {"Average": ("-", 1.8), "Quasi-peak": ("--", 1.2), "Peak": (":", 1.2)}
for det, segs in CL5.items():
    for i, (f1, f2, lim) in enumerate(segs):
        ax.plot([f1 * 1e6, f2 * 1e6], [lim, lim], color=INK, ls=sty[det][0], lw=sty[det][1],
                label=f"CISPR 25 Class 5 {det.lower()} limit" if i == 0 else None)
# margins per band, against the average limit (a steady harmonic reads the same on all detectors)
marg = {}
for f1, f2, lim in CL5["Average"]:
    m = (FH >= f1 * 1e6) & (FH <= f2 * 1e6)
    if m.any():
        worst_dm = float(max(dm_p[m].max(), dm_n[m].max())); worst_cm = float(cm_est[m].max())
        worst_y = float(cm_y[m].max())
        marg[f"{f1}-{f2} MHz"] = {"avg_limit_dBuV": lim, "worst_dm_dBuV": round(worst_dm, 1),
                                  "worst_cm_per_1pF_dBuV": round(worst_cm, 1),
                                  "worst_cm_per_1pF_with_ycaps_dBuV": round(worst_y, 1),
                                  "margin_dm_dB": round(lim - worst_dm, 1),
                                  "max_stray_C_pF_cmc_only": float(f"{10 ** ((lim - worst_cm) / 20):.2g}"),
                                  "max_stray_C_pF_with_ycaps": float(f"{10 ** ((lim - worst_y) / 20):.2g}"),
                                  "no_filter_dBuV": round(float(dm_nf[m].max()), 1)}
    else:
        marg[f"{f1}-{f2} MHz"] = {"avg_limit_dBuV": lim, "note": "no switching harmonic in this band"}
ax.set_xlim(150e3, 108e6); ax.set_ylim(-60, 145)
ax.set_xlabel("Frequency (Hz)"); ax.set_ylabel("Voltage on the AN 50 Ω port (dBµV, rms)")
ax.set_title("Conducted emissions, CISPR 25 voltage method (5 µH / 50 Ω AN), against Class 5 limits")
ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.12), fontsize=8, ncol=2)
mins = min(v["margin_dm_dB"] for v in marg.values() if "margin_dm_dB" in v)
c0 = min(v["max_stray_C_pF_cmc_only"] for v in marg.values() if "margin_dm_dB" in v)
cy = min(v["max_stray_C_pF_with_ycaps"] for v in marg.values() if "margin_dm_dB" in v)
note(ax, f"Differential mode PASSES: smallest margin to the Class 5 average limit = {mins:.0f} dB.\n"
         f"Common mode depends on layout: passes only if switch-node-to-chassis stray C < {c0:.2g} pF (CMC only)\n"
         f"or < {cy:.2g} pF with Y-caps.  Without any filter: fails by up to "
         f"{max(v['no_filter_dBuV'] - v['avg_limit_dBuV'] for v in marg.values() if 'no_filter_dBuV' in v):.0f} dB.\n"
         "Real boards: layout coupling limits a filter to ~60-80 dB - see README", x=0.01, y=0.03, ha="left")
save(fig, "emissions_cispr25.png")
k1 = np.argmin(abs(ff - FH[0]))
emis = {"standard": "CISPR 25 Ed.5 voltage method, Class 5 (limits via baltic-lab.com, verify)",
        "margins_vs_average_limit": marg,
        "harmonics_dm_lisnp_dBuV": [[round(f / 1e6, 2), round(float(v), 1)] for f, v in zip(FH[:20], dm_p[:20])],
        "harmonics_cm_per_1pF_dBuV": [[round(f / 1e6, 2), round(float(v), 1)] for f, v in zip(FH[:20], cm_est[:20])],
        "max_stray_C_pF_cmc_only": c0, "max_stray_C_pF_with_ycaps": cy,
        "fft_vs_ac_dBuV_first5": [[round(f / 1e6, 2), round(float(dbuv(fp[np.argmin(abs(ff - f)) - 3:np.argmin(abs(ff - f)) + 4].max())), 1),
                                   round(float(v), 1)] for f, v in zip(FH[:5], dm_p[:5])],
        "buck_current_harmonic_1_dBuA": round(float(20 * np.log10(IB[0] / 1e-6)), 1)}
json.dump(emis, open(os.path.join(RES, "emissions.json"), "w"), indent=1)
print(json.dumps(marg, indent=1))
fl = np.array([0.15, 0.3, np.nan, 0.53, 1.8, np.nan, 5.9, 6.2, np.nan, 26, 28, np.nan, 30, 68, 68, 108]) * 1e6
ql = np.array([50, 50, np.nan, 34, 34, np.nan, 33, 33, np.nan, 24, 24, np.nan, 24, 24, 18, 18])

# ---------------------------------------------------------------- 9 what KiCad's simulator shows
kc = os.path.join(RES, "kicad_check.json")
if os.path.exists(kc):
    K = json.load(open(kc))
    fig = plt.figure(figsize=(11, 9.5))
    gs = fig.add_gridspec(3, 2, height_ratios=[1, 1, 1.05], hspace=0.55)
    axs = np.array([[fig.add_subplot(gs[0, 0]), fig.add_subplot(gs[0, 1])],
                    [fig.add_subplot(gs[1, 0]), fig.add_subplot(gs[1, 1])]])
    k1 = np.load(os.path.join(RES, "kicad_tab1.npz")); x = k1["x"]
    axs[0, 0].plot(x * 1e3, k1["V(VBUCK)-V(GNDF)"], color=S1, lw=0.8, label="V(VBUCK)-V(GNDF)")
    axs[0, 0].plot(x * 1e3, k1["V(VFIN)-V(GNDF)"], color=S2, lw=0.8, label="V(VFIN)-V(GNDF)")
    axs[0, 0].set_ylabel("V"); axs[0, 0].legend(loc="upper right", fontsize=8)
    axs[0, 0].set_title("Tab 1  .tran 2n 3m 0 20n  — voltages", fontsize=10)
    axs[1, 0].plot(x * 1e3, k1["V(ISUP)"], color=S3, lw=0.8, label="V(ISUP)  board input current (1 V = 1 A)")
    axs[1, 0].set_ylabel("A"); axs[1, 0].set_xlabel("Time (ms)"); axs[1, 0].legend(loc="upper right", fontsize=8)
    axs[1, 0].set_title("Tab 1 — board input current", fontsize=10)
    k2 = np.load(os.path.join(RES, "kicad_tab2.npz"))
    axs[0, 1].semilogx(k2["x"], 20 * np.log10(k2["V(ISUP)_(gain)"]), color=S1, lw=1.5, label="V(ISUP) (gain)")
    axs[0, 1].set_ylabel("dB"); axs[0, 1].legend(loc="lower left", fontsize=8)
    axs[0, 1].set_title("Tab 2  .ac dec 200 100 200Meg — attenuation", fontsize=10)
    k3 = np.load(os.path.join(RES, "kicad_tab3.npz"))
    axs[1, 1].semilogx(k3["x"], 20 * np.log10(k3["V(VBUCK)-V(GNDF)_(gain)"]), color=S2, lw=1.5, label="V(VBUCK)-V(GNDF) (gain)")
    axs[1, 1].set_ylabel("dB(Ω)"); axs[1, 1].set_xlabel("Frequency (Hz)"); axs[1, 1].legend(loc="lower left", fontsize=8)
    axs[1, 1].set_title("Tab 3  .ac dec 200 100 200Meg — output impedance", fontsize=10)
    k4p = os.path.join(RES, "kicad_tab4.npz")
    if os.path.exists(k4p):
        k4 = np.load(k4p); ax4 = fig.add_subplot(gs[2, :])
        b4 = (k4["x"] >= 150e3) & (k4["x"] <= 108e6)
        ax4.semilogx(ff[band], dbuv(fp[band]), color=INK, lw=2.6, alpha=0.25, label="scripts (FFT of the same transient)")
        ax4.semilogx(k4["x"][b4], 20 * np.log10(np.maximum(k4["V(LISNP)"][b4], 1e-30)), color=S1, lw=0.9,
                     label="KiCad tab 4: V(LISNP), dB = dBµV rms")
        ax4.semilogx(k4["x"][b4], 20 * np.log10(np.maximum(k4["V(LISNN)"][b4], 1e-30)), color=S2, lw=0.7, alpha=0.7,
                     label="KiCad tab 4: V(LISNN)")
        ax4.semilogx(fl, ql, color=INK, ls="-", lw=1.4, label="CISPR 25 Class 5 average limit")
        ax4.set_xlim(150e3, 108e6); ax4.set_ylim(-60, 90)
        ax4.set_ylabel("dBµV"); ax4.set_xlabel("Frequency (Hz)"); ax4.legend(loc="upper right", fontsize=8, ncol=2)
        ax4.set_title("Tab 4  FFT of tab 1's AN port voltages, 2.8–3.0 ms, Hann window — conducted emissions", fontsize=10)
    fig.suptitle("The four saved KiCad simulator tabs, run the way KiCad 10 runs them (sim/kicad_sim_check.py)",
                 fontweight="bold", fontsize=11)
    save(fig, "kicad_tabs.png")

print(json.dumps(R["cm_insertion_loss_dB"], indent=1))
