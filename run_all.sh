#!/usr/bin/env bash
# Re-run the whole flow: schematic -> SPICE netlist -> ngspice -> plots -> images.
# Needs: KiCad 10 flatpak (org.kicad.KiCad 10.0.9) and python3 (for the plot venv).
#
# Safety (the laptop once froze with FreeCAD and ngspice running together):
#  - every ngspice job runs alone, at low priority, capped at 3 GB RAM / 1 CPU
#  - before each job the script waits while FreeCAD is busy (> 20 % CPU)
set -euo pipefail
cd "$(dirname "$0")"
K="flatpak run --command=kicad-cli org.kicad.KiCad"
KPY="flatpak run --command=python org.kicad.KiCad"

wait_for_freecad() {
  while pid=$(pgrep -xf '^FreeCAD.*' | head -1) && [ -n "$pid" ] &&
        [ "$(ps -o pcpu= -p "$pid" | awk '{print int($1)}')" -gt 20 ]; do
    echo "FreeCAD is busy - waiting 30 s before the next ngspice job"; sleep 30
  done
}
ngspice_job() {   # one simulation job, alone, capped
  wait_for_freecad
  systemd-run --user --scope -q -p MemoryMax=3G -p CPUQuota=100% nice -n 10 $KPY "$@"
}

# 1. schematic + KiCad simulator workbook (native KiCad 10 format via 'kicad-cli sch upgrade')
python3 tools/gen_schematic.py

# 2. netlist exactly as KiCad's simulator sees the schematic, and ERC
$K sch export netlist --format spice -o sim/input_filter.cir input_filter.kicad_sch
$K sch erc -o sim/erc.rpt input_filter.kicad_sch || true

# 3. simulations with KiCad's bundled libngspice, one job at a time (~1 min in total)
for section in ac parts ring cm tran_base tran_damped tran_derated; do
  ngspice_job sim/run_sims.py "$section"
done
# 4. run the four saved KiCad simulator tabs (TRAN, AC, AC, FFT of the TRAN) the way
#    KiCad 10 does and compare with the scripts.  One job: the FFT tab needs tab 1's result.
ngspice_job sim/kicad_sim_check.py

# 5. plots (private venv with matplotlib, created on first run)
if [ ! -x sim/.venv/bin/python ]; then
  python3 -m venv sim/.venv && sim/.venv/bin/pip install -q numpy matplotlib
fi
sim/.venv/bin/python sim/plot_results.py

# 6. schematic images for the docs
flatpak run --command=sh org.kicad.KiCad -c \
  'kicad-cli sch export pdf -o docs/input_filter_schematic.pdf input_filter.kicad_sch &&
   pdftoppm -png -r 110 -singlefile docs/input_filter_schematic.pdf docs/img/schematic &&
   pdftoppm -png -r 150 -singlefile -x 0 -y 70 -W 2480 -H 1000 docs/input_filter_schematic.pdf docs/img/schematic_detail'
