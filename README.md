# 32 V input filter for a 3.3 V buck: common-mode choke + pi filter

A beginner's walk-through of a KiCad 10 / ngspice simulation project.

```
32 V supply ──1 m cable──► common-mode choke ──► pi filter ──► buck converter
                           FL1, 2 x 1 mH          C1 22 µF      3.3 V / 1.5 A out
                                                  L1 1 µH       switching at 1.46 MHz
                                                  C2 10 µF
```

**Why have a filter at all?** A buck converter does not draw a smooth current. 1.46 million times a second
it pulls a ~1.5 A pulse that lasts ~75 ns, then nothing. Without a filter those pulses flow back
through the supply cable, which then acts as an antenna and spreads noise to everything else on the 32 V
rail. The filter gives the pulses a short local path (the capacitors) and puts a high impedance
(the inductors) between them and the cable.

* The **pi filter** (C1, L1, C2) handles **differential-mode** noise: current going out on + and
  coming back on −.
* The **common-mode choke** (FL1) handles **common-mode** noise: current that flows out on *both*
  wires together and comes back through chassis or earth, via stray capacitance from the
  fast-switching node.

![Schematic](docs/img/schematic_detail.png)

Full sheet: [docs/input_filter_schematic.pdf](docs/input_filter_schematic.pdf).
Real parts are FL1, C1, L1, C2 and the optional damping capacitor CD1. Everything else (V1, the cable,
B1, ITEST1, VPWM1, VEN1, B2, RS1, CS1) exists only for the simulation and is not in the BOM or on the PCB.

---

## 1. Open it in KiCad and press Run

1. Open `input_filter.kicad_pro` in KiCad 10 (tested with the Flatpak, 10.0.9). The schematic is
   saved in the native KiCad 10 format (`version 20260306`), so you get no "older version" message.
2. **Inspect → Simulator**. The simulator opens `input_filter.wbk`, which holds three ready tabs:

| Tab | Analysis | Traces | What it shows |
|---|---|---|---|
| 1 | `.tran 2n 3m 0 20n` | `V(VBUCK)-V(GNDF)`, `V(VFIN)-V(GNDF)`, `I(V1)*(-1)` | Hot-plug, soft-start, load release, load step and ripple, all in one 3 ms run (~5 s) |
| 2 | `.ac dec 200 100 200Meg` | `I(V1) (gain)` | Attenuation: supply current per 1 A of buck current |
| 3 | `.ac dec 200 100 200Meg` | `V(VBUCK)-V(GNDF) (gain)` | Filter output impedance (dB Ω), for the stability check |

3. Select a tab and press **Run** (▶). Each tab must be run on its own.

What you should see:

![The three KiCad tabs](docs/img/kicad_tabs.png)

Notes:
* The voltages are measured against `GNDF` (the filter's return rail), not against `0`. The return
  wire and the choke drop a little voltage, so `GNDF` is not quite at 0 V.
* `I(V1)*(-1)` flips the sign of the supply current, because SPICE counts current flowing *into* a
  source's + pin as positive. All traces are "user-defined signals". KiCad only keeps a saved trace
  after Run if it can match it to a known signal, and this is the form it can match.
* To try the damping capacitor, right-click **CD1 → Properties** and untick *Exclude from simulation*.

---

## 2. Parasitics: what real parts add, and where the numbers come from

An ideal 22 µF capacitor is a capacitor at every frequency. A real one also has a little resistance
(**ESR**) and inductance (**ESL**, from its body, pads and vias). Above its *self-resonant frequency*
it behaves like an inductor. Likewise, a real inductor has winding resistance (**DCR**) and
capacitance between its turns (**Cp**), so at high frequency it behaves like a capacitor. These
"parasitics" decide how the filter really performs, so every part has them in its SPICE model
(`models/input_filter.lib`). They are also printed next to each symbol on the schematic.

| Part | Parasitic | Value | Source / how it was derived |
|---|---|---|---|
| **FL1** CMC 2 × 1 mH, 1 A | DCR per line | 0.10 Ω | Typical for 1 mH / 1 A chokes (datasheets give 0.05–0.2 Ω) |
| | Coupling k | 0.996 → 4 µH leakage per line | Leakage is typically 0.3–1 % of L; it acts as an extra **differential-mode** inductor (8 µH total) |
| | Winding capacitance Cw | 8 pF per winding | Chosen so the self-resonance is ~1.3–1.8 MHz, where the impedance curves of 1 mH chokes peak |
| | Core loss Rcore | 8 kΩ per winding | Sets the peak common-mode impedance at ~4 kΩ, matching typical datasheet \|Z\| curves |
| | Loss in series with Cw | 20 Ω | Modelling choice: winding capacitance is lossy. Checked in section 3.7 |
| **C1** 22 µF 50 V X7R 1210 | ESR | 5 mΩ | Typical 1210 MLCC ESR near resonance (Murata SimSurfing / TDK SEAT curves) |
| | ESL | 1.0 nH | 1210 body ~0.5–0.8 nH, plus pads and vias |
| | DC-bias derating | 22 µF → 9 µF at 32 V | Typical 50 V X7R 1210 at 64 % of rated voltage. Used in the "derated" cases |
| **L1** 1 µH, 3 A, shielded | DCR | 25 mΩ | Typical 5 × 5 mm shielded 1 µH inductor (datasheets: 15–30 mΩ) |
| | Parallel capacitance Cp | 5 pF | From the self-resonance: Cp = 1/((2π·SRF)²·L) with SRF ≈ 71 MHz |
| | Core / AC loss Rp | 5 kΩ | Limits the impedance peak at SRF |
| | Loss in series with Cp | 20 Ω | As for FL1 |
| **C2** 10 µF 50 V X7R 1210 | ESR / ESL | 5 mΩ / 0.7 nH | As C1. Shorter path, placed right at the buck input |
| | DC-bias derating | 10 µF → 4 µF at 32 V | As C1 |
| **CD1** 47 µF electrolytic (optional) | ESR / ESL | 0.3 Ω / 5 nH | Typical small 50 V aluminium electrolytic. The ESR is *wanted* here (damping) |
| **Cable**, each conductor (LCAB1, LCAB2) | R | 21 mΩ | 1 m of 0.82 mm² (18 AWG) copper: 0.0172 Ω·mm²/m ÷ 0.82 mm² |
| | L | 0.5 µH (1 µH loop) | Two-wire line, L ≈ 0.4 µH/m × ln(d/r), with d = 4–10 mm and r = 0.5 mm → 0.8–1.2 µH/m |

> **Before you build it:** these are *typical* values for this class of part. When you pick real part
> numbers, replace them with the numbers from those datasheets or from the maker's online model tool.
> Re-check the DC-bias derating in particular, which varies a lot between MLCC series.

For comparison, `models/input_filter.lib` also contains parasitic-free `_IDEAL` versions of every
part. The scripts use them only to show what the parasitics change.

![Impedance of each real part vs an ideal one](docs/img/component_impedance.png)

How to read it: the dashed lines are ideal parts and the solid lines are the models.
* Both capacitors stop acting as capacitors at about 1–2 MHz, right at the switching frequency. Above
  that, their ESL sets how much they can do.
* The CMC's common-mode impedance peaks at ~4 kΩ near 1.3 MHz, then falls, because its winding
  capacitance takes over.
* L1 is a near-perfect 1 µH up to ~30 MHz.

---

## 3. The simulations, one by one

All numbers below come from `sim/results/results.json`. Run `./run_all.sh` to regenerate everything.

### 3.1 How the buck is modelled

The buck converter is not simulated transistor by transistor. **B1** is a current source that draws
what a buck draws from its input: 1.46 MHz pulses (11.5 % duty, ~1.5 A peak, 5 ns edges). Their size
is set so the input power stays at 3.3 V × 1.5 A / 90 % = **5.5 W** (172 mA average at 32 V). Like
a real regulator, it draws *more* current when the input voltage drops. That is a *negative input
resistance* of −32²/5.5 = **−186 Ω**, and it is why a filter can make a buck unstable (section 3.3).
RS1/CS1 make the model respond to slow changes only (~20 kHz), like a real control loop.
**VEN1** scales the load over time: off, then a soft-start from 0.1 to 0.6 ms, then the load steps.

### 3.2 Differential-mode attenuation (KiCad tab 2)

A 1 A AC test current (ITEST1) is injected where the buck sits, and the simulation measures how much
of it reaches the supply (`I(V1)`).

![Attenuation](docs/img/attenuation.png)

| Case | At 1.46 MHz | Worst resonance (gain) |
|---|---|---|
| CMC + pi filter (as designed) | −144.8 dB | +7.1 dB at 8.8 kHz |
| pi filter alone (no CMC) | −125.7 dB | +13.6 dB at 26 kHz |
| as designed + 47 µF / 0.3 Ω damping | −144.9 dB | +1.4 dB at 4.3 kHz |
| caps derated for 32 V | −135.8 dB | +10.9 dB at 14 kHz |

* The choke's leakage inductance adds ~20 dB of differential-mode filtering for free.
* Above ~3 MHz the curves go flat, then rise. That is the capacitors' ESL. With ideal parts (yellow) the
  attenuation would keep falling for ever. Parasitics set the real limit.
* **−145 dB will not happen on a real board.** Magnetic and capacitive coupling between traces, ground
  impedance and radiated pickup typically limit a filter like this to 60–80 dB. The simulation shows
  the filter is not the weak point. The layout will be.
* Around 9–60 kHz the filter *amplifies* (gain above 0 dB). Every LC filter resonates. The question is
  whether that resonance hurts the buck, which section 3.3 checks.

### 3.3 Stability check: filter output impedance (KiCad tab 3)

A buck plus an input filter can oscillate. Middlebrook's rule (R. D. Middlebrook, *Input filter
considerations in design and application of switching regulators*, IEEE IAS 1976): the filter's
output impedance must stay **well below** the buck's input impedance (186 Ω here) at every frequency.

![Output impedance](docs/img/output_impedance.png)

| Case | Peak \|Zout\| | Margin to 186 Ω |
|---|---|---|
| as designed | 1.9 Ω at 61 kHz | ~100 × (40 dB) |
| caps derated | 4.7 Ω at 96 kHz | ~40 × (32 dB) |
| with 47 µF / 0.3 Ω damping | 0.47 Ω at 5.6 kHz | ~400 × (52 dB) |
| same filter with **ideal** parts | **290 Ω** at 61 kHz | **none: would oscillate** |

The last row is the reason to model parasitics at all. With ideal parts, the simulation says the filter
is unstable. In reality the capacitors' ESR and the inductors' DCR damp the resonance, and the filter is
fine.

### 3.4 Hot-plug and start-up (KiCad tab 1)

The supply is connected at t = 0 with a 1 µs rise (worst case: plugging in a live cable). The buck
waits 100 µs, soft-starts until 600 µs, then runs at full load.

![Start-up](docs/img/startup.png)

| Case | Peak voltage at the buck | Peak inrush current |
|---|---|---|
| as designed | **47.4 V** | 44 A |
| caps derated | **52.5 V** | 31 A |
| with damping cap | 37.1 V | 50 A |

**This is the most important finding.** When you hot-plug, the cable and choke inductance resonate
with the capacitors and the input rings up to almost 1.5 × 32 V. That is above the 50 V rating of the
capacitors when they are derated, and above the maximum input of many 36–42 V buck ICs. Real cables
and connectors add some extra damping (contact resistance, sparking), but do not rely on it. Choose one:
* fit **CD1** (47 µF electrolytic, ~0.3 Ω ESR), which brings the peak down to 37 V, or
* add a TVS diode at VFIN. Size it by its *clamping* voltage, not its stand-off voltage: a 33–36 V
  stand-off part clamps at ~55–60 V, so it only protects parts rated above that, or
* use a buck rated for ≥ 60 V input.

### 3.5 Load release and load step (KiCad tab 1, 1.5 ms and 2.0 ms)

At 1.5 ms the load drops from 1.5 A to 0 in 1 µs. At 2.0 ms it comes back from 0 to 1.5 A in 1 µs,
with no soft-start. That is harsher than any real buck does.

![Load step](docs/img/load_step.png)

| Case | Rise on release | Dip on step |
|---|---|---|
| as designed | 121 mV | 122 mV |
| caps derated | 185 mV | 185 mV |
| with damping cap | 67 mV | 68 mV |

These are small (< 0.6 % of 32 V) and settle within ~200 µs. The buck will not notice.

### 3.6 Steady-state ripple at full load

![Ripple](docs/img/ripple.png)

* **VBUCK** (C2, right at the buck): ~430 mVpp at full bandwidth, 176 mVpp as seen on a 20 MHz scope.
  The tall narrow spikes are C2's ESL: V = L·di/dt = 0.7 nH × 1.5 A / 5 ns ≈ 0.2 V. A 100 nF 0402
  capacitor right at the buck's VIN pin (very low ESL) is the usual fix. Add one on the real board.
* **VFIN** (C1, before L1): 11 mVpp (20 MHz). L1 blocks most of the ripple.
* **Supply current**: 172 mA DC with only ~µA-level wiggles left.
* The single, one-sample spikes that change from period to period are a simulation artefact. A 2 ns
  time step cannot follow 5 ns edges through sub-nanohenry inductors. Trust the 20 MHz-limited numbers.

### 3.7 Checking the 20 Ω in series with the winding capacitances

An ideal capacitor in parallel with an ideal inductor makes a resonance with no loss, so it rings
forever. With the capacitor ESLs, L1's 5 pF and the choke's 8 pF form a resonance near **1.7 GHz**. A
real winding capacitance is lossy (dielectric loss, and skin effect in the wire at GHz), so the
models put 20 Ω in series with it. The check:

![Ringing check](docs/img/ringing_check.png)

* Without the 20 Ω, the impedance at the buck input has a sharp **260 Ω peak at 1.74 GHz**, which
  would ring on every switching edge. With it, the peak is gone.
* It does not change anything that matters: L1's impedance changes by < 0.03 % below 30 MHz, and the
  choke's by < 0.3 % below 100 MHz. The only visible effect is a lower L1 self-resonance peak at 71 MHz
  (3.3 kΩ instead of 5 kΩ).

### 3.8 Common-mode noise and the choke

The switch node (a 32 V square wave) couples into the chassis through ~30 pF of stray capacitance.
That current returns through **both** supply wires together. A standard LISN (the test fixture used
for conducted-emission tests, CISPR 16) measures it on 50 Ω per line.

![Common mode](docs/img/common_mode.png)

| | Insertion loss at 1.46 MHz | at 14.6 MHz |
|---|---|---|
| CMC alone | 4.0 dB | 9.1 dB |
| CMC + 2 × 4.7 nF Y-capacitors (rails to chassis) | **44.8 dB** | 49.4 dB |

A choke alone does little here. It is a high impedance (~4 kΩ) in series with a source that is
*already* a high impedance (30 pF ≈ 3.6 kΩ at 1.46 MHz). It needs a low-impedance path on the buck side
to divert the noise current into. That is the job of **Y-capacitors** from each rail to chassis. If your
product has a metal chassis or an earth connection, plan pads for them.

---

## 4. Did the KiCad simulator really run it?

`sim/kicad_sim_check.py` runs each saved tab the way KiCad 10's simulator does. It follows the KiCad
10.0 source code step by step and uses the same `libngspice` that the KiCad Flatpak loads:
1. it reads the workbook with the same required keys,
2. it builds the netlist like KiCad's simulator (the schematic's analysis line is replaced by the
   tab's command, and `.save all` is added),
3. it sends KiCad's ngspice setting (`set ngbehavior=ltpsa` for this project's compatibility mode),
4. it defines the user signals with `let`, quoting net names like KiCad does,
5. it applies KiCad's rule for which saved traces survive a Run,
6. it compares the data with `run_sims.py`.

Result (`sim/results/kicad_check.json`):

| Tab | Runs | Traces kept after Run | Difference vs scripts |
|---|---|---|---|
| 1 `.tran 2n 3m 0 20n` | yes, ~510 000 points, ~4 s | 3 / 3 | 0.0 V / 0.0 A (identical) |
| 2 `.ac …` attenuation | yes, 1 261 points | 1 / 1 | 0.0 dB |
| 3 `.ac …` output impedance | yes, 1 261 points | 1 / 1 | 0.0 dB |

The KiCad GUI itself could not be driven from a script (there is no headless "press Run"). The first
time you open the simulator, check that the plots look like the figure in section 1.

---

## 5. What the model does *not* include

* PCB layout: trace inductance, coupling between input and output, ground-plane impedance. In
  practice these limit the attenuation to ~60–80 dB.
* The buck's own input capacitance and its real control loop. B1 is a behavioural approximation.
* Temperature and tolerance. MLCC capacitance also varies ±10–20 % on top of the DC-bias loss.
* Cable capacitance and skin effect. Inter-winding capacitance of the choke (between the two lines).
* Saturation of L1 and FL1. At 0.17 A DC they are far below their ratings.

---

## 6. Files

| File | What it is |
|---|---|
| `input_filter.kicad_pro`, `input_filter.kicad_sch` | KiCad 10 project and schematic (made by `tools/gen_schematic.py`) |
| `input_filter.wbk` | KiCad simulator workbook: the three ready tabs |
| `models/input_filter.lib` | SPICE models of every part, with parasitics and sources in the comments |
| `tools/gen_schematic.py` | Writes the schematic and workbook, then has KiCad 10 re-save the schematic natively |
| `sim/run_sims.py` | All simulations (`run_sims.py ac tran_base …` runs selected sections only) |
| `sim/kicad_sim_check.py` | Runs the saved KiCad tabs the way KiCad 10 does and compares |
| `sim/plot_results.py` | Draws every figure in `docs/img/` |
| `sim/results/` | Raw waveforms (`*.npz`, not meant to be committed) and `results.json` |
| `run_all.sh` | Does everything above, one ngspice job at a time, pausing while FreeCAD is busy |

ERC reports 0 errors and 2 warnings. The `PWM` and `EN` labels connect to only one pin each, which is
expected: B1 reads them inside its formula, not through a wire.
