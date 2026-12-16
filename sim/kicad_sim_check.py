"""Check that every tab saved in ../input_filter.wbk runs in KiCad 10's simulator
and gives the same numbers as run_sims.py.

There is no headless way to press Run in the KiCad GUI, so this script repeats,
step by step, what KiCad 10.0 (eeschema/sim/*.cpp, branch 10.0) does when you
open Inspect > Simulator and press Run on a tab, using the same libngspice that
the KiCad flatpak loads:

  1. read the workbook with the same required keys as loadJsonWorkbook()
     (a missing key there makes KiCad drop the whole workbook)
  2. build the netlist like SPICE_CIRCUIT_MODEL: schematic netlist with the
     schematic's own analysis line removed, '.save all' added, the tab's
     command appended.  KiCad treats each schematic text item as ONE directive
     and removes it only if the whole item starts with an analysis line, so an
     analysis line inside e.g. a '.param' text item is sent with every tab
     (that made the AC tabs run the transient too, and plot nothing)
  3. send KiCad's ngspice settings ("set ngbehavior=ltpsa" for model_mode 4)
  4. run, then define the user signals with "let userN = ..." after quoting net
     names exactly like quoteNetNames()
  5. decide, like the post-run code in SIMULATOR_FRAME_UI, which saved traces
     KiCad keeps (name + Y-axis type must match a known signal) and fetch their
     data with ngGet_Vec_Info(name) (magnitude for complex = GetGainVector)
  6. compare with sim/results/{tran_base,ac_base}.npz from run_sims.py
  FFT tabs run, like SIMULATOR_FRAME::StartSimulation(), on the plot of the
  first TRAN tab: 'setplot tranN', then each line of the tab's command.

    flatpak run --command=python org.kicad.KiCad sim/kicad_sim_check.py [tab numbers]
"""
import json, os, re, sys, time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from ngspice_shared import NgSpice

RES = os.path.join(HERE, "results")
SPT_V, SPT_I, SPT_PHASE, SPT_GAIN, SPT_P = 0x1, 0x2, 0x4, 0x8, 0x10
YMASK = 0xFF
MODE = {0: None, 1: None, 2: "psa", 3: "lta", 4: "ltpsa", 5: "hsa"}

pro = json.load(open(os.path.join(PROJ, "input_filter.kicad_pro")))
ngs = pro["schematic"]["ngspice"]
wbk_path = os.path.join(PROJ, ngs["workbook_filename"])
js = json.load(open(wbk_path))

# ---- 1. loadJsonWorkbook(): keys KiCad reads without checking that they exist
problems = []
for i, t in enumerate(js["tabs"]):
    for k in ("commands", "dottedSecondary", "showGrid"):
        if k not in t:
            problems.append(f"tab {i+1}: missing '{k}'")
    for tr in t.get("traces", []):
        for k in ("signal", "trace_type"):
            if k not in tr:
                problems.append(f"tab {i+1}: trace missing '{k}'")
if "last_sch_text_sim_command" not in js:
    problems.append("missing 'last_sch_text_sim_command'")
user = list(js.get("user_defined_signals", []))

# ---- 2. netlist as the simulator builds it
cir = open(os.path.join(HERE, "input_filter.cir")).read().splitlines()
SIMCMD = (".AC", ".DC", ".TRAN", ".OP", ".DISTO", ".NOISE", ".PZ", ".SENS", ".TF")
def is_sim(line):
    u = line.upper()
    return any(u == c or u.startswith(c + " ") for c in SIMCMD)
# schematic text items that are sent to SPICE, as KiCad groups them
sch_txt = open(os.path.join(PROJ, "input_filter.kicad_sch")).read()
blocks = []
for m in re.finditer(r'\(text "((?:[^"\\]|\\.)*)"\s*\(exclude_from_sim (yes|no)\)', sch_txt):
    if m.group(2) == "no":
        blocks.append(m.group(1).replace('\\n', '\n').replace('\\"', '"').strip())
standalone = {b for b in blocks if is_sim(b.splitlines()[0]) and len(b.splitlines()) == 1}
hidden = [l for b in blocks if len(b.splitlines()) > 1 for l in b.splitlines()[1:] if is_sim(l)]
hidden += [b.splitlines()[0] for b in blocks if len(b.splitlines()) > 1 and is_sim(b.splitlines()[0])]
if hidden:
    problems.append("analysis line(s) not in a text item of their own, so KiCad sends them with "
                    "every tab: " + ", ".join(hidden))
sch_cmd = next((l for l in cir if l.strip() in standalone), "")
body = [l for l in cir if not (is_sim(l) and l.strip() in standalone) and l.strip().lower() != ".end"]
nets = set()
for l in body:
    if l and l[0].upper() in "RCLVIBX" and not l.startswith("."):
        tok = l.split()
        n = 3 if l[0].upper() != "X" else len(tok) - 1
        nets.update(tok[1:n])
netnames = sorted(n for n in nets if n not in ("0", "GND") and not n.startswith("unconnected-"))

def quote_net_names(expr):
    """Port of SIMULATOR_FRAME_UI::applyUserDefinedSignals()::quoteNetNames."""
    mask = [False] * len(expr)
    low = expr.lower()
    for nn in netnames:
        nd = nn.lower(); pos = low.find(nd)
        while pos != -1:
            for i in range(len(nd)):
                mask[pos + i] = True
            pos = low.find(nd, pos + 1)
    ok = lambda c: c.isascii() and (c.isalnum() or c in "_/+-~.")
    for i in range(len(expr)):
        if not mask[i] or (i > 0 and mask[i - 1]):
            continue
        j = i + 1
        while j < len(expr):
            if mask[j]:
                j += 1; continue
            if ok(expr[j]):
                mask[j] = True; j += 1
            else:
                break
    out, start = "", True
    for i, ch in enumerate(expr):
        if mask[i] and start:
            out += '"'; start = False
        elif not mask[i] and not start:
            out += '"'; start = True
        out += ch
    return out + ('"' if not start else "")

def vector_name(signal):
    """Port of vectorNameFromSignalName(): returns (vector, type bits)."""
    t = {"V": SPT_V, "I": SPT_I, "P": SPT_P}.get(signal[:1].upper(), 0)
    name = signal
    for suf, bit in ((" (gain)", SPT_GAIN), (" (phase)", SPT_PHASE)):
        if name.endswith(suf):
            name = name[: -len(suf)]; t |= bit; break
    for i, u in enumerate(user):
        if name == u:
            return f"user{i}", t
    return name, t

ng = NgSpice(behavior=MODE.get(ngs.get("model_mode", 4)))
ref = {"tran": np.load(os.path.join(RES, "tran_base.npz")), "ac": np.load(os.path.join(RES, "ac_base.npz"))}
sel = {int(a) for a in sys.argv[1:]}
report = {"workbook": os.path.basename(wbk_path), "workbook_problems": problems,
          "schematic_sim_command": sch_cmd,
          "last_sch_text_sim_command_matches": js.get("last_sch_text_sim_command") == sch_cmd,
          "ngspice_settings": f"set ngbehavior={ng.behavior}", "tabs": []}
out_path = os.path.join(RES, "kicad_check.json")
if sel and os.path.exists(out_path):
    old = json.load(open(out_path))
    report["tabs"] = [t for t in old.get("tabs", []) if t["tab"] not in sel]

def tab_kind(cmd):
    return "fft" if ("\nfft" in cmd.lower() or cmd.lower().startswith("fft")) else cmd.split()[0][1:].lower()

def sim_command(tab):
    return "".join(c.strip() for c in tab["commands"] if not c.startswith((".kicad", ".save", ".probe")))

kinds = [tab_kind(sim_command(t)) for t in js["tabs"]]
if any(sel and n in sel and k == "fft" for n, k in enumerate(kinds, 1)) and "tran" in kinds:
    sel.add(kinds.index("tran") + 1)          # an FFT tab needs the TRAN tab's result
tran_plot = None

for n, tab in enumerate(js["tabs"], start=1):
    if sel and n not in sel:
        continue
    cmds = tab["commands"]
    sim_cmd = sim_command(tab)
    save_all = ".save all" in cmds
    kind = tab_kind(sim_cmd)
    t0 = time.time()
    if kind == "fft":
        if tran_plot is None:
            raise SystemExit("FFT tab needs a TRAN tab run first")
        ng.cmd(f"setplot {tran_plot}")
        for line in sim_cmd.split("\n"):
            ng.cmd(line)
    else:
        net = body + ([".save all"] if save_all else []) + [sim_cmd, ".end"]
        ng.load("\n".join(net), keep_plots=True)
        ng.run()
    secs = round(time.time() - t0, 1)
    plot = ng.cur_plot()
    if kind == "tran" and tran_plot is None:
        tran_plot = plot
    if kind != "fft":
        for i, u in enumerate(user):
            ng.cmd(f"let user{i} = {quote_net_names(u)}")
    x = ng.vec("time" if kind == "tran" else "frequency")
    known = {f"V({nn})": SPT_V for nn in netnames} if save_all else {}
    res = {"tab": n, "command": sim_cmd, "spice_plot": plot, "run_seconds": secs,
           "ran": x is not None and len(x) > 1,
           "points": 0 if x is None else int(len(x)), "traces": []}
    data = {"x": x.real if x is not None else np.array([])}
    for tr in tab.get("traces", []):
        vec, ty = vector_name(tr["signal"])
        saved_ty = tr["trace_type"] & YMASK
        if kind == "fft":
            tok = sim_cmd.split()         # rebuildSignalsGrid(): every word after 'fft'
            fft_sigs = tok[[t.lower() for t in tok].index("fft") + 1:] if "fft" in [t.lower() for t in tok] else []
            res["fft_signals_listed"] = fft_sigs
            # post-run: a trace survives only if it is a circuit signal (V(net) with
            # '.save all') or a user signal - a listed FFT word alone is not enough
            kept = vec in fft_sigs and known.get(vec) is not None and ty == saved_ty
        elif vec.startswith("user"):
            if kind == "ac":
                kept = (ty & ~(SPT_GAIN | SPT_PHASE)) | (saved_ty & (SPT_GAIN | SPT_PHASE)) == saved_ty
            else:
                kept = ty == saved_ty
        else:
            kept = known.get(vec) is not None and ty == saved_ty
        y = ng.vec(vec)
        ent = {"signal": tr["signal"], "vector": vec, "kept_after_run": bool(kept),
               "has_data": y is not None}
        if y is not None:
            y = np.abs(y) if np.iscomplexobj(y) else y
            data[tr["signal"]] = y[: len(x)]
        res["traces"].append(ent)
    # ---- 6. compare with run_sims.py
    if kind == "tran":
        r = ref["tran"]; tg = r["t"]; xs = x.real
        for sig, key in (("V(VBUCK)-V(GNDF)", "vbuck"), ("V(VFIN)-V(GNDF)", "vfin"), ("V(ISUP)", "isup")):
            if sig in data:
                k = np.interp(tg, xs, data[sig])
                d = np.abs(k - r[key])
                c = next(e for e in res["traces"] if e["signal"] == sig)
                c["max_abs_diff_vs_scripts"] = float(f"{d.max():.3g}")
                c["max_abs_diff_ripple_averaged"] = float(f"{np.abs(np.convolve(k - r[key], np.ones(34) / 34, 'valid')).max():.3g}")
                c["peak_kicad"] = round(float(k.max()), 3); c["peak_scripts"] = round(float(r[key].max()), 3)
    elif kind == "fft":
        # scripts: Hann FFT of the same transient's AN port voltage (sim/results/tran_base_ss.npz)
        ss = np.load(os.path.join(RES, "tran_base_ss.npz")); ts = ss["t"]
        fr = x.real
        for c in res["traces"]:
            sig = c["signal"]; key = sig[2:-1].lower()            # V(LISNP) -> lisnp
            if sig not in data or key not in ss:
                continue
            w = np.hanning(len(ts)); sp = 2 * np.abs(np.fft.rfft((ss[key] - ss[key].mean()) * w)) / w.sum()
            fs = np.fft.rfftfreq(len(ts), ts[1] - ts[0])
            m = 20 * np.log10(np.abs(data[sig]) + 1e-30)
            rows = []
            for h in range(1, 11):
                f0 = h / 684.93e-9
                j = (fr > f0 * 0.995) & (fr < f0 * 1.005); js = (fs > f0 * 0.995) & (fs < f0 * 1.005)
                rows.append([round(f0 / 1e6, 2), round(float(m[j].max()), 1),
                             round(float(20 * np.log10(sp[js].max() / np.sqrt(2) / 1e-6)), 1)])
            c["harmonics_MHz_kicad_scripts_dBuV"] = rows
            c["max_diff_dB_vs_scripts"] = float(f"{max(abs(a - b) for _, a, b in rows):.2g}")
    else:
        r = ref["ac"]
        for sig, key in (("V(ISUP) (gain)", "isup"), ("V(VBUCK)-V(GNDF) (gain)", "zout")):
            if sig in data:
                kd = 20 * np.log10(np.interp(r["f"], x.real, data[sig]))
                sd = 20 * np.log10(np.abs(r[key]))
                c = next(e for e in res["traces"] if e["signal"] == sig)
                c["max_diff_dB_vs_scripts"] = float(f"{np.max(np.abs(kd - sd)):.3g}")
    if kind == "fft":          # keep the file small: 150 kHz - 30 MHz only
        band = (data["x"] >= 100e3) & (data["x"] <= 40e6)
        data = {k: v[band] for k, v in data.items()}
    np.savez(os.path.join(RES, f"kicad_tab{n}.npz"), **{k.replace(" ", "_"): v for k, v in data.items()})
    report["tabs"].append(res)
    report["tabs"].sort(key=lambda t: t["tab"])
    json.dump(report, open(out_path, "w"), indent=2)
    print(json.dumps(res), flush=True)
print("workbook problems:", problems or "none")
