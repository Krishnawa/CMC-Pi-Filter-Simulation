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
ax.set_ylabel("Supply current / buck current (dB)")
ax.set_title("Differential-mode attenuation: how much buck noise current reaches the 32 V supply")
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
a2.set_xlabel("Time after plug-in (µs)"); a2.set_ylabel("Supply current (A)")
a2.set_title("Hot-plug inrush current from the supply")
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
         + "\n(no-load level is 46 mV higher: DCR + cable drop)")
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
a3.set_ylabel(f"Supply current\nminus {d['isup'].mean() * 1e3:.0f} mA (nA)")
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
ax.set_ylabel("CM voltage on 50 Ω LISN (dBµV per 1 V)")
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

# ---------------------------------------------------------------- 9 what KiCad's simulator shows
kc = os.path.join(RES, "kicad_check.json")
if os.path.exists(kc):
    K = json.load(open(kc))
    fig, axs = plt.subplots(2, 2, figsize=(11, 6.5))
    k1 = np.load(os.path.join(RES, "kicad_tab1.npz")); x = k1["x"]
    axs[0, 0].plot(x * 1e3, k1["V(VBUCK)-V(GNDF)"], color=S1, lw=0.8, label="V(VBUCK)-V(GNDF)")
    axs[0, 0].plot(x * 1e3, k1["V(VFIN)-V(GNDF)"], color=S2, lw=0.8, label="V(VFIN)-V(GNDF)")
    axs[0, 0].set_ylabel("V"); axs[0, 0].legend(loc="upper right", fontsize=8)
    axs[0, 0].set_title("Tab 1  .tran 2n 3m 0 20n  — voltages", fontsize=10)
    axs[1, 0].plot(x * 1e3, k1["I(V1)*(-1)"], color=S3, lw=0.8, label="I(V1)*(-1)  supply current")
    axs[1, 0].set_ylabel("A"); axs[1, 0].set_xlabel("Time (ms)"); axs[1, 0].legend(loc="upper right", fontsize=8)
    axs[1, 0].set_title("Tab 1 — current (KiCad puts it on a second axis)", fontsize=10)
    k2 = np.load(os.path.join(RES, "kicad_tab2.npz"))
    axs[0, 1].semilogx(k2["x"], 20 * np.log10(k2["I(V1)_(gain)"]), color=S1, lw=1.5, label="I(V1) (gain)")
    axs[0, 1].set_ylabel("dB"); axs[0, 1].legend(loc="lower left", fontsize=8)
    axs[0, 1].set_title("Tab 2  .ac dec 200 100 200Meg — attenuation", fontsize=10)
    k3 = np.load(os.path.join(RES, "kicad_tab3.npz"))
    axs[1, 1].semilogx(k3["x"], 20 * np.log10(k3["V(VBUCK)-V(GNDF)_(gain)"]), color=S2, lw=1.5, label="V(VBUCK)-V(GNDF) (gain)")
    axs[1, 1].set_ylabel("dB(Ω)"); axs[1, 1].set_xlabel("Frequency (Hz)"); axs[1, 1].legend(loc="lower left", fontsize=8)
    axs[1, 1].set_title("Tab 3  .ac dec 200 100 200Meg — output impedance", fontsize=10)
    fig.suptitle("The three saved KiCad simulator tabs, run the way KiCad 10 runs them (sim/kicad_sim_check.py)",
                 fontweight="bold", fontsize=11)
    save(fig, "kicad_tabs.png")

print(json.dumps(R["cm_insertion_loss_dB"], indent=1))
