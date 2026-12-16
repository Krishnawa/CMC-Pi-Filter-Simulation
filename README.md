# 32 V input filter for a 3.3 V buck: common-mode choke + pi filter

A beginner's walk-through of a KiCad 10 / ngspice simulation project, for a camera board used in
industrial and automotive products.

## The result in one minute

* **Standard used: CISPR 25, Class 5, voltage method.** CISPR 25 is the conducted-emission standard
  for parts used in vehicles. Class 5 is its strictest class, stricter than the industrial standards
  (CISPR 11 / IEC 61000-6-3/-4). If the board passes Class 5, it also passes those. Some car makers have
  their own specs that tighten Class 5 further: check the customer's spec when you have one.
* **Differential-mode noise (the pi filter's job): passes.** The smallest margin is **20 dB**, in the
  68–108 MHz FM band. In every other band the margin is 45–66 dB.
  Without the filter the board would fail by about 100 dB.
* **Common-mode noise (the choke's job): depends on the PCB layout.** With the choke alone, it passes
  only if the stray capacitance from the buck's switch node to the chassis is below **0.003 pF**, which
  is not realistic. With two 4.7 nF **Y-capacitors** (each rail to chassis) the allowance becomes
  **~0.9 pF**: achievable with a small switch-node copper area, but it needs care. Plan the Y-cap pads.
* **Hot-plug overshoot: 52.7 V** at the buck (56 V with the capacitors' DC-bias derating), above the
  50 V capacitor rating. Fit the damping capacitor CD1 (→ 42 V) and/or use 63–100 V capacitors.
  Automotive supply transients (ISO 7637-2, ISO 16750-2 load dump) need a TVS on top of that.
* Stability (Middlebrook): fine with real parts, ≥ 28 dB margin.

![CISPR 25 Class 5 emissions](docs/img/emissions_cispr25.png)

```
                CISPR 25 test setup (lab only)        on the PCB
32 V supply ──► 2 x AN 5 µH / 50 Ω ──► 200 mm harness ──► common-mode choke ──► pi filter ──► buck converter
                LISNP, LISNN = 50 Ω                       FL1, 2 x 1 mH         C1 22 µF      3.3 V / 1.5 A out
                receiver ports                                                  L1 1 µH       switching at 1.46 MHz
                                                                                C2 10 µF
```

**Why have a filter at all?** A buck converter does not draw a smooth current. 1.46 million times a second
it pulls a ~1.5 A pulse that lasts ~75 ns, then nothing. Without a filter those pulses flow back
through the supply wires, which then act as an antenna and spread noise to everything else on the
vehicle's supply. The filter gives the pulses a short local path (the capacitors) and puts a high
impedance (the inductors) between them and the wires.

* The **pi filter** (C1, L1, C2) handles **differential-mode** noise: current going out on + and
  coming back on −.
* The **common-mode choke** (FL1) handles **common-mode** noise: current that flows out on *both*
  wires together and comes back through chassis or earth, via stray capacitance from the
  fast-switching node.

On the schematic, each block has a dashed box with its name: **CISPR 25 TEST SETUP**, **COMMON-MODE
FILTER (CMC)**, **DIFFERENTIAL-MODE PI FILTER** and **BUCK CONVERTER**.

![Schematic](docs/img/schematic_detail.png)

Full sheet: [docs/input_filter_schematic.pdf](docs/input_filter_schematic.pdf).
Real parts are FL1, C1, L1, C2 and the optional damping capacitor CD1. Everything else exists only for
the simulation and is not in the BOM or on the PCB:
* **the CISPR 25 test setup**: the supply V1, the two artificial networks (AN, also called LISN:
  LAN1/LAN2 5 µH, CAN1 1 µF, CMA1/CMA2 0.1 µF, RRX1/RRX2 = the 50 Ω EMI receiver), the 200 mm harness
  (LCAB1/LCAB2) and VDUT1, a 0 V source that works as an ammeter for the board's input current;
* **the buck model**: B1, ITEST1, VPWM1, VEN1, B2, RS1, CS1, and the probe B3.

---

## 1. Open it in KiCad and press Run

1. Open `input_filter.kicad_pro` in KiCad 10 (tested with the Flatpak, 10.0.9). The schematic is
   saved in the native KiCad 10 format (`version 20260306`), so you get no "older version" message.
2. **Inspect → Simulator**. The simulator opens `input_filter.wbk`, which holds four ready tabs:

| Tab | Analysis | Traces | What it shows |
|---|---|---|---|
| 1 | `.tran 2n 3m 0 20n` | `V(VBUCK)-V(GNDF)`, `V(VFIN)-V(GNDF)`, `V(ISUP)` | Hot-plug, soft-start, load release, load step and ripple, all in one 3 ms run (~4 s). `V(ISUP)` is the board's input current (1 V = 1 A) |
| 2 | `.ac dec 200 100 200Meg` | `V(ISUP) (gain)` | Attenuation: board input current per 1 A of buck current |
| 3 | `.ac dec 200 100 200Meg` | `V(VBUCK)-V(GNDF) (gain)` | Filter output impedance (dB Ω), for the stability check |
| 4 | FFT of tab 1's result | `V(LISNP)`, `V(LISNN)` | **The EMI graph**: conducted emissions on the two AN 50 Ω ports, in dBµV, to compare with the CISPR 25 limits (section 3.9) |

3. Select a tab and press **Run** (▶). Each tab must be run on its own. **Run tab 1 before tab 4**:
   the FFT works on tab 1's transient result. The other tabs can be run in any order.

What you should see:

![The four KiCad tabs](docs/img/kicad_tabs.png)

Notes:
* The voltages are measured against `GNDF` (the filter's return rail), not against `0`. The return
  wire and the choke drop a little voltage, so `GNDF` is not quite at 0 V.
* `V(ISUP)` is the node of B3, a probe that copies `I(VDUT1)`, the current flowing into the board.
  KiCad keeps a saved trace after Run only if it can match it to a known signal. A node voltage
  always matches, so the probe makes the current trace (and the FFT of it) reliable.
* Why the AC tabs used to show nothing: KiCad treats each text box on the schematic as **one**
  directive. It only removes the schematic's own analysis line when you run a tab if that line is
  in a text box of its own. The `.tran` line used to share a box with `.param` and `.options`, so it
  went out with every tab. The AC tabs then ran the AC sweep *and* the 3 ms transient, ended on the
  transient's data, and had nothing to plot. The `.tran` line now has its own text box.
* Don't open tab 4 with *Simulation → Edit Analysis*: KiCad's FFT dialog would replace the custom
  commands (window, time range, dBµV scaling) with its plain default.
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
| **Harness**, each wire (LCAB1, LCAB2) | R | 4.2 mΩ | 200 mm of 0.82 mm² (18 AWG) copper, 21 mΩ/m. CISPR 25 uses a 200 mm harness for the voltage method |
| | L | 0.21 µH | Wire 50 mm above the ground plane (as CISPR 25 requires): L ≈ 0.2 µH/m × ln(2h/r) ≈ 1.06 µH/m |
| **AN** (LAN, CAN, CMA, RRX) | 5 µH / 1 µF / 0.1 µF / 50 Ω | | The CISPR 25 artificial network. The 1 kΩ discharge resistor is left out (it changes the reading by only 0.4 dB). The return wire's AN has its 1 µF shorted, because the supply's − is bonded to the ground plane |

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
of it reaches the board input (`V(ISUP)`, the current through VDUT1), with the CISPR 25 AN as the source.

![Attenuation](docs/img/attenuation.png)

| Case | At 1.46 MHz | Worst resonance (gain) |
|---|---|---|
| CMC + pi filter (as designed) | −149.1 dB | +11.2 dB at 6.4 kHz |
| pi filter alone (no CMC) | −143.5 dB | +31.6 dB at 8.7 kHz |
| as designed + 47 µF / 0.3 Ω damping | −149.2 dB | +4.3 dB at 3.7 kHz |
| caps derated for 32 V | −140.1 dB | +15.1 dB at 10 kHz |

* The choke's leakage inductance adds differential-mode filtering for free, and it also damps the
  pi filter's resonance (31.6 dB → 11.2 dB).
* Above ~3 MHz the curves go flat, then rise. That is the capacitors' ESL. With ideal parts the
  attenuation would keep falling for ever. Parasitics set the real limit.
* **−149 dB will not happen on a real board.** Magnetic and capacitive coupling between traces, ground
  impedance and radiated pickup typically limit a filter like this to 60–80 dB. The simulation shows
  the filter is not the weak point. The layout will be.
* Around 4–10 kHz the filter *amplifies* (gain above 0 dB). Every LC filter resonates. The question is
  whether that resonance hurts the buck, which section 3.3 checks.

### 3.3 Stability check: filter output impedance (KiCad tab 3)

A buck plus an input filter can oscillate. Middlebrook's rule (R. D. Middlebrook, *Input filter
considerations in design and application of switching regulators*, IEEE IAS 1976): the filter's
output impedance must stay **well below** the buck's input impedance (186 Ω here) at every frequency.

![Output impedance](docs/img/output_impedance.png)

| Case | Peak \|Zout\| | Margin to 186 Ω |
|---|---|---|
| as designed | 2.9 Ω at 6.5 kHz | ~64 × (36 dB) |
| caps derated | 6.9 Ω at 10 kHz | ~27 × (28 dB) |
| with 47 µF / 0.3 Ω damping | 0.87 Ω at 4.2 kHz | ~210 × (47 dB) |
| same filter with **ideal** parts | **70 Ω** at 6.5 kHz | **only 2.7 × (8.5 dB): marginal** |

The last row is the reason to model parasitics at all. With ideal parts, the simulation says the filter
is close to unstable. In reality the capacitors' ESR and the inductors' DCR damp the resonance, and the filter is
fine.

### 3.4 Hot-plug and start-up (KiCad tab 1)

The supply is connected at t = 0 with a 1 µs rise (worst case: plugging in a live cable). The buck
waits 100 µs, soft-starts until 600 µs, then runs at full load.

![Start-up](docs/img/startup.png)

| Case | Peak voltage at the buck | Peak inrush current |
|---|---|---|
| as designed | **52.7 V** | 34 A |
| caps derated | **56.4 V** | 24 A |
| with damping cap | 41.6 V | 43 A |

**This is the most important finding.** When you hot-plug, the AN, harness and choke inductance
resonate with the capacitors and the input rings up to about 1.65 × 32 V. That is above the 50 V rating of
the capacitors, and above the maximum input of many 36–42 V buck ICs. In the vehicle the harness is
longer than 200 mm, which lowers the resonance frequency but does not remove it. Real cables
and connectors add some extra damping (contact resistance, sparking), but do not rely on it. Choose one:
* fit **CD1** (47 µF electrolytic, ~0.3 Ω ESR), which brings the peak down to 42 V, and use 63 V or
  100 V rated C1/C2 (this also reduces their DC-bias derating), or
* add a TVS diode at VFIN. Size it by its *clamping* voltage, not its stand-off voltage: a 33–36 V
  stand-off part clamps at ~55–60 V, so it only protects parts rated above that, or
* use a buck rated for ≥ 60 V input.

For automotive use, also check the supply transients of ISO 7637-2 and ISO 16750-2 (for example the
load dump of a 24 V system). Those are far larger than a hot-plug and need a TVS diode or a surge
stopper in front of this filter. They are not simulated here.

### 3.5 Load release and load step (KiCad tab 1, 1.5 ms and 2.0 ms)

At 1.5 ms the load drops from 1.5 A to 0 in 1 µs. At 2.0 ms it comes back from 0 to 1.5 A in 1 µs,
with no soft-start. That is harsher than any real buck does.

![Load step](docs/img/load_step.png)

| Case | Rise on release | Dip on step |
|---|---|---|
| as designed | 148 mV | 157 mV |
| caps derated | 262 mV | 232 mV |
| with damping cap | 88 mV | 87 mV |

These are small (< 0.9 % of 32 V) and settle within ~200 µs. The buck will not notice.

### 3.6 Steady-state ripple at full load

![Ripple](docs/img/ripple.png)

* **VBUCK** (C2, right at the buck): ~420 mVpp at full bandwidth, 176 mVpp as seen on a 20 MHz scope.
  The tall narrow spikes are C2's ESL: V = L·di/dt = 0.7 nH × 1.5 A / 5 ns ≈ 0.2 V. A 100 nF 0402
  capacitor right at the buck's VIN pin (very low ESL) is the usual fix. Add one on the real board.
* **VFIN** (C1, before L1): 11 mVpp (20 MHz). L1 blocks most of the ripple.
* **Board input current**: 172 mA DC with only ~35 µApp of ripple left.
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

The switch node (a 32 V square wave) couples into the chassis through stray capacitance. That current
returns through **both** supply wires together, and the two CISPR 25 ANs measure it on their 50 Ω
ports. The plot uses 30 pF of stray capacitance per 1 V of switch-node voltage:

![Common mode](docs/img/common_mode.png)

| | Insertion loss at 1.46 MHz | at 14.6 MHz |
|---|---|---|
| CMC alone | 4.0 dB | 9.1 dB |
| CMC + 2 × 4.7 nF Y-capacitors (rails to chassis) | **44.8 dB** | 49.4 dB |

A choke alone does little here. It is a high impedance (~4 kΩ) in series with a source that is
*already* a high impedance (30 pF ≈ 3.6 kΩ at 1.46 MHz). It needs a low-impedance path on the buck side
to divert the noise current into. That is the job of **Y-capacitors** from each rail to chassis. Plan
pads for them.

### 3.9 The EMI graph: conducted emissions vs CISPR 25 Class 5 (KiCad tab 4)

**What the test is.** In a CISPR 25 test the board sits on a metal table (the ground plane). Its supply
comes through two **artificial networks** (ANs, 5 µH / 50 Ω, one per wire) and a 200 mm harness. Each
AN has a 50 Ω port where an EMI receiver measures the noise voltage, in **dBµV** (decibels above 1 µV:
0 dBµV = 1 µV, 20 dBµV = 10 µV, 40 dBµV = 100 µV). The schematic has this setup in its first dashed box.
The nodes `LISNP` (+ wire) and `LISNN` (− wire) are the two receiver ports.

**The limits.** CISPR 25 does not test every frequency. It tests the bands used by radios in the car:

| Band | MHz | Average limit | Quasi-peak limit | Peak limit |
|---|---|---|---|---|
| LW (long wave) | 0.15–0.30 | 50 | 57 | 70 |
| MW (AM radio) | 0.53–1.8 | 34 | 41 | 54 |
| SW | 5.9–6.2 | 33 | 40 | 53 |
| CB | 26–28 | 24 | 31 | 44 |
| VHF | 30–54 | 24 | 31 | 44 / 34 |
| VHF | 54–68 | 24 | 25 | 34 |
| FM radio | 68–108 | 18 | 25 | 34 / 38 |

(Class 5, voltage method, CISPR 25 Ed. 5 (2021), all in dBµV. The values are as reproduced by
baltic-lab.com: **check them against your copy of the standard or your customer's spec** before
signing anything off.) A board must pass both the average and the quasi-peak limit. The switching
harmonics are steady tones, so their average and quasi-peak readings equal their rms level, and the
average limit is the one that decides.

**How the plot is made** (`docs/img/emissions_cispr25.png`, top of this page):
* **Blue dots, the main result**: the buck's current harmonics (1.46 MHz, 2.92 MHz, … up to 108 MHz)
  times the exact AC transfer from the buck to the AN port. This is the differential-mode emission.
* **Blue line**: the FFT of the AN port voltage from the transient (tab 1). It agrees with the dots
  within ~2 dB up to 7 MHz. Above ~10 MHz it hits a numerical floor caused by the 20 ns time step,
  so it is drawn faded there.
* **Orange triangles**: the same board with no filter at all, up to 138 dBµV: fails by up to 104 dB.
* **Yellow squares / green diamonds**: common-mode emission per 1 pF of switch-node-to-chassis stray
  capacitance, with the CMC alone and with CMC + Y-caps. Common-mode noise grows with that
  capacitance: each doubling adds 6 dB.

**Margins** (differential mode, against the average limit, from `sim/results/emissions.json`):

| Band | Worst DM level | Limit | Margin | Max stray C, CMC only | Max stray C, CMC + Y-caps |
|---|---|---|---|---|---|
| 0.53–1.8 MHz | −10.9 dBµV | 34 | 44.9 dB | 0.063 pF | 11 pF |
| 26–28 MHz | −42.1 dBµV | 24 | 66.1 dB | 0.010 pF | 2.8 pF |
| 30–68 MHz | −21.0 dBµV | 24 | 45.0 dB | 0.0053 pF | 1.5 pF |
| 68–108 MHz | −2.3 dBµV | 18 | **20.3 dB** | **0.0032 pF** | **0.9 pF** |

* No switching harmonic falls in the LW (0.15–0.3 MHz) or SW (5.9–6.2 MHz) bands. The 4th harmonic,
  5.84 MHz, is only 60 kHz below the SW band. If the buck's frequency can drift up by 1 %+ (most bucks
  allow ±5–10 %), it lands in the band. That is still a pass for differential mode (−5.9 dBµV vs 33),
  but consider a buck with a fixed or spread-spectrum clock.
* **Differential mode passes with ≥ 20 dB margin**, even though real layouts lose some filter
  attenuation (section 3.2).
* **Common mode decides the result.** The last two columns give the largest switch-node-to-chassis
  stray capacitance that still passes. Without Y-caps it is 0.003 pF: impossible. With 2 × 4.7 nF
  Y-caps it is 0.9 pF: keep the switch-node copper small, put the buck on the side away from the
  chassis/housing, and use a ground plane under it.
* **In KiCad (tab 4):** the tab's ngspice commands take `V(LISNP)` and `V(LISNN)` from tab 1, resample
  2.8–3.0 ms onto a 1 ns grid, remove the DC, apply a Hann window, convert to µV rms and run `fft`.
  The plot's "dB" axis therefore reads directly in **dBµV**, like an EMI receiver. KiCad shows up to
  500 MHz; CISPR 25 conducted emissions cover 0.15–108 MHz.

---

## 4. Did the KiCad simulator really run it?

`sim/kicad_sim_check.py` runs each saved tab the way KiCad 10's simulator does. It follows the KiCad
10.0 source code step by step and uses the same `libngspice` that the KiCad Flatpak loads:
1. it reads the workbook with the same required keys,
2. it builds the netlist like KiCad's simulator (the schematic's analysis line is replaced by the
   tab's command, and `.save all` is added). It uses KiCad's rule that one text box = one
   directive, so it would have caught the AC bug described in section 1,
3. it sends KiCad's ngspice setting (`set ngbehavior=ltpsa` for this project's compatibility mode),
4. it defines the user signals with `let`, quoting net names like KiCad does,
5. it applies KiCad's rule for which saved traces survive a Run,
6. it compares the data with `run_sims.py`.
7. FFT tabs run like KiCad's: `setplot` to the TRAN result, then the tab's commands line by line.

Result (`sim/results/kicad_check.json`):

| Tab | Runs | Traces kept after Run | Difference vs scripts |
|---|---|---|---|
| 1 `.tran 2n 3m 0 20n` | yes, ~456 000 points, ~4 s | 3 / 3 | 0.0 V / 0.0 A (identical) |
| 2 `.ac …` attenuation | yes, 1 261 points | 1 / 1 | 0.0 dB |
| 3 `.ac …` output impedance | yes, 1 261 points | 1 / 1 | 0.0 dB |
| 4 FFT of tab 1 (EMI graph) | yes, 100 001 points (5 kHz steps) | 2 / 2 | 0.0 dB on the first 10 harmonics |

The workbook loads with no problems, and ERC gives 0 errors. An earlier version of the workbook was
also run in the real KiCad 10.0.9 GUI (on a virtual display), where every tab plotted.

---

## 5. What the model does *not* include

* PCB layout: trace inductance, coupling between input and output, ground-plane impedance. In
  practice these limit the attenuation to ~60–80 dB.
* The buck's own input capacitance and its real control loop. B1 is a behavioural approximation.
* Temperature and tolerance. MLCC capacitance also varies ±10–20 % on top of the DC-bias loss.
* Harness capacitance and skin effect. Inter-winding capacitance of the choke (between the two lines).
* The real switch-node-to-chassis capacitance (it depends on the layout and housing; section 3.9 gives
  the allowance instead), radiated emissions (CISPR 25 also has ALSE/antenna tests), and
  automotive supply transients (ISO 7637-2, ISO 16750-2).
* The CISPR 25 test is done with a receiver (9 kHz bandwidth below 30 MHz, 120 kHz above). The
  simulation gives the level of each harmonic, which is what such a receiver reads for steady tones.
* Saturation of L1 and FL1. At 0.17 A DC they are far below their ratings.

---

## 6. Files

| File | What it is |
|---|---|
| `input_filter.kicad_pro`, `input_filter.kicad_sch` | KiCad 10 project and schematic (made by `tools/gen_schematic.py`) |
| `input_filter.wbk` | KiCad simulator workbook: the four ready tabs |
| `models/input_filter.lib` | SPICE models of every part, with parasitics and sources in the comments |
| `tools/gen_schematic.py` | Writes the schematic and workbook, then has KiCad 10 re-save the schematic natively |
| `sim/run_sims.py` | All simulations (`run_sims.py ac tran_base …` runs selected sections only) |
| `sim/kicad_sim_check.py` | Runs the saved KiCad tabs the way KiCad 10 does and compares |
| `sim/plot_results.py` | Draws every figure in `docs/img/` |
| `sim/results/` | Raw waveforms (`*.npz`, not committed), `results.json`, `emissions.json` (CISPR 25 margins), `kicad_check.json` |
| `run_all.sh` | Does everything above, one ngspice job at a time, pausing while FreeCAD is busy |

ERC reports 0 errors and 3 warnings. The `PWM`, `EN` and `ISUP` labels connect to only one pin each,
which is expected: B1 reads PWM and EN inside its formula, and ISUP is only a probe for plotting.
