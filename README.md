# Lichttest S7

End-of-line test station for LED modules on a Siemens S7-1200 G2
(CPU 1214C G2), programmed in SCL in TIA Portal. An operator puts a module
into the fixture. The station clamps it, powers it, measures voltage, current
and brightness, decides OK or NOK, and stores the result with the serial
number. NOK parts must go into a locked reject box before the next test.

A simulation block in the PLC plays the fixture and the LED module, with
switchable faults, so the station can be tested in PLCSIM without hardware.

![Lichttest S7 station in step 50, Measure](docs/station.png)

A Blender render of the station as the documents describe it, in step 50
(Measure). There is no real hardware.

![One OK module, then one NOK module into the reject box](docs/demo.gif)

One OK and one NOK test cycle, driven scan by scan by the Python model of the
SCL: [docs/demo.mp4](docs/demo.mp4) (25 s).

## Folders

| Path | Content |
|------|---------|
| `docs/01-spec.md` | What the station does, limits, faults |
| `docs/02-io-list.md` | Inputs, outputs, analog channels |
| `docs/03-sequence.md` | Step sequence, checks, verdict, manual mode |
| `docs/04-test-plan.md` | Test cases for PLCSIM |
| `docs/05-hmi.md` | WinCC Unified screens, alarm texts, colour rules |
| `docs/learn.md` | How it all works, explained from the start |
| `plc/*.scl` | SCL sources: data types and DBs, sequence, simulation, OB1 |
| `sim/` | Python model of the SCL, scan by scan, with tests |
| `docs/render/` | Blender scripts for the station pictures and the demo video |
| `codesys/` | The SCL ported to CODESYS ST, run in the CODESYS simulation with 112 checks, see its README |
| `unity/` | 3D twin of the station that replays the model or follows the CODESYS simulation live, see `UNITY-DEMO.md` |
| `web/`, `hmi/` | Browser replay of three runs and a local operator panel on the model, see `WEB.md` |

## Status

- Done: specification, I/O list, step sequence, SCL sources, test plan,
  HMI screen description, a Python model of the sequence with 73 tests.
- Not done yet: compiling the SCL in TIA Portal, building the WinCC Unified
  screens, running the test plan in PLCSIM. These wait for the TIA Portal trial.
- The SCL has been checked by reading it against the step table and by the
  Python model in `sim/`. It has not been compiled. Tested in simulation
  only. Expect a few compile fixes on first import.

Points to confirm on first compile:

- Static timers and edges declared as `TON_TIME`, `TP_TIME`, `R_TRIG` without
  the instruction attributes TIA writes on export.
- `RD_LOC_T(OUT => ...)`, `TIME_TO_DINT`, String compare with `=`, `VAR CONSTANT`.
- `REAL_TO_LREAL`, `LREAL_TO_REAL`, `INT_TO_LREAL` in step 50.
- `REAL_TO_INT` in `PlantSim`: the Python model rounds to the nearest
  integer, ties to even. No test depends on the tie case.
- The analog module reports 32767 above 32511 (overflow) and for a broken
  4-20 mA wire. `PlantSim` and F07 rely on this; check it in the module manual.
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

## Tests without TIA Portal

`sim/lichttest_model.py` is a Python copy of `TestSequence`, `Scale`,
`PlantSim` and OB1, written to behave like the S7 scan by scan (IEC timers,
edges, REAL as 32-bit float). `sim/test_lichttest.py` runs the test plan
groups A-E, edge cases and seeded random (monkey) tests, and checks safety
invariants after every scan. Python 3, standard library only:

```
python -m unittest discover sim
```

It takes a few seconds. The model tests the logic, not the compiled blocks:
see `docs/learn.md`, section 10. `.github/workflows/tests.yml` runs the same
command on Ubuntu with Python 3.12 once the repo is on GitHub.

## Pictures

`docs/render/station.py` models the station from simple shapes and renders
`docs/station.png` and `docs/station-detail.png` (fixture, clamp and contact
pins over the LED module). To render them again with Blender 5.1:

```
blender -b --factory-startup -P docs/render/station.py
```

The lighting uses the HDRI `empty_warehouse_01` by Poly Haven (CC0), stored in
`docs/render/`.

The demo video follows `docs/render/cycle.json`, a trace of the Python model
through one OK and one NOK cycle (outputs, step, U, I and lux per scan).
`cycle.py` writes the trace, `demo.py` renders one frame per 1/30 s into
`docs/render/frames/` (not in Git), ffmpeg joins them:

```
python docs/render/cycle.py
blender -b --factory-startup -P docs/render/demo.py
ffmpeg -framerate 30 -i docs/render/frames/f%04d.png -c:v libx264 -crf 20 -pix_fmt yuv420p -movflags +faststart docs/demo.mp4
```

## Tools

TIA Portal V21.1 with STEP 7 Basic and S7-PLCSIM V9. Both are used as trial
versions.
