# 32 V input filter for a 3.3 V buck: common-mode choke + pi filter

A complete, beginner-friendly walk-through of a KiCad 10 / ngspice simulation of the supply input filter
of a camera board used in industrial and automotive products. You do not need to know anything about
EMI or SPICE to follow it: every word is explained the first time it is used, and every plot has a
"how to read it" note.

**Contents**
0. [The result in one minute](#0-the-result-in-one-minute)
1. [Words you need (a small glossary)](#1-words-you-need-a-small-glossary)
2. [The circuit, box by box](#2-the-circuit-box-by-box)
3. [Which standard, and why CISPR 25 Class 5](#3-which-standard-and-why-cispr-25-class-5)
4. [Open it in KiCad and press Run (with screenshots)](#4-open-it-in-kicad-and-press-run)
5. [Parasitics: what real parts add](#5-parasitics-what-real-parts-add-and-where-the-numbers-come-from)
6. [The simulations one by one, and how to read every plot](#6-the-simulations-one-by-one)
7. [The ERC warnings, explained](#7-the-erc-warnings-explained)
8. [Did the KiCad simulator really run it?](#8-did-the-kicad-simulator-really-run-it)
9. [What the model does not include](#9-what-the-model-does-not-include)
10. [What to do on the real board](#10-what-to-do-on-the-real-board-checklist)
11. [Re-running everything from the command line](#11-re-running-everything-from-the-command-line)
12. [Files](#12-files)

---

## 0. The result in one minute

* **Standard used: CISPR 25, Class 5, voltage method.** CISPR 25 is the conducted-emission standard
  for parts used in vehicles. Class 5 is its strictest class, stricter than the industrial standards.
  If the board passes Class 5, it also passes those (section 3).
* **Differential-mode noise (the pi filter's job): passes.** The smallest margin is **20 dB**, in the
  68–108 MHz FM band. In every other band the margin is 45–66 dB. Without the filter the board would
  fail by about 100 dB.
* **Common-mode noise (the choke's job): depends on the PCB layout.** With the choke alone, it passes
  only if the stray capacitance from the buck's switch node to the chassis is below **0.003 pF**, which
  is not realistic. With two 4.7 nF **Y-capacitors** (each rail to chassis) the allowance becomes
  **~0.9 pF**: achievable with a small switch-node copper area, but it needs care. Plan the Y-cap pads.
* **Hot-plug overshoot: 52.7 V** at the buck (56 V with the capacitors' DC-bias derating), above the
  50 V capacitor rating. Fit the damping capacitor CD1 (→ 42 V) and/or use 63–100 V capacitors.
  Automotive supply transients (ISO 7637-2, ISO 16750-2 load dump) need a TVS on top of that.
* **Stability:** fine with real parts, at least 28 dB of margin (section 6.3).

The main plot, the "EMI graph" (explained in detail in section 6.9):

![CISPR 25 Class 5 emissions](docs/img/emissions_cispr25.png)

---

## 1. Words you need (a small glossary)

| Word | Meaning |
|---|---|
| **Buck converter** | A switching regulator that turns a high voltage (32 V) into a low one (3.3 V) efficiently. It does this by switching the input on and off very fast (here 1.46 million times a second) and smoothing the result. |
| **Hz, kHz, MHz** | Frequency: how many times per second something repeats. 1 MHz = 1 000 000 times per second. |
| **Harmonic** | A switching waveform at 1.46 MHz also contains 2 × 1.46 = 2.92 MHz, 3 × 1.46 = 4.38 MHz, and so on. These are its harmonics. Each one is a "tone" a radio can pick up. |
| **EMI / conducted emission** | Electromagnetic interference. *Conducted* emission is the noise that leaves the board through its supply wires. Car radios share those wires, so the noise must be very small. |
| **Filter** | Parts that let the DC supply through but block the high-frequency noise. Here: a common-mode choke and a pi filter. |
| **Differential mode (DM)** | Noise current that goes out on the + wire and comes back on the − wire, like the normal supply current. |
| **Common mode (CM)** | Noise current that goes out on *both* wires together and returns through the chassis or car body, via stray capacitance. |
| **Stray capacitance** | Unintended capacitance between two pieces of metal, e.g. between the buck's switching copper and the metal housing. Usually 0.1–30 pF. |
| **dB (decibel)** | A log scale for ratios. +20 dB = 10 × bigger, −20 dB = 10 × smaller, −40 dB = 100 × smaller, −60 dB = 1000 × smaller. |
| **dBµV** | Voltage in dB relative to 1 µV (one millionth of a volt). 0 dBµV = 1 µV, 20 dBµV = 10 µV, 40 dBµV = 100 µV, 60 dBµV = 1 mV. EMI limits are written in dBµV. |
| **Margin** | Limit minus measured level, in dB. Positive = passes. 20 dB margin = the noise is 10 × below the limit. |
| **LISN / AN** | *Line Impedance Stabilisation Network*, called *Artificial Network* (AN) in CISPR 25. A standard box between the supply and the device under test. It gives every lab the same supply impedance (5 µH / 50 Ω) and has a 50 Ω output where the EMI receiver measures the noise. |
| **CISPR 25** | The international standard for radio-disturbance limits of electronics used in vehicles. Classes 1 (loosest) to 5 (strictest). |
| **Parasitics** | The "hidden" extra properties of real parts: a capacitor also has some resistance (ESR) and inductance (ESL), an inductor has resistance (DCR) and capacitance (Cp). |
| **SPICE / ngspice** | A circuit simulator. ngspice is the free one built into KiCad. |
| **Transient analysis (.tran)** | Simulates the circuit over time, like an oscilloscope. |
| **AC analysis (.ac)** | Simulates how a small sine-wave signal passes through the circuit at each frequency, like a network analyser. Fast, and gives clean curves. |
| **FFT** | *Fast Fourier Transform*. Turns a waveform over time into its frequencies, like a spectrum analyser or EMI receiver. Each peak is a tone hidden in the waveform. |
| **ERC** | *Electrical Rules Check*, KiCad's check for wiring mistakes in a schematic. |

---

## 2. The circuit, box by box

```
                CISPR 25 test setup (lab only)                       on the PCB
32 V supply ──► 2 x AN 5 µH / 50 Ω ──► 200 mm harness ──► common-mode choke ──► pi filter ──► buck converter
                LISNP, LISNN = 50 Ω                       FL1, 2 x 1 mH         C1 22 µF      3.3 V / 1.5 A out
                receiver ports                                                  L1 1 µH       switching at 1.46 MHz
                                                                                C2 10 µF
```

**Why have a filter at all?** A buck converter does not draw a smooth current. 1.46 million times a second
it pulls a ~1.5 A pulse that lasts ~75 ns, then nothing. Without a filter those pulses flow back
through the supply wires, which then act as an antenna and spread noise to everything else on the
vehicle's supply, including the radio. The filter gives the pulses a short local path (the capacitors)
and puts a high impedance (the inductors) between them and the wires.

The schematic (KiCad's own export; full sheet: [docs/input_filter_schematic.pdf](docs/input_filter_schematic.pdf)):

![Schematic with labelled boxes](docs/img/schematic_detail.png)

Each block has a dashed blue box with its name. From left to right:

### Box 1: CISPR 25 TEST SETUP (lab equipment, not on the PCB)

This is what the EMI test lab puts between the supply and your board. It is in the simulation so the
results are what the lab will measure.
* **V1**: the 32 V bench supply. It switches on in 1 µs at t = 0 (a "hot-plug").
* **LAN1, LAN2 (5 µH), CAN1 (1 µF), CMA1, CMA2 (0.1 µF), RRX1, RRX2 (50 Ω)**: the two artificial
  networks, one for the + wire and one for the − wire. RRX1/RRX2 are the 50 Ω input of the EMI
  receiver. The voltages across them are the labels **LISNP** (+ wire) and **LISNN** (− wire). **These
  are the two signals the test measures.**
* **LCAB1, LCAB2**: the 200 mm harness CISPR 25 specifies, modelled as 0.21 µH + 4.2 mΩ per wire.
* **VDUT1**: a 0 V source. It does nothing to the circuit, but SPICE measures the current through it,
  so it works as an ammeter for the current the board draws.

### Box 2: COMMON-MODE FILTER (CMC), on the PCB

* **FL1**: a common-mode choke, two 1 mH windings on one ferrite core.
* How it works: the normal supply current goes in on + and back on −, so the two windings' magnetic
  fields cancel and the choke is invisible to it. Common-mode noise flows the same way in both wires,
  the fields add, and the choke is a high impedance (~4 kΩ) to it.
* Bonus: the two windings are not perfectly coupled. The small "leakage" inductance (4 µH per line)
  acts as extra differential-mode filtering, for free.

### Box 3: DIFFERENTIAL-MODE PI FILTER, on the PCB

* **C1 (22 µF) – L1 (1 µH) – C2 (10 µF)**. Drawn on a schematic, a capacitor, an inductor and a
  capacitor look like the Greek letter π, hence "pi filter".
* C2 sits right at the buck and supplies its current pulses locally. L1 blocks what is left. C1
  shorts the remainder to ground before it reaches the wires.
* **CD1** (47 µF electrolytic, optional, drawn with a red cross = excluded from the simulation): a
  "damping" capacitor. Its built-in resistance (0.3 Ω) damps the filter's resonance (sections 6.3, 6.4).
* Labels: **VFIN** = filter input (at C1), **VBUCK** = buck input (at C2), **GNDF** = the filter's
  ground rail.

### Box 4: BUCK CONVERTER (behavioural model, simulation only)

The real buck IC is not simulated transistor by transistor. **B1** is a current source that draws
exactly what a buck draws from its input (section 6.1). **ITEST1** injects a 1 A test signal for the
AC analyses. Outside the box: **VPWM1** (the 1.46 MHz switching signal), **VEN1** (the load profile
over time), **B2/RS1/CS1** (the buck's slow control loop) and **B3** (a probe that turns the board
current into a voltage, **ISUP**, so it can be plotted: 1 V = 1 A).

Only **FL1, C1, L1, C2** (and optionally **CD1**) go on the real board. Everything else is test
equipment or a model.

---

## 3. Which standard, and why CISPR 25 Class 5

The camera goes into industrial products and probably into vehicles. The relevant conducted-emission
standards are:

| Where | Standard | How strict (at 1 MHz, roughly) |
|---|---|---|
| Industrial (heavy industry) | CISPR 11 / IEC 61000-6-4, class A | ~ 60–73 dBµV: loosest |
| Industrial (light) / residential | CISPR 11 / CISPR 32 / IEC 61000-6-3, class B | ~ 46–56 dBµV |
| **Vehicle, on-board receivers** | **CISPR 25, Class 5** | **34 dBµV (AM band), down to 18 dBµV (FM band)**: strictest |

Class 5 is the strictest because a car radio's antenna is close to all the electronics, and the radio
must hear very weak stations. If the board passes Class 5, it passes the industrial limits too.
Car makers often have their own specs based on CISPR 25 (sometimes stricter in some bands); when a
customer gives you theirs, check it against section 6.9.

**The Class 5 limits** (CISPR 25 Ed. 5 (2021), voltage method, dBµV):

| Band | MHz | Average limit | Quasi-peak limit | Peak limit |
|---|---|---|---|---|
| LW (long wave) | 0.15–0.30 | 50 | 57 | 70 |
| MW (AM radio) | 0.53–1.8 | 34 | 41 | 54 |
| SW | 5.9–6.2 | 33 | 40 | 53 |
| CB | 26–28 | 24 | 31 | 44 |
| VHF | 30–54 | 24 | 31 | 44 / 34 |
| VHF | 54–68 | 24 | 25 | 34 |
| FM radio | 68–108 | 18 | 25 | 34 / 38 |

The values are as reproduced by baltic-lab.com: **check them against your copy of the standard or the
customer's spec** before signing anything off. CISPR 25 only tests the bands that radios in a car use;
between those bands there is no limit. The three columns are three detector types of the EMI receiver.
A switching regulator's harmonics are steady tones, for which all three read about the same level, so
the **average** limit (the lowest) is the one that decides.

---

## 4. Open it in KiCad and press Run

1. Install KiCad 10 (tested with the Flatpak, 10.0.9) and open `input_filter.kicad_pro`. The schematic
   is saved in the native KiCad 10 format, so you get no "older version" message.
2. Open the schematic and choose **Inspect → Simulator**. The simulator opens `input_filter.wbk`, which
   holds four ready tabs:

| Tab | Analysis | Traces | What it shows |
|---|---|---|---|
| 1 | `.tran 2n 3m 0 20n` | `V(VBUCK)-V(GNDF)`, `V(VFIN)-V(GNDF)`, `V(ISUP)` | Hot-plug, soft-start, load release, load step and ripple, in one 3 ms run (~4 s) |
| 2 | `.ac dec 200 100 200Meg` | `V(ISUP) (gain)` | Attenuation: board input current per 1 A of buck noise current |
| 3 | `.ac dec 200 100 200Meg` | `V(VBUCK)-V(GNDF) (gain)` | Filter output impedance (dB Ω), for the stability check |
| 4 | FFT of tab 1's result | `V(LISNP)`, `V(LISNN)` | **The EMI graph**: noise on the two AN 50 Ω ports in dBµV, to compare with the CISPR 25 limits |

3. Click a tab, then press **Run** (the blue ▶ button). Each tab must be run on its own.
   **Run tab 1 before tab 4**: the FFT works on tab 1's result. When the simulator first opens it may
   show tab 4 with an error ("vector … not available"): that only means tab 1 has not run yet.

These screenshots are from the real KiCad 10.0.9 simulator, running this project:

**Tab 1, transient.** Orange/blue = the buck and filter input voltages (they lie on top of each other),
green = the board input current in amperes. The big swings in the first 0.6 ms are the hot-plug
ringing (section 6.4). The list on the right is every signal you can add with a right-click.

![KiCad tab 1](docs/img/kicad_gui_tab1.png)

**Tab 2, attenuation.** Read section 6.2 for the details. 0 dB = all the noise gets out; −150 dB = one
part in 30 million gets out.

![KiCad tab 2](docs/img/kicad_gui_tab2.png)

**Tab 3, output impedance.** "Gain (dB)" here means dB Ω: 0 dB = 1 Ω, −20 dB = 0.1 Ω, +20 dB = 10 Ω.
The peaks must stay well below the buck's 186 Ω (= +45 dB); see section 6.3.

![KiCad tab 3](docs/img/kicad_gui_tab3.png)

**Tab 4, EMI graph.** The axis says "Intensity (dB)", but the tab's commands scale it so that it
reads directly in **dBµV**, like an EMI receiver. The tall needles from 1.46 MHz upwards are the
switching harmonics, at about −10 to 0 dBµV, far below the 18–50 dBµV limits. Two things to ignore:
the hump below 100 kHz (the slow settling after the load step, below CISPR 25's 150 kHz start), and
the "grass" above ~10 MHz, which is a numerical floor of the 20 ns time step (section 6.9).

![KiCad tab 4](docs/img/kicad_gui_tab4.png)

Tips:
* Hover on a plot and use the mouse wheel to zoom; right-click a trace to add a cursor and read values.
* The voltages are measured against `GNDF` (the filter's ground rail), not against `0`. The return wire
  and the choke drop a little voltage, so `GNDF` is not quite at 0 V.
* Do not open tab 4 with *Simulation → Edit Analysis*: KiCad's FFT dialog would replace the custom
  commands (window, time range, dBµV scaling) with its plain default.
* To try the damping capacitor, right-click **CD1 → Properties** and untick *Exclude from simulation*.
* Why the AC tabs once showed nothing: KiCad treats each text box on the schematic as **one** directive.
  It only removes the schematic's own analysis line when you run a tab if that line is in a text box of
  its own. The `.tran` line used to share a box with `.param` and `.options`, so the AC tabs ran the AC
  sweep *and* the 3 ms transient, ended on the transient's data, and had nothing to plot. The `.tran`
  line now has its own text box.

All four tabs drawn together (made by the scripts, with the Class 5 limits added to tab 4):

![The four KiCad tabs](docs/img/kicad_tabs.png)

---

## 5. Parasitics: what real parts add, and where the numbers come from

An ideal 22 µF capacitor is a capacitor at every frequency. A real one also has a little resistance
(**ESR**) and inductance (**ESL**, from its body, pads and vias). Above its *self-resonant frequency*
(SRF) it behaves like an inductor. Likewise, a real inductor has winding resistance (**DCR**) and
capacitance between its turns (**Cp**), so at high frequency it behaves like a capacitor. These
"parasitics" decide how the filter really performs, so every part has them in its SPICE model
(`models/input_filter.lib`). They are also printed next to each symbol on the schematic.

**The parasitics live inside each part, not as extra parts on the schematic.** C1, C2, L1, FL1 and
CD1 are each a single symbol. Each one points to its own SPICE model in `models/input_filter.lib`, and
that model already holds its ESR, ESL, DCR and so on. For example, C1's model is:

```
.subckt C_22U_50V 1 2
C   1 a 22u      ; the capacitance
R   a b 5m       ; ESR
L   b 2 1n       ; ESL
.ends C_22U_50V
```

So the simulation takes the parasitics straight from the part. To see or change them in KiCad,
double-click the part, then *Simulation Model…* (the model text is shown there), or edit the `.subckt` in
`models/input_filter.lib` and press Run again. The small text next to each symbol (e.g. "ESR 5mΩ  ESL 1nH") only repeats the values
so you can read them on the schematic. The parts in the CISPR 25 test-setup box (AN inductors,
capacitors and 50 Ω resistors) are real lab equipment, not parasitics.

| Part | Parasitic | Value | Source / how it was derived |
|---|---|---|---|
| **FL1** CMC 2 × 1 mH, 1 A | DCR per line | 0.10 Ω | Typical for 1 mH / 1 A chokes (datasheets give 0.05–0.2 Ω) |
| | Coupling k | 0.996 → 4 µH leakage per line | Leakage is typically 0.3–1 % of L; it acts as an extra **differential-mode** inductor (8 µH total) |
| | Winding capacitance Cw | 8 pF per winding | Chosen so the self-resonance is ~1.3–1.8 MHz, where the impedance curves of 1 mH chokes peak |
| | Core loss Rcore | 8 kΩ per winding | Sets the peak common-mode impedance at ~4 kΩ, matching typical datasheet \|Z\| curves |
| | Loss in series with Cw | 20 Ω | Modelling choice: winding capacitance is lossy. Checked in section 6.7 |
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

**How to read it:** each panel is one part. The x axis is frequency, the y axis is the part's impedance
|Z| in ohms (log scale). Dashed lines are ideal parts, solid lines the real models; the dotted vertical
line is the 1.46 MHz switching frequency.
* Both capacitors stop acting as capacitors at about 1–2 MHz (the V-shaped dip is the self-resonance),
  right at the switching frequency. Above that, their ESL sets how much they can do.
* The CMC's common-mode impedance peaks at ~4 kΩ near 1.3 MHz, then falls, because its winding
  capacitance takes over.
* L1 is a near-perfect 1 µH up to ~30 MHz.

---

## 6. The simulations one by one

All numbers below come from `sim/results/results.json` and `sim/results/emissions.json`.

**Why several kinds of simulation?**
* The **AC analyses** (tabs 2 and 3) answer "how well does the filter block noise at each frequency?"
  and "could the filter make the buck unstable?". They use tiny sine waves, so they are fast and exact,
  but they cannot show anything that changes over time.
* The **transient** (tab 1) answers "what really happens over time": plugging in the supply, load
  changes, ripple. It is slower and has some numerical noise.
* The **FFT** (tab 4) turns the transient into a spectrum, so the noise can be compared with the
  CISPR 25 limits, like the lab's EMI receiver does.

### 6.1 How the buck is modelled

**B1** draws what a buck draws from its input: 1.46 MHz pulses (11.5 % duty, ~1.5 A peak, 5 ns edges).
Their size is set so the input power stays at 3.3 V × 1.5 A / 90 % = **5.5 W** (172 mA average at
32 V). Like a real regulator, it draws *more* current when the input voltage drops. That is a
*negative input resistance* of −32²/5.5 = **−186 Ω**, and it is why a filter can make a buck unstable
(section 6.3). RS1/CS1 make the model respond to slow changes only (~20 kHz), like a real control
loop. **VEN1** scales the load over time: off, then a soft-start from 0.1 to 0.6 ms, then the load
steps.

### 6.2 Differential-mode attenuation (KiCad tab 2)

**Why:** to see how much of the buck's noise current gets past the filter, at every frequency.
**How:** a 1 A AC test current (ITEST1) is injected where the buck sits, and the simulation measures
how much of it reaches the board input (`V(ISUP)`, the current through VDUT1), with the CISPR 25 AN as
the source.

![Attenuation](docs/img/attenuation.png)

**How to read it:** x = frequency, y = (current leaving the board) ÷ (buck's noise current) in dB.
0 dB = all of it leaves; −100 dB = one hundred-thousandth. Lower is better. The dotted vertical lines
are the switching frequency and its harmonics, where the buck really produces noise.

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
  whether that resonance hurts the buck, which section 6.3 checks.

### 6.3 Stability check: filter output impedance (KiCad tab 3)

**Why:** a buck plus an input filter can oscillate. Middlebrook's rule (R. D. Middlebrook, *Input
filter considerations in design and application of switching regulators*, IEEE IAS 1976): the
filter's output impedance, seen from the buck, must stay **well below** the buck's input impedance
(186 Ω here) at every frequency.
**How:** the same 1 A test current; the voltage it makes at VBUCK is the impedance in ohms.

![Output impedance](docs/img/output_impedance.png)

**How to read it:** x = frequency, y = impedance in ohms (log scale). The dashed horizontal line is the
buck's 186 Ω. Every curve must stay far below it; a factor of 10 (20 dB) or more is comfortable.

| Case | Peak \|Zout\| | Margin to 186 Ω |
|---|---|---|
| as designed | 2.9 Ω at 6.5 kHz | ~64 × (36 dB) |
| caps derated | 6.9 Ω at 10 kHz | ~27 × (28 dB) |
| with 47 µF / 0.3 Ω damping | 0.87 Ω at 4.2 kHz | ~210 × (47 dB) |
| same filter with **ideal** parts | **70 Ω** at 6.5 kHz | **only 2.7 × (8.5 dB): marginal** |

The last row is the reason to model parasitics at all. With ideal parts, the simulation says the filter
is close to unstable. In reality the capacitors' ESR and the inductors' DCR damp the resonance, and the
filter is fine.

### 6.4 Hot-plug and start-up (KiCad tab 1)

**Why:** the moment the supply is connected is the most violent event the filter sees.
**How:** the supply jumps to 32 V in 1 µs at t = 0 (worst case: plugging in a live cable). The buck
waits 100 µs, soft-starts until 600 µs, then runs at full load.

![Start-up](docs/img/startup.png)

**How to read it:** top left = buck input voltage in the first 150 µs; the dashed line is 32 V.
Bottom left = the current rushing into the board. Right = the whole 3 ms run, zoomed in around 32 V
(each point is averaged over one switching period so the ripple does not hide the slow changes).

| Case | Peak voltage at the buck | Peak inrush current |
|---|---|---|
| as designed | **52.7 V** | 34 A |
| caps derated | **56.4 V** | 24 A |
| with damping cap | 41.6 V | 43 A |

**This is the most important finding.** When you hot-plug, the AN, harness and choke inductance
resonate with the capacitors, and the input rings up to about 1.65 × 32 V. That is above the 50 V
rating of the capacitors, and above the maximum input of many 36–42 V buck ICs. In the vehicle the
harness is longer than 200 mm, which lowers the resonance frequency but does not remove it. Real
cables and connectors add some extra damping (contact resistance, sparking), but do not rely on it.
Choose one or more:
* fit **CD1** (47 µF electrolytic, ~0.3 Ω ESR), which brings the peak down to 42 V, and use 63 V or
  100 V rated C1/C2 (this also reduces their DC-bias derating),
* add a TVS diode at VFIN. Size it by its *clamping* voltage, not its stand-off voltage: a 33–36 V
  stand-off part clamps at ~55–60 V, so it only protects parts rated above that,
* use a buck rated for ≥ 60 V input.

For automotive use, also check the supply transients of ISO 7637-2 and ISO 16750-2 (for example the
load dump of a 24 V system). Those are far larger than a hot-plug and need a TVS diode or a surge
stopper in front of this filter. They are not simulated here.

### 6.5 Load release and load step (KiCad tab 1, 1.5 ms and 2.0 ms)

**Why:** sudden load changes make the filter ring, and the buck must not see a big dip.
**How:** at 1.5 ms the load drops from 1.5 A to 0 in 1 µs. At 2.0 ms it comes back from 0 to 1.5 A in
1 µs, with no soft-start. That is harsher than any real buck does.

![Load step](docs/img/load_step.png)

**How to read it:** left = load release, right = load step, from 50 µs before to 400 µs after the
change, averaged over one switching period. The note in each panel says how far the voltage moved from
its level just before.

| Case | Rise on release | Dip on step |
|---|---|---|
| as designed | 148 mV | 157 mV |
| caps derated | 262 mV | 232 mV |
| with damping cap | 88 mV | 87 mV |

These are small (< 0.9 % of 32 V) and settle within ~200 µs. The buck will not notice.

### 6.6 Steady-state ripple at full load

**Why:** to see how much switching ripple is left on each node.

![Ripple](docs/img/ripple.png)

**How to read it:** three switching periods (~2 µs) at full load. Top = VBUCK, middle = VFIN, bottom =
the board input current minus its 172 mA average, in nA.
* **VBUCK** (C2, right at the buck): ~420 mVpp at full bandwidth, 176 mVpp as seen on a 20 MHz scope.
  The tall narrow spikes are C2's ESL: V = L·di/dt = 0.7 nH × 1.5 A / 5 ns ≈ 0.2 V. A 100 nF 0402
  capacitor right at the buck's VIN pin (very low ESL) is the usual fix. Add one on the real board.
* **VFIN** (C1, before L1): 11 mVpp (20 MHz). L1 blocks most of the ripple.
* **Board input current**: 172 mA DC with only ~35 µApp of ripple left.
* The single, one-sample spikes that change from period to period are a simulation artefact. A 2 ns
  time step cannot follow 5 ns edges through sub-nanohenry inductors. Trust the 20 MHz-limited numbers.

### 6.7 Checking the 20 Ω in series with the winding capacitances

An ideal capacitor in parallel with an ideal inductor makes a resonance with no loss, so it rings
forever. With the capacitor ESLs, L1's 5 pF and the choke's 8 pF form a resonance near **1.7 GHz**. A
real winding capacitance is lossy (dielectric loss, and skin effect in the wire at GHz), so the
models put 20 Ω in series with it. The check:

![Ringing check](docs/img/ringing_check.png)

**How to read it:** the impedance at the buck input, with and without the 20 Ω. A tall narrow peak
means ringing.
* Without the 20 Ω there is a sharp **~280 Ω peak at 1.74 GHz**, which would ring on every switching
  edge. With it, the peak is gone.
* It does not change anything that matters: L1's impedance changes by < 0.03 % below 30 MHz, and the
  choke's by < 0.3 % below 100 MHz.

### 6.8 Common-mode noise and the choke

**Why:** the switch node (a 32 V square wave) couples into the chassis through stray capacitance.
That current returns through **both** supply wires together, and the two CISPR 25 ANs measure it on
their 50 Ω ports.
**How:** an AC analysis of the common-mode path, with 30 pF of stray capacitance (a metal heatsink or
housing) per 1 V of switch-node voltage.

![Common mode](docs/img/common_mode.png)

**How to read it:** x = frequency, y = common-mode voltage on the AN port in dBµV for every 1 V on the
switch node. Lower is better. Orange = no choke, blue = with the choke, green = choke plus Y-capacitors.

| | Insertion loss at 1.46 MHz | at 14.6 MHz |
|---|---|---|
| CMC alone | 4.0 dB | 9.1 dB |
| CMC + 2 × 4.7 nF Y-capacitors (rails to chassis) | **44.8 dB** | 49.4 dB |

A choke alone does little here. It is a high impedance (~4 kΩ) in series with a source that is
*already* a high impedance (30 pF ≈ 3.6 kΩ at 1.46 MHz). It needs a low-impedance path on the buck side
to divert the noise current into. That is the job of **Y-capacitors** from each rail to chassis. Plan
pads for them. The small bump near 70 kHz on the green curve is the Y-caps resonating with the choke;
it is below the 150 kHz start of CISPR 25.

### 6.9 The EMI graph: conducted emissions vs CISPR 25 Class 5 (KiCad tab 4)

**Why:** this is the actual pass/fail question for the EMI test.

**What the lab does.** The board sits on a metal table (the ground plane). Its supply comes through the
two ANs and the 200 mm harness (box 1 on the schematic). An EMI receiver on each AN's 50 Ω port
sweeps 150 kHz to 108 MHz and reads the noise voltage in dBµV. The lab compares it with the limits
in section 3.

**How the plot is made** (`docs/img/emissions_cispr25.png`, top of this page):
* **Blue dots, the main result**: each of the buck's current harmonics (1.46 MHz, 2.92 MHz, … up to
  108 MHz) times the exact AC transfer from the buck to the AN port. This is the differential-mode
  emission, as an EMI receiver would read it.
* **Blue line**: the FFT of the AN port voltage from the transient (tab 1, from 2.8 to 3.0 ms, Hann
  window). It agrees with the dots within ~2 dB up to 7 MHz. Above ~10 MHz it hits a numerical floor
  caused by the 20 ns time step, so it is drawn faded there. The two methods agreeing is the check that
  both are right.
* **Orange triangles**: the same board with no filter at all, up to 138 dBµV: fails by up to 104 dB.
* **Yellow squares / green diamonds**: common-mode emission per 1 pF of switch-node-to-chassis stray
  capacitance, with the CMC alone and with CMC + Y-caps. Common-mode noise grows with that
  capacitance: each doubling adds 6 dB.
* **Black lines**: the Class 5 limits. Solid = average, dashed = quasi-peak, dotted = peak. Gaps
  between them are frequencies with no limit.

**How to read it:** every mark must be below the solid black line in the same band. The vertical
distance between them, in dB, is the margin.

**Margins** (differential mode, against the average limit):

| Band | Worst DM level | Limit | Margin | Max stray C, CMC only | Max stray C, CMC + Y-caps |
|---|---|---|---|---|---|
| 0.53–1.8 MHz | −10.9 dBµV | 34 | 44.9 dB | 0.063 pF | 11 pF |
| 26–28 MHz | −42.1 dBµV | 24 | 66.1 dB | 0.010 pF | 2.8 pF |
| 30–68 MHz | −21.0 dBµV | 24 | 45.0 dB | 0.0053 pF | 1.5 pF |
| 68–108 MHz | −2.3 dBµV | 18 | **20.3 dB** | **0.0032 pF** | **0.9 pF** |

* No switching harmonic falls in the LW (0.15–0.3 MHz) or SW (5.9–6.2 MHz) bands. The 4th harmonic,
  5.84 MHz, is only 60 kHz below the SW band. If the buck's frequency can drift up by 1 % or more
  (most bucks allow ±5–10 %), it lands in the band. That is still a pass for differential mode
  (−5.9 dBµV vs 33), but consider a buck with a fixed or spread-spectrum clock.
* **Differential mode passes with ≥ 20 dB margin**, even allowing for real layouts losing some filter
  attenuation (section 6.2).
* **Common mode decides the result.** The last two columns give the largest switch-node-to-chassis
  stray capacitance that still passes. Without Y-caps it is 0.003 pF: impossible. With 2 × 4.7 nF
  Y-caps it is 0.9 pF: keep the switch-node copper small, put the buck on the side away from the
  chassis/housing, and use a ground plane under it.
* **In KiCad (tab 4):** the tab's ngspice commands take `V(LISNP)` and `V(LISNN)` from tab 1, resample
  2.8–3.0 ms onto a 1 ns grid, remove the DC, apply a Hann window, convert to µV rms and run `fft`. The
  plot's "dB" axis therefore reads directly in **dBµV**. KiCad shows up to 500 MHz; CISPR 25 conducted
  emissions cover 0.15–108 MHz.

---

## 7. The ERC warnings, explained

KiCad's Electrical Rules Check (*Inspect → Electrical Rules Checker*) reports **0 errors and 3 warnings**
(`sim/erc.rpt`). All three are the same kind, "Label connected to only one pin", and all are expected:

| Warning | Why it is there | Why it is fine |
|---|---|---|
| Global label `PWM` connected to only one pin | VPWM1 drives the label PWM, but nothing is wired to it: B1 reads `V(PWM)` inside its formula | SPICE formulas can read any node by name; ERC cannot see that |
| Global label `EN` connected to only one pin | Same for VEN1 and the load profile `V(EN)` | Same |
| Global label `ISUP` connected to only one pin | B3's output node, only used to plot the board current | It is a probe; nothing needs to connect to it |

ERC also skips some checks by design (listed at the end of `sim/erc.rpt`), such as "SPICE model issue",
because KiCad's checker does not understand the custom subcircuits in `models/input_filter.lib`. The
simulator itself loads them without problems.

---

## 8. Did the KiCad simulator really run it?

Yes, in two ways:
* The screenshots in section 4 are from the real KiCad 10.0.9 simulator (run on a virtual display),
  with all four tabs plotting.
* `sim/kicad_sim_check.py` runs each saved tab the way KiCad 10's simulator does. It follows the
  KiCad 10.0 source code step by step and uses the same `libngspice` that the KiCad Flatpak loads:
  1. it reads the workbook with the same required keys,
  2. it builds the netlist like KiCad's simulator (the schematic's analysis line is replaced by the
     tab's command, and `.save all` is added). It uses KiCad's rule that one text box = one directive,
     so it would have caught the AC bug described in section 4,
  3. it sends KiCad's ngspice setting (`set ngbehavior=ltpsa` for this project's compatibility mode),
  4. it defines the user signals with `let`, quoting net names like KiCad does,
  5. it applies KiCad's rule for which saved traces survive a Run,
  6. FFT tabs run like KiCad's: `setplot` to the TRAN result, then the tab's commands line by line,
  7. it compares the data with `run_sims.py`.

Result (`sim/results/kicad_check.json`):

| Tab | Runs | Traces kept after Run | Difference vs scripts |
|---|---|---|---|
| 1 `.tran 2n 3m 0 20n` | yes, ~456 000 points, ~4 s | 3 / 3 | 0.0 V / 0.0 A (identical) |
| 2 `.ac …` attenuation | yes, 1 261 points | 1 / 1 | 0.0 dB |
| 3 `.ac …` output impedance | yes, 1 261 points | 1 / 1 | 0.0 dB |
| 4 FFT of tab 1 (EMI graph) | yes, 100 001 points (5 kHz steps) | 2 / 2 | 0.0 dB on the first 10 harmonics |

---

## 9. What the model does *not* include

* PCB layout: trace inductance, coupling between input and output, ground-plane impedance. In
  practice these limit the attenuation to ~60–80 dB.
* The buck's own input capacitance and its real control loop. B1 is a behavioural approximation.
* Temperature and tolerance. MLCC capacitance also varies ±10–20 % on top of the DC-bias loss.
* Harness capacitance and skin effect. Inter-winding capacitance of the choke (between the two lines).
* Saturation of L1 and FL1. At 0.17 A DC they are far below their ratings.
* The real switch-node-to-chassis capacitance (it depends on the layout and housing; section 6.9 gives
  the allowance instead), radiated emissions (CISPR 25 also has antenna tests), and automotive supply
  transients (ISO 7637-2, ISO 16750-2).
* The lab's receiver uses a 9 kHz bandwidth below 30 MHz and 120 kHz above. The simulation gives the
  level of each harmonic, which is what such a receiver reads for steady tones.

---

## 10. What to do on the real board (checklist)

1. Use **63 V or 100 V** rated C1/C2, and fit **CD1** (47 µF, ~0.3 Ω ESR electrolytic) for hot-plug.
2. Add a **TVS** (or surge stopper) in front of the filter for ISO 7637-2 / ISO 16750-2 transients.
3. Add a **100 nF 0402** capacitor right at the buck's VIN pin.
4. Place pads for **2 × 4.7 nF Y-capacitors** from + and − to chassis, next to the choke on the buck side.
5. Keep the **switch-node copper small**, with a solid ground plane under the buck, away from the
   housing (target stray capacitance < 1 pF).
6. Keep the filter's input and output sides apart on the PCB, so noise cannot jump past the filter.
7. Replace the typical parasitic values with the real parts' datasheet values and re-run.
8. Check the buck's switching-frequency tolerance against the 5.9–6.2 MHz SW band.
9. Do a pre-compliance conducted-emission scan with a real AN before the formal test.

---

## 11. Re-running everything from the command line

```
./run_all.sh
```

It regenerates the schematic and workbook, exports the netlist, runs ERC, runs every simulation, runs
the KiCad-tab check, draws every plot and exports the schematic images. It needs the KiCad 10 Flatpak
and python3 (the plot environment in `sim/.venv` is created on first run).

Because the laptop once froze with FreeCAD and ngspice running together, every ngspice job runs alone,
at low priority, capped at 3 GB RAM and one CPU, and the script waits while FreeCAD is busy.

---

## 12. Files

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
| `sim/erc.rpt` | The ERC report (section 7) |
| `docs/img/` | All plots, the schematic images and the KiCad screenshots (`kicad_gui_tab1-4.png`) |
| `docs/input_filter_schematic.pdf` | The full schematic sheet |
| `run_all.sh` | Does everything above, one ngspice job at a time, pausing while FreeCAD is busy |
