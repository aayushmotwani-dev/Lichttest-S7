# Siemens version: notes for TIA Portal

The SCL in `plc/` is written for a CPU 1214C G2 in TIA Portal V21.1 with
STEP 7 Basic and S7-PLCSIM V9. It has been checked by reading it against the
step table, by the Python model in `sim/` and by the CODESYS port in
`codesys/`, but it has not been compiled in TIA Portal yet. Expect a few
compile fixes on the first import. Not done yet: the WinCC Unified screens
from `docs/05-hmi.md` and the PLCSIM test plan in `docs/04-test-plan.md`.

## Points to confirm on first compile

- Static timers and edges declared as `TON_TIME`, `TP_TIME`, `R_TRIG` without
  the instruction attributes TIA writes on export.
- `RD_LOC_T(OUT => ...)`, `TIME_TO_DINT`, String compare with `=`, `VAR CONSTANT`.
- `REAL_TO_LREAL`, `LREAL_TO_REAL`, `INT_TO_LREAL` in step 50.
- `REAL_TO_INT` in `PlantSim`: the Python model rounds to the nearest
  integer, ties to even. No test depends on the tie case.
- The analog module reports 32767 above 32511 (overflow) and for a broken
  4-20 mA wire only if the wire-break diagnostic of the channel is switched on.
  Without it a broken wire may read -32768. That still gives F07, but a wire
  that breaks during the measurement then gives no NOK SHORT record. Check this
  in the module manual.
- Generating OB1 "Main" from source replaces the empty OB1 of a new project.
- `PlantSim` writes the input image. This works because the CPU reads the
  inputs once at the start of each cycle, but watch tables can show the real
  (empty) inputs in between.
- The tag table and the clock memory bit `Clock_1Hz` (M0.5) must exist before generating.

## Using the sources in TIA Portal

1. New project, add a CPU 1214C G2, an analog input module, and switch on
   the clock memory byte (MB0).
2. Create the PLC tags from `docs/02-io-list.md`.
3. Import the three files in `plc/` as external sources, in number order,
   and generate blocks from them.
4. Compile, load into PLCSIM, and work through `docs/04-test-plan.md`.
