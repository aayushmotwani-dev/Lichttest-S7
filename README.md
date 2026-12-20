# Lichttest S7

End-of-line test station for LED modules on a Siemens S7-1200 G2
(CPU 1214C G2), programmed in SCL in TIA Portal. An operator puts a module
into the fixture. The station clamps it, powers it, measures voltage, current
and brightness, decides OK or NOK, and stores the result with the serial
number. NOK parts must go into a locked reject box before the next test.

A simulation block in the PLC plays the fixture and the LED module, with
switchable faults, so the station can be tested in PLCSIM without hardware.

## Folders

| Path | Content |
|------|---------|
| `docs/01-spec.md` | What the station does, limits, faults |
| `docs/02-io-list.md` | Inputs, outputs, analog channels |
| `docs/03-sequence.md` | Step sequence, checks, verdict, manual mode |
| `docs/04-test-plan.md` | Test cases for PLCSIM |
| `docs/learn.md` | How it all works, explained from the start |
| `plc/*.scl` | SCL sources: data types and DBs, sequence, simulation, OB1 |

## Status

- Done: specification, I/O list, step sequence, SCL sources, test plan.
- Not done yet: compiling the SCL in TIA Portal, the WinCC Unified HMI,
  running the test plan in PLCSIM. These wait for the TIA Portal trial.
- The SCL has been checked by reading it against the step table, not by
  compiling. Expect a few compile fixes on first import.

Points to confirm on first compile:

- Static timers and edges declared as `TON_TIME`, `TP_TIME`, `R_TRIG` without
  the instruction attributes TIA writes on export.
- `RD_LOC_T(OUT => ...)`, `TIME_TO_DINT`, String compare with `=`, `VAR CONSTANT`.
- Generating OB1 "Main" from source replaces the empty OB1 of a new project.
- `PlantSim` writes the input image. This works because the CPU reads the
  inputs once at the start of each cycle, but watch tables can show the real
  (empty) inputs in between.
- Tag table and the `Clock_1Hz` system memory must exist before generating.

## Using the sources in TIA Portal

1. New project, add a CPU 1214C G2, an analog input module, and switch on
   the clock memory byte (MB0).
2. Create the PLC tags from `docs/02-io-list.md`.
3. Import the three files in `plc/` as external sources, in number order,
   and generate blocks from them.
4. Compile, load into PLCSIM, and work through `docs/04-test-plan.md`.

## Tools

TIA Portal V21.1 with STEP 7 Basic and S7-PLCSIM V9. Both are used as trial
versions.
