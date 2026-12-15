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
     command appended
  3. send KiCad's ngspice settings ("set ngbehavior=ltpsa" for model_mode 4)
  4. run, then define the user signals with "let userN = ..." after quoting net
     names exactly like quoteNetNames()
  5. decide, like the post-run code in SIMULATOR_FRAME_UI, which saved traces
     KiCad keeps (name + Y-axis type must match a known signal) and fetch their
     data with ngGet_Vec_Info(name) (magnitude for complex = GetGainVector)
  6. compare with sim/results/{tran_base,ac_base}.npz from run_sims.py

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
sch_cmd = next(l for l in cir if is_sim(l))
body = [l for l in cir if not is_sim(l) and l.strip().lower() != ".end"]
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

for n, tab in enumerate(js["tabs"], start=1):
    if sel and n not in sel:
        continue
    cmds = tab["commands"]
    sim_cmd = "".join(c.strip() for c in cmds if not c.startswith((".kicad", ".save", ".probe")))
    save_all = ".save all" in cmds
    kind = sim_cmd.split()[0][1:].lower()
    net = body + ([".save all"] if save_all else []) + [sim_cmd, ".end"]
    t0 = time.time()
    ng.load("\n".join(net))
    ng.run()
    secs = round(time.time() - t0, 1)
    for i, u in enumerate(user):
        ng.cmd(f"let user{i} = {quote_net_names(u)}")
    x = ng.vec("time" if kind == "tran" else "frequency")
    known = {f"V({nn})": SPT_V for nn in netnames} if save_all else {}
    res = {"tab": n, "command": sim_cmd, "run_seconds": secs, "ran": x is not None and len(x) > 1,
           "points": 0 if x is None else int(len(x)), "traces": []}
    data = {"x": x.real if x is not None else np.array([])}
    for tr in tab.get("traces", []):
        vec, ty = vector_name(tr["signal"])
        saved_ty = tr["trace_type"] & YMASK
        if vec.startswith("user"):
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
        for sig, key in (("V(VBUCK)-V(GNDF)", "vbuck"), ("V(VFIN)-V(GNDF)", "vfin"), ("I(V1)*(-1)", "isup")):
            if sig in data:
                k = np.interp(tg, xs, data[sig])
                d = np.abs(k - r[key])
                c = next(e for e in res["traces"] if e["signal"] == sig)
                c["max_abs_diff_vs_scripts"] = float(f"{d.max():.3g}")
                c["max_abs_diff_ripple_averaged"] = float(f"{np.abs(np.convolve(k - r[key], np.ones(34) / 34, 'valid')).max():.3g}")
                c["peak_kicad"] = round(float(k.max()), 3); c["peak_scripts"] = round(float(r[key].max()), 3)
    else:
        r = ref["ac"]
        for sig, key in (("I(V1) (gain)", "isup"), ("V(VBUCK)-V(GNDF) (gain)", "zout")):
            if sig in data:
                kd = 20 * np.log10(np.interp(r["f"], x.real, data[sig]))
                sd = 20 * np.log10(np.abs(r[key]))
                c = next(e for e in res["traces"] if e["signal"] == sig)
                c["max_diff_dB_vs_scripts"] = float(f"{np.max(np.abs(kd - sd)):.3g}")
    np.savez(os.path.join(RES, f"kicad_tab{n}.npz"), **{k.replace(" ", "_"): v for k, v in data.items()})
    report["tabs"].append(res)
    report["tabs"].sort(key=lambda t: t["tab"])
    json.dump(report, open(out_path, "w"), indent=2)
    print(json.dumps(res), flush=True)
print("workbook problems:", problems or "none")
