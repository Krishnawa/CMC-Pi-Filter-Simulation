#!/usr/bin/env python3
"""Generate input_filter.kicad_sch (KiCad 10) for the 32 V -> CMC -> pi -> buck
input filter.  Symbols are copied from the installed KiCad libraries and
embedded in the schematic, every part carries a SPICE model.

Usage:  python3 tools/gen_schematic.py   (from the project folder)

The file is first written in the KiCad 9 s-expression layout (version 20250114)
and then re-saved by KiCad 10 itself ("kicad-cli sch upgrade --force", flatpak
org.kicad.KiCad 10.0.9), so the result is native KiCad 10 (version 20260306)
and opens without the "created by an older version" notice.
"""
import os, re, uuid

LIBDIR = "/var/lib/flatpak/runtime/org.kicad.KiCad.Library.Symbols/x86_64/stable/active/files/symbols/"
HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
OUT = os.path.join(PROJ, "input_filter.kicad_sch")
MODEL_LIB = "models/input_filter.lib"
PROJECT = "input_filter"
ROOT_UUID = "6f1c3c1e-6a9d-4d61-9a63-2f0d2b5c1a01"

U = lambda: str(uuid.uuid4())


def extract(lib, name):
    s = open(LIBDIR + lib + ".kicad_sym").read()
    i = s.find('\n\t(symbol "%s"\n' % name) + 1
    assert i > 0, (lib, name)
    depth, j = 0, i
    while True:
        c = s[j]
        if c == '"':
            j += 1
            while s[j] != '"':
                j += 2 if s[j] == "\\" else 1
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                break
        j += 1
    body = s[i:j + 1]
    # lib_symbols entries carry the library prefix on the top symbol only
    return body.replace('(symbol "%s"' % name, '(symbol "%s:%s"' % (lib, name), 1)


def q(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


def prop(name, value, x, y, hide=True, angle=0, justify=None):
    j = f"(justify {justify})" if justify else ""
    h = "(hide yes)" if hide else ""
    return (f'\t\t(property {q(name)} {q(value)}\n\t\t\t(at {x:.2f} {y:.2f} {angle})\n'
            f'\t\t\t{h}\n\t\t\t(effects (font (size 1.27 1.27)) {j})\n\t\t)\n')


parts, wires, labels, texts, junctions, lib_ids = [], [], [], [], [], set()


def sym(lib_id, ref, value, x, y, rot=0, pins=("1", "2"), sim=None, bom=True,
        excl_sim=False, dnp=False, refpos=None, valpos=None, footprint="", show_params=False,
        mirror=None, desc="", para=None, parapos=None):
    lib_ids.add(lib_id)
    rx, ry = refpos or (x + 3.81, y - 1.27)
    vx, vy = valpos or (x + 3.81, y + 1.27)
    m = f"\t\t(mirror {mirror})\n" if mirror else ""
    s = (f'\t(symbol\n\t\t(lib_id {q(lib_id)})\n\t\t(at {x:.2f} {y:.2f} {rot})\n{m}\t\t(unit 1)\n'
         f'\t\t(exclude_from_sim {"yes" if excl_sim else "no"})\n\t\t(in_bom {"yes" if bom else "no"})\n'
         f'\t\t(on_board {"yes" if bom else "no"})\n\t\t(dnp {"yes" if dnp else "no"})\n\t\t(uuid {q(U())})\n')
    fa = 90 if rot == 90 else 0
    s += prop("Reference", ref, rx, ry, hide=ref.startswith("#"), justify="left", angle=fa)
    s += prop("Value", value, vx, vy, hide=False, justify="left", angle=fa)
    s += prop("Footprint", footprint, x, y)
    s += prop("Datasheet", "", x, y)
    s += prop("Description", desc, x, y)
    if para:  # visible parasitic summary (values are inside the SPICE subcircuit)
        px, py = parapos or (vx, vy + 2.54)
        for i, line in enumerate([para] if isinstance(para, str) else para):
            s += prop("Parasitics" + ("" if i == 0 else f" {i + 1}"), line, px, py + 2.54 * i,
                      hide=False, justify="left", angle=fa)
    for k, v in (sim or {}).items():
        vis = show_params and k == "Sim.Params"
        s += prop(k, v, vx, vy + 2.54, hide=not vis, justify="left")
    for p in pins:
        s += f'\t\t(pin {q(p)} (uuid {q(U())}))\n'
    s += (f'\t\t(instances\n\t\t\t(project {q(PROJECT)}\n\t\t\t\t(path "/{ROOT_UUID}"\n'
          f'\t\t\t\t\t(reference {q(ref)})\n\t\t\t\t\t(unit 1)\n\t\t\t\t)\n\t\t\t)\n\t\t)\n\t)\n')
    parts.append(s)


def wire(*pts):
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        wires.append(f'\t(wire (pts (xy {x1:.2f} {y1:.2f}) (xy {x2:.2f} {y2:.2f}))\n'
                     f'\t\t(stroke (width 0) (type default))\n\t\t(uuid {q(U())})\n\t)\n')


def label(name, x, y, rot=0):
    """Global labels: SPICE net name = label name (no '/' sheet prefix),
    so behavioural-source expressions can use V(VBUCK,GNDF) etc."""
    just = "left" if rot in (0, 90) else "right"
    labels.append(f'\t(global_label {q(name)}\n\t\t(shape passive)\n\t\t(at {x:.2f} {y:.2f} {rot})\n'
                  f'\t\t(effects (font (size 1.27 1.27)) (justify {just}))\n\t\t(uuid {q(U())})\n'
                  f'\t\t(property "Intersheetrefs" "${{INTERSHEET_REFS}}"\n\t\t\t(at {x:.2f} {y:.2f} 0)\n'
                  f'\t\t\t(effects (font (size 1.27 1.27)) (hide yes))\n\t\t)\n\t)\n')


def junction(x, y):
    junctions.append(f'\t(junction (at {x:.2f} {y:.2f}) (diameter 0) (color 0 0 0 0)\n\t\t(uuid {q(U())})\n\t)\n')


def text(t, x, y, size=1.27, bold=False, excl_sim=True):
    b = "(bold yes)" if bold else ""
    texts.append(f'\t(text {q(t)}\n\t\t(exclude_from_sim {"yes" if excl_sim else "no"})\n'
                 f'\t\t(at {x:.2f} {y:.2f} 0)\n\t\t(effects (font (size {size} {size}) {b}) (justify left top))\n'
                 f'\t\t(uuid {q(U())})\n\t)\n')


def subckt(name, pins="1=1 2=2"):
    return {"Sim.Device": "SUBCKT", "Sim.Library": MODEL_LIB, "Sim.Name": name, "Sim.Pins": pins}


# ---------------------------------------------------------------- geometry
TOP, BOT = 50.8, 81.28          # + rail and return rail (y, mm)
X_V1 = 38.1
X_CAN, X_LAN, X_PT, X_CAB, X_DUT = 63.5, 76.2, 88.9, 104.14, 121.92     # CISPR 25 test setup
DX = 68.58                                                               # filter + buck moved right
X_FL, X_C1, X_L1, X_C2, X_CD, X_B1, X_IT = [x + DX for x in (81.28, 101.6, 119.38, 137.16, 165.1, 198.12, 284.48)]
GN = iter(range(80, 99))


def gnd(x, y):
    sym("Simulation_SPICE:0", "#GND%02d" % next(GN), "0", x, y, pins=("1",), bom=False,
        refpos=(x, y + 6), valpos=(x + 2.54, y + 2.54))


def box(x1, y1, x2, y2, title):
    """Dashed frame + title: shows a beginner which parts form which section."""
    texts.append(f'\t(rectangle\n\t\t(start {x1:.2f} {y1:.2f})\n\t\t(end {x2:.2f} {y2:.2f})\n'
                 f'\t\t(stroke (width 0.3) (type dash) (color 0 0 194 1))\n\t\t(fill (type none))\n'
                 f'\t\t(uuid {q(U())})\n\t)\n')
    text(title, x1 + 1.27, y1 + 1.27, size=1.4, bold=True)


# --- 32 V supply, hot-plug step (sim only)
sym("Simulation_SPICE:VPWL", "V1", "32V hot-plug", X_V1, 66.04,
    sim={"Sim.Device": "V", "Sim.Type": "PWL", "Sim.Pins": "1=+ 2=-", "Sim.Params": 'pwl="0 0 1u 32"'},
    bom=False, refpos=(X_V1 + 3.81, 63.5), valpos=(X_V1 + 3.81, 66.04), show_params=True,
    desc="32 V bench supply (CISPR 25 setup), connected at t=0 with 1 us rise (hot-plug worst case)")
wire((X_V1, 60.96), (X_V1, TOP), (X_LAN - 3.81, TOP))
wire((X_V1, 71.12), (X_V1, BOT), (X_LAN - 3.81, BOT))
junction(X_CAN, TOP)
sym("Simulation_SPICE:0", "#GND01", "0", X_V1, BOT + 2.54, pins=("1",), bom=False,
    refpos=(X_V1, BOT + 6), valpos=(X_V1 + 1.27, BOT + 5.08))
wire((X_V1, BOT), (X_V1, BOT + 2.54))
sym("power:PWR_FLAG", "#FLG01", "PWR_FLAG", X_V1 - 7.62, BOT, pins=("1",), bom=False, excl_sim=True,
    refpos=(X_V1 - 7.62, BOT - 6.35), valpos=(X_V1 - 12.7, BOT - 3.81))
wire((X_V1 - 7.62, BOT), (X_V1, BOT))
junction(X_V1, BOT)

# --- CISPR 25 artificial networks (AN, "LISN"), one per supply line (lab equipment, sim only)
#  CISPR 25: 5 uH series, 1 uF on the supply side, measuring port 0.1 uF -> 50 ohm receiver.
#  The 1 kohm discharge resistor across the port (-0.4 dB) is left out.  The return-line
#  AN's 1 uF is shorted because the supply's minus is bonded to the ground plane (= node 0).
sym("Device:C", "CAN1", "1uF", X_CAN, TOP + 8.89, sim={"Sim.Device": "C", "Sim.Params": "c=1u"}, bom=False,
    refpos=(X_CAN + 2.54, TOP + 7.62), valpos=(X_CAN + 2.54, TOP + 10.16),
    desc="CISPR 25 AN: 1 uF at the supply side of the + line network")
wire((X_CAN, TOP), (X_CAN, TOP + 5.08))
wire((X_CAN, TOP + 12.7), (X_CAN, TOP + 15.24))
gnd(X_CAN, TOP + 15.24)


def an_line(n, y, down):
    """5 uH series inductor + measuring port (0.1 uF + 50 ohm receiver) of one AN."""
    sym("Device:L", f"LAN{n}", "5uH", X_LAN, y, rot=90, sim={"Sim.Device": "L", "Sim.Params": "l=5u"}, bom=False,
        refpos=(X_LAN - 2.54, y - 7.62) if down < 0 else (X_LAN - 2.54, y + 5.08),
        valpos=(X_LAN - 2.54, y - 5.08) if down < 0 else (X_LAN - 2.54, y + 7.62),
        desc="CISPR 25 artificial network: 5 uH series inductor")
    wire((X_LAN + 3.81, y), (X_CAB - 3.81, y))
    junction(X_PT, y)
    yc = y + 8.89
    sym("Device:C", f"CMA{n}", "0.1uF", X_PT, yc, sim={"Sim.Device": "C", "Sim.Params": "c=0.1u"}, bom=False,
        refpos=(X_PT + 2.54, yc - 1.27), valpos=(X_PT + 2.54, yc + 1.27),
        desc="CISPR 25 AN: coupling capacitor to the 50 ohm measuring port")
    wire((X_PT, y), (X_PT, yc - 3.81))
    wire((X_PT, yc + 3.81), (X_PT, y + 15.24))
    label("LISNP" if n == 1 else "LISNN", X_PT, y + 15.24, rot=180)
    yr = y + 19.05
    sym("Device:R", f"RRX{n}", "50R receiver", X_PT, yr, sim={"Sim.Device": "R", "Sim.Params": "r=50"}, bom=False,
        refpos=(X_PT + 2.54, yr - 1.27), valpos=(X_PT + 2.54, yr + 1.27),
        desc="EMI receiver input (50 ohm) on the AN measuring port")
    wire((X_PT, yr + 3.81), (X_PT, y + 25.4))
    gnd(X_PT, y + 25.4)


an_line(1, TOP, -1)
an_line(2, BOT, +1)

# --- CISPR 25 test harness, 200 mm per line (sim only)
sym("Device:L", "LCAB1", "Harness 200 mm", X_CAB, TOP, rot=90, sim=subckt("HARNESS_200MM"), bom=False,
    refpos=(X_CAB - 3.81, TOP - 7.62), valpos=(X_CAB - 3.81, TOP - 5.08), para="R 4.2mΩ  L 0.21µH",
    parapos=(X_CAB - 3.81, TOP - 2.54),
    desc="CISPR 25 test harness, + conductor: 200 mm of 0.82 mm2 copper, 50 mm above ground plane")
sym("Device:L", "LCAB2", "Harness 200 mm", X_CAB, BOT, rot=90, sim=subckt("HARNESS_200MM"), bom=False,
    refpos=(X_CAB + 10.16, BOT + 7.62), valpos=(X_CAB + 10.16, BOT + 10.16), para="R 4.2mΩ  L 0.21µH",
    parapos=(X_CAB + 10.16, BOT + 12.7),
    desc="CISPR 25 test harness, return conductor: 200 mm of 0.82 mm2 copper")
# --- 0 V ammeter: current into the board (I(VDUT1) > 0 = current drawn by the product)
wire((X_CAB + 3.81, TOP), (X_DUT - 5.08, TOP))
sym("Simulation_SPICE:VDC", "VDUT1", "0V ammeter", X_DUT, TOP, rot=90, bom=False,
    sim={"Sim.Device": "V", "Sim.Type": "DC", "Sim.Pins": "1=+ 2=-", "Sim.Params": "dc=0"},
    refpos=(X_DUT + 10.16, TOP + 6.35), valpos=(X_DUT + 10.16, TOP + 8.89),
    desc="0 V source used as an ammeter: I(VDUT1) = current drawn by the board")
wire((X_DUT + 5.08, TOP), (X_FL - 5.08, TOP))
box(X_CAN - 3.81, TOP - 19.05, X_DUT - 6.35, BOT + 29.21,
    "CISPR 25 TEST SETUP - lab, not on the PCB\n2 x AN (5µH / 50Ω) + 200 mm harness")

# --- common-mode choke  (pin1/3 supply side, pin2/4 filter side)
FLY = TOP + 2.54
sym("Filter:Choke_CommonMode_FerriteCore_1234", "FL1", "CMC 2x1mH 1A", X_FL, FLY,
    pins=("1", "2", "3", "4"), sim=subckt("CMC_1MH_1A", "1=1 2=2 3=3 4=4"),
    refpos=(X_FL - 15.24, TOP - 12.7), valpos=(X_FL - 15.24, TOP - 10.16),
    desc="Common-mode choke, 2 x 1 mH, >=1 A, >=50 V, DCR <=0.1 ohm/line",
    para=("DCR 0.1Ω/line  k 0.996", "Cw 8pF+20Ω  Rcore 8k"), parapos=(X_FL - 15.24, TOP - 7.62))
wire((X_FL - 5.08, FLY + 2.54), (X_FL - 7.62, FLY + 2.54), (X_FL - 7.62, BOT), (X_CAB + 3.81, BOT))
wire((X_FL + 5.08, TOP), (X_L1 - 3.81, TOP))
wire((X_FL + 5.08, FLY + 2.54), (X_FL + 7.62, FLY + 2.54), (X_FL + 7.62, BOT), (X_IT, BOT))
label("VFIN", X_C1 + 3.81, TOP)
label("GNDF", X_C1 + 3.81, BOT)
box(X_FL - 16.51, TOP - 19.05, X_FL + 10.16, BOT + 5.08, "COMMON-MODE FILTER\n(CMC)")

# --- pi filter
CY = 66.04


def shunt(lib, ref, val, x, model, **kw):
    sym(lib, ref, val, x, CY, sim=subckt(model), refpos=(x + 2.54, CY - 2.54), valpos=(x + 2.54, CY), **kw)
    wire((x, TOP), (x, CY - 3.81))
    wire((x, CY + 3.81), (x, BOT))
    junction(x, TOP)
    junction(x, BOT)


shunt("Device:C", "C1", "22uF 50V", X_C1, "C_22U_50V", footprint="Capacitor_SMD:C_1210_3225Metric",
      desc="Pi-filter input capacitor, X7R MLCC", para="ESR 5mΩ  ESL 1nH")
sym("Device:L", "L1", "1uH 3A", X_L1, TOP, rot=90, sim=subckt("L_1U_3A"),
    footprint="Inductor_SMD:L_Bourns_SRP5030T", desc="Pi-filter series inductor, shielded, DCR 25 mohm",
    refpos=(X_L1 + 2.54, TOP - 7.62), valpos=(X_L1 + 2.54, TOP - 5.08),
    para="DCR 25mΩ  Cp 5pF+20Ω  Rp 5k", parapos=(X_L1 + 12.7, TOP - 2.54))
wire((X_L1 + 3.81, TOP), (X_IT, TOP))
shunt("Device:C", "C2", "10uF 50V", X_C2, "C_10U_50V", footprint="Capacitor_SMD:C_1210_3225Metric",
      desc="Pi-filter output capacitor / buck input capacitor, X7R MLCC", para="ESR 5mΩ  ESL 0.7nH")
label("VBUCK", X_C2 + 2.54, TOP)
shunt("Device:C_Polarized", "CD1", "47uF 50V (option)", X_CD, "CDAMP_47U", excl_sim=True, dnp=True,
      footprint="Capacitor_SMD:CP_Elec_6.3x7.7",
      desc="OPTIONAL damping capacitor (electrolytic, ESR 0.3 ohm). Excluded from sim by default.",
      para="ESR 0.3Ω  ESL 5nH")
box(X_C1 - 6.35, TOP - 15.24, X_CD + 24.13, BOT + 5.08,
    "DIFFERENTIAL-MODE PI FILTER  C1 - L1 - C2  (+ optional CD1 damping)")

# --- buck converter behavioural model (sim only)
sym("Simulation_SPICE:BSOURCE", "B1", "Buck load", X_B1, CY, bom=False,
    sim={"Sim.Device": "SPICE",
         "Sim.Params": 'type="B" model="i = {PIN}*V(EN)*V(PWM)/{DUTY}/max(V(VSNS),10)"'},
    refpos=(X_B1 + 3.81, CY - 2.54), valpos=(X_B1 + 3.81, CY), show_params=True,
    desc="Buck input current: 1.46 MHz pulses, constant input power PIN, soft-started by EN")
wire((X_B1, TOP), (X_B1, CY - 5.08))
wire((X_B1, CY + 5.08), (X_B1, BOT))
junction(X_B1, TOP)
junction(X_B1, BOT)
# AC test current source for .ac analysis (0 A in transient)
sym("Simulation_SPICE:ISIN", "ITEST1", "AC test 1A", X_IT, CY, bom=False,
    sim={"Sim.Device": "I", "Sim.Type": "SIN", "Sim.Pins": "1=- 2=+", "Sim.Params": "dc=0 ampl=0 f=1k ac=1"},
    refpos=(X_IT + 3.81, CY - 2.54), valpos=(X_IT + 3.81, CY), show_params=True,
    desc="1 A AC test current injected into VBUCK for .ac analysis; zero in transient")
wire((X_IT, TOP), (X_IT, CY - 5.08))
wire((X_IT, CY + 5.08), (X_IT, BOT))
box(X_B1 - 5.08, TOP - 8.89, X_IT + 33.02, BOT + 5.08, "BUCK CONVERTER (behavioural model, sim only)")

# --- buck control signals (sim only): switching gate, soft-start enable, Vin sense LPF
GY = 132.08
# load profile (0..1 x full load): soft-start 0.1-0.6 ms, full load until 1.5 ms,
# load dropped to 0 in 1 us (load release), back to full load in 1 us at 2.0 ms
# (worst-case load step, no soft start).  Edges are offset 0.3 us from PWM edges.
EN_PWL = "0 0 100u 0 600u 1 1.5003m 1 1.5013m 0 2.0003m 0 2.0013m 1"
TRAN = ".tran 2n 3m 0 20n"
AC = ".ac dec 200 100 200Meg"


def src_to_gnd(lib_id, ref, val, x, params, typ, netname):
    sym(lib_id, ref, val, x, GY, bom=False,
        sim={"Sim.Device": "V", "Sim.Type": typ, "Sim.Pins": "1=+ 2=-", "Sim.Params": params},
        refpos=(x + 3.81, GY - 2.54), valpos=(x + 3.81, GY), show_params=True)
    wire((x, GY - 5.08), (x, GY - 10.16))
    label(netname, x, GY - 10.16)
    wire((x, GY + 5.08), (x, GY + 7.62))
    sym("Simulation_SPICE:0", "#GND%02d" % (len(parts) + 1), "0", x, GY + 7.62, pins=("1",), bom=False,
        refpos=(x, GY + 11), valpos=(x + 1.27, GY + 10.16))


src_to_gnd("Simulation_SPICE:VPULSE", "VPWM1", "1.46MHz switching", 63.5,
           "y1=0 y2=1 td=0 tr=5n tf=5n tw=73.5n per=684.93n", "PULSE", "PWM")
src_to_gnd("Simulation_SPICE:VPWL", "VEN1", "soft-start + load step", 127.0,
           'pwl="' + EN_PWL + '"', "PWL", "EN")
# Vin sense: B2 copies V(VBUCK,GNDF) to ground-referenced node, RS/CS low-pass ~20 kHz
XB2, XRS, XCS = 205.74, 228.6, 251.46
sym("Simulation_SPICE:BSOURCE", "B2", "Vin sense", XB2, GY, bom=False,
    sim={"Sim.Device": "SPICE", "Sim.Params": 'type="B" model="v = V(VBUCK,GNDF)"'},
    refpos=(XB2 + 3.81, GY - 2.54), valpos=(XB2 + 3.81, GY), show_params=True,
    desc="Buck input-voltage sense (models control loop bandwidth via RS/CS)")
wire((XB2, GY - 5.08), (XB2, GY - 10.16), (XRS - 3.81, GY - 10.16))
wire((XB2, GY + 5.08), (XB2, GY + 7.62))
sym("Simulation_SPICE:0", "#GND90", "0", XB2, GY + 7.62, pins=("1",), bom=False,
    refpos=(XB2, GY + 11), valpos=(XB2 + 1.27, GY + 10.16))
sym("Device:R", "RS1", "8k", XRS, GY - 10.16, rot=90, bom=False,
    sim={"Sim.Device": "R", "Sim.Params": "r=8k"},
    refpos=(XRS - 2.54, GY - 15.24), valpos=(XRS - 2.54, GY - 12.7))
wire((XRS + 3.81, GY - 10.16), (XCS, GY - 10.16), (XCS, GY - 3.81))
label("VSNS", XRS + 5.08, GY - 10.16)
sym("Device:C", "CS1", "1n", XCS, GY, bom=False,
    sim={"Sim.Device": "C", "Sim.Params": "c=1n"},
    refpos=(XCS + 2.54, GY - 2.54), valpos=(XCS + 2.54, GY))
wire((XCS, GY + 3.81), (XCS, GY + 7.62))
sym("Simulation_SPICE:0", "#GND91", "0", XCS, GY + 7.62, pins=("1",), bom=False,
    refpos=(XCS, GY + 11), valpos=(XCS + 1.27, GY + 10.16))

# Board input-current probe: B3 is an ideal voltage source on its own node, so it loads
# nothing.  V(ISUP) = current drawn by the board (through the ammeter VDUT1), 1 V per 1 A.
# A node voltage is listed by KiCad in every analysis (a source current is not), so the
# TRAN and AC tabs plot V(ISUP) directly.
XB3, YB3 = 228.6, 167.64
sym("Simulation_SPICE:BSOURCE", "B3", "Supply current probe", XB3, YB3, bom=False,
    sim={"Sim.Device": "SPICE", "Sim.Params": 'type="B" model="v = I(VDUT1)"'},
    refpos=(XB3 + 3.81, YB3 - 2.54), valpos=(XB3 + 3.81, YB3), show_params=True,
    desc="Simulation-only probe: V(ISUP) = board input current, 1 V per A (no load on the circuit)")
wire((XB3, YB3 - 5.08), (XB3, YB3 - 10.16))
label("ISUP", XB3, YB3 - 10.16)
wire((XB3, YB3 + 5.08), (XB3, YB3 + 7.62))
sym("Simulation_SPICE:0", "#GND92", "0", XB3, YB3 + 7.62, pins=("1",), bom=False,
    refpos=(XB3, YB3 + 11), valpos=(XB3 + 1.27, YB3 + 10.16))
text("V(ISUP) = current drawn by the board (1 V = 1 A).\n"
     "B3 only copies I(VDUT1); it does not load the circuit.", XB3 + 3.81, YB3 + 6.35)

# --- text: title, notes and SPICE directives
text("32 V input filter:  supply -> common-mode choke -> pi filter (22uF / 1uH / 10uF) -> 3.3 V 1.5 A buck @ 1.46 MHz",
     25.4, 22.86, size=2.0, bold=True)
text("Real parts: FL1, C1, L1, C2 (+ optional CD1).  V1, LCAB1/2, B1, ITEST1, VPWM1, VEN1, B2, RS1, CS1, B3 and the CISPR 25 test setup are simulation-only models\n"
     "(not in BOM / PCB).  SPICE models: models/input_filter.lib.  FL1 pins 1/3 = supply side, 2/4 = filter side; return line runs through 3-4.",
     25.4, 27.94)
text("Buck converter behavioural model: input power PIN = 3.3 V x 1.5 A / 0.9 = 5.5 W -> 0.172 A average at 32 V.\n"
     "B1 draws 1.46 MHz current pulses (duty 11.5 %, ~1.5 A peak) whose size follows PIN / Vin (constant power,\n"
     "negative input resistance -Vin^2/PIN = -186 ohm) below ~20 kHz (RS1/CS1 = control-loop bandwidth).\n"
     "VEN1 = load profile: soft-start 0.1-0.6 ms, load released at 1.5 ms, full 0->1.5 A load step in 1 us at 2.0 ms.\n"
     "ITEST1 injects 1 A AC into VBUCK for the .ac analysis (0 A in transient).",
     25.4, 151.13)
text("PARASITICS (inside each part's SPICE subcircuit, models/input_filter.lib)\n"
     "FL1  CMC 2x1mH : DCR 0.10 Ω per line, winding C 8 pF + 20 Ω loss (SRF ~1.8 MHz), core loss 8 kΩ, k=0.996 (leakage 4 µH/line)\n"
     "C1   22µF 1210 : ESR 5 mΩ, ESL 1.0 nH (incl. pads/vias)       derated variant: 9 µF at 32 V\n"
     "L1   1µH       : DCR 25 mΩ, parallel C 5 pF + 20 Ω loss (SRF ~71 MHz), core/AC loss 5 kΩ\n"
     "C2   10µF 1210 : ESR 5 mΩ, ESL 0.7 nH                          derated variant: 4 µF at 32 V\n"
     "CD1  47µF elec.: ESR 0.30 Ω, ESL 5 nH (optional damping)\n"
     "LCAB1/LCAB2    : CISPR 25 harness, 200 mm 0.82 mm² Cu, 50 mm over ground plane: R 4.2 mΩ, L 0.21 µH each\n"
     "LAN1/2, CAN1, CMA1/2, RRX1/2 : CISPR 25 artificial networks 5 µH / 50 Ω (ideal parts, the standard's nominal values)",
     25.4, 171.45)
# KiCad treats each text item as ONE directive and only recognises (and strips, when a
# Simulator tab runs its own analysis) an analysis line that starts its own text item.
# A .tran inside the .param block would be sent with every tab, so the AC tabs would run
# the transient too and end on the wrong plot.  Keep the analysis line on its own.
text(".param PIN=5.5 DUTY=0.11461\n.options method=gear", 266.7, 90.17, excl_sim=False)
text(TRAN, 266.7, 97.79, excl_sim=False)
text("Inspect > Simulator opens input_filter.wbk with 4 ready tabs (press Run on each):\n"
     "  1  TRAN  " + TRAN + "  : hot-plug, soft-start, load release/step, ripple\n"
     "       traces V(VBUCK)-V(GNDF), V(VFIN)-V(GNDF), V(ISUP) (= board input current, 1 V = 1 A)\n"
     "  2  AC    " + AC + "  : V(ISUP) gain = board input current per 1 A of buck current (attenuation)\n"
     "  3  AC    " + AC + "  : V(VBUCK)-V(GNDF) gain = filter output impedance (dB ohm)\n"
     "  4  FFT   V(LISNP), V(LISNN) = CISPR 25 AN port voltages from tab 1 (2.8-3.0 ms, Hann), dB = dBuV rms\n"
     "       as an EMI receiver reads it (run tab 1 first).  CISPR 25 Class 5 average limit: 50 / 34 / 33 / 24 / 18 dBuV\n"
     "Set CD1 'Exclude from simulation' off to try the damping capacitor.",
     266.7, 105.41)

# ---------------------------------------------------------------- assemble
lib_syms = "".join(extract(*lid.split(":")) + "\n" for lid in sorted(lib_ids))
doc = (f'(kicad_sch\n\t(version 20250114)\n\t(generator "eeschema")\n\t(generator_version "9.0")\n'
       f'\t(uuid {q(ROOT_UUID)})\n\t(paper "A3")\n'
       f'\t(title_block\n\t\t(title "32 V buck input filter: CMC + pi filter")\n\t\t(rev "A")\n'
       f'\t\t(comment 1 "Simulation project - KiCad / ngspice")\n\t)\n'
       f'\t(lib_symbols\n{lib_syms}\t)\n'
       + "".join(junctions) + "".join(wires) + "".join(labels) + "".join(texts) + "".join(parts)
       + '\t(sheet_instances\n\t\t(path "/"\n\t\t\t(page "1")\n\t\t)\n\t)\n\t(embedded_fonts no)\n)\n')
open(OUT, "w").write(doc)
print("wrote", OUT)

# ---------------------------------------------------------------- simulator workbook
# KiCad 10 reads Inspect > Simulator tabs from a JSON workbook (.wbk) whose name is
# stored in the project file under schematic.ngspice.workbook_filename.
import json

WBK = PROJECT + ".wbk"
SPT_V, SPT_I, SPT_GAIN, SPT_TIME, SPT_LINF, SPT_LOGF = 0x1, 0x2, 0x8, 0x100, 0x200, 0x400
BLUE, ORANGE, GREEN = "rgb(37, 125, 224)", "rgb(244, 114, 48)", "rgb(0, 184, 148)"
# Every plotted trace is a user-defined signal (ngspice 'let userN = ...').  KiCad keeps a
# saved trace after Run only if it matches a known signal by name AND by the type it
# guesses from the first letter (V = voltage, I = current), so: no leading '-', and
# differences of two nodes need one.  The board current is the node V(ISUP) (probe B3).
USER = ["V(VBUCK)-V(GNDF)", "V(VFIN)-V(GNDF)"]
OPTS = [".kicad adjustpaths", ".save all"]


# FFT tab: KiCad does 'setplot <tab 1's TRAN plot>' and then runs these ngspice commands
# one by one, and plots the vectors named after 'fft' in dB (so tab 1 must be run first).
#  - the last 200 us (2.8-3.0 ms: buck on, steady state, 292 switching periods) is
#    resampled onto its own 2 ns grid with interpolate() in a new plot.  This does not
#    depend on which tab ran last ('linearize' falls back to a coarse grid after an AC
#    run; 'cutout' and the lin-tstart/lin-tstop variables are ignored in KiCad 10.0.9's
#    ngspice).
#  - V(LISNP), V(LISNN): voltages on the 50 ohm measuring ports of the two CISPR 25
#    artificial networks, x 1e6 / sqrt(2): an EMI receiver reads a steady sine as its rms
#    value, so the plot's dB axis reads dBuV exactly as on the receiver.  The results keep
#    the names V(LISNP)/V(LISNN) because KiCad keeps a saved FFT trace only if it is named
#    like a node voltage of the circuit.
#  - DC removed and a Hann window (1 - cos), whose average is 1, so a sine is read at
#    its full size: the same numbers as sim/plot_results.py's FFT
#  - 'fft ...' must be the last line: KiCad lists every word after 'fft' as a signal
FFT = "\n".join([
    "set fftsrc = $curplot",
    "setplot new",
    "let time = 2.8e-3 + 1e-9 * vector(200000)",
    "settype time time",
    "setscale time",
    "let w = 1 - cos(2 * pi * (time - 2.8e-3) / 200e-6)",
    "let p0 = interpolate({$fftsrc}.lisnp) * 0.70711e6",
    "let n0 = interpolate({$fftsrc}.lisnn) * 0.70711e6",
    "let lisnp = (p0 - mean(p0)) * w",
    "let lisnn = (n0 - mean(n0)) * w",
    "set specwindow=none",
    "fft V(LISNP) V(LISNN)"])


def tab(cmd, traces):
    kind = "FFT" if "\nfft " in cmd else cmd.split()[0][1:].upper()
    return {"analysis": kind, "commands": [cmd] + OPTS,
            "dottedSecondary": True, "showGrid": True, "measurements": [],
            "margins": {"bottom": 45, "left": 70, "right": 70, "top": 30},
            "traces": [{"signal": s, "trace_type": t, "color": c} for s, t, c in traces]}


wbk = {
    "version": 7,
    "last_sch_text_sim_command": TRAN,
    "user_defined_signals": USER,
    "tabs": [
        tab(TRAN, [(USER[0], SPT_V | SPT_TIME, BLUE), (USER[1], SPT_V | SPT_TIME, ORANGE),
                   ("V(ISUP)", SPT_V | SPT_TIME, GREEN)]),
        tab(AC, [("V(ISUP) (gain)", SPT_V | SPT_GAIN | SPT_LOGF, BLUE)]),
        tab(AC, [(USER[0] + " (gain)", SPT_V | SPT_GAIN | SPT_LOGF, ORANGE)]),
        tab(FFT, [("V(LISNP)", SPT_V | SPT_LINF, BLUE), ("V(LISNN)", SPT_V | SPT_LINF, ORANGE)]),
    ],
}
open(os.path.join(PROJ, WBK), "w").write(json.dumps(wbk, indent=2) + "\n")

pro_path = os.path.join(PROJ, PROJECT + ".kicad_pro")
pro = json.load(open(pro_path)) if os.path.exists(pro_path) else {"meta": {"filename": PROJECT + ".kicad_pro", "version": 3}}
pro.setdefault("schematic", {})["ngspice"] = {
    "fix_include_paths": True, "fix_passive_vals": False, "meta": {"version": 0},
    "model_mode": 4, "workbook_filename": WBK}
pro.setdefault("sheets", [[ROOT_UUID, "Root"]])
open(pro_path, "w").write(json.dumps(pro, indent=2) + "\n")
print("wrote", WBK, "and simulator settings in", PROJECT + ".kicad_pro")

# ---------------------------------------------------------------- native KiCad 10 format
import subprocess
subprocess.run(["flatpak", "run", "--command=kicad-cli", "org.kicad.KiCad", "sch", "upgrade", "--force", OUT],
               check=True)
print(open(OUT).read(120).split("\n")[1:4])
