# Lichttest S7

End-of-line test station for LED modules on a Siemens S7-1200 G2
(CPU 1214C G2), programmed in SCL. An operator puts a module into the
fixture. The station clamps it, powers it, measures voltage, current and
brightness, decides OK or NOK, and stores the result with the serial number.
NOK parts must go into a locked reject box before the next test.

![Unity twin driven by the CODESYS simulation: an OK test, then a NOK test](docs/twin-live.gif)

The 3D twin in Unity, driven live by the PLC program running in the CODESYS
simulation. Steps, lamps, clamp, pins and measured values all come from the
PLC; the twin only draws them. The full recording, with an E-stop during a
test: [docs/twin-live.mp4](docs/twin-live.mp4) (67 s).

## Try it

Nothing to install:

- Browser replay: [aayushmotwani-dev.github.io/Lichttest-S7/web](https://aayushmotwani-dev.github.io/Lichttest-S7/web/).
  Three recorded runs (OK, dim LED, E-stop), in German and English.
- Windows twin: download `Lichttest-Twin-Windows.zip` from
  [Releases](https://github.com/aayushmotwani-dev/Lichttest-S7/releases/latest),
  extract it and run `Lichttest.exe`. It replays the same three runs in 3D.
  No Unity, CODESYS or Python needed. Windows may warn that the app is
  unsigned; choose "More info", then "Run anyway".

With CODESYS V3.5 SP22 Patch 3 (free from the CODESYS Store):

- Live twin: extract the zip into a folder `LocalDemo` next to
  `Start-Live.cmd` and run `Start-Live.cmd`. CODESYS builds the program, starts
  its simulation and opens the twin. Choose "By hand" in the twin to press
  Start, open the guard or hit the E-stop yourself.
- Operator panel: open `codesys/Lichttest-HMI.project`, log in to the
  simulation, start, and open OperatorPanel.

With Python 3.12 (standard library only): `python -m unittest discover sim`
runs the model tests, `hmi/Start.cmd` serves an operator panel on
http://127.0.0.1:8765/.

## Pictures

| | |
|---|---|
| ![Twin in step 50, measuring](docs/twin-measure.jpg) | ![Twin in step 110, NOK](docs/twin-nok.jpg) |
| Step 50: the pins are down, the LED is lit and the values are read. | Step 110: the dim LED gave 480 lx (minimum 800 lx). The red lamp is on and the reject box is unlocked. |
| ![Twin after the E-stop](docs/twin-estop.jpg) | ![CODESYS panel after a NOK test](docs/codesys-nok.png) |
| E-stop during a test: step 900, fault F01, test power off. The panel says what to do next. | The same PLC program in CODESYS with its operator panel, after the NOK test. |
| ![CODESYS panel, missing serial number](docs/codesys-no-serial.png) | ![CODESYS panel, E-stop](docs/codesys-estop.png) |
| Start without a serial number: the PLC refuses with warning F08. | E-stop: fault F01 in red, with the next step written out. |

## How the parts fit together

```
plc/*.scl           Siemens S7 program (SCL), waits for TIA Portal
  |
  |-- codesys/src/*.st      port to CODESYS ST, runs in the CODESYS simulation
  |      |                  112 checks (Test-PLC.cmd), operator panel
  |      '-- TCP 127.0.0.1  Start-Live.cmd: Unity sends switches and buttons,
  |                         the PLC answers with its outputs and values
  |
  '-- sim/lichttest_model.py  Python copy of the SCL, scan by scan, 73 tests
         |-- web/           browser replay of three recorded runs
         |-- hmi/           local operator panel (Python server)
         '-- unity/         the same 3D twin as a replay (Start-Unity.cmd)
```

In live mode `Start-Live.cmd` starts CODESYS without its window and runs
`codesys/session.py`. That script builds the program, logs in to the
simulation, starts it and launches the twin. The twin sends one line with its
switch and button states; `session.py` writes them into PLC variables and
answers with one line of PLC outputs, step and measured values. The twin waits
for the answer before it sends again. Details: [codesys/README.md](codesys/README.md).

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
  HMI screen description, a Python model of the sequence with 73 tests, the
  CODESYS port with 112 checks and an operator panel, the Unity twin and the
  browser replay.
- Not done yet: compiling the SCL in TIA Portal, building the WinCC Unified
  screens, running the test plan in PLCSIM. These wait for the TIA Portal trial.
- The SCL has been checked by reading it against the step table, by the
  Python model in `sim/` and by the CODESYS port. It has not been compiled by
  TIA Portal. Tested in simulation only. Expect a few compile fixes on first
  import.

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
command on Ubuntu with Python 3.12 on every push.

Other checks, run on Windows:

- `codesys\Test-PLC.cmd` builds the CODESYS project and runs 112 checks in
  the simulation: 91 for the station logic, with the same expected values as
  the Python tests, and 21 for the panel texts.
- `Start-Live.cmd test` runs the twin against the CODESYS simulation and ends
  with CLOSED LOOP PASS.
- 18 EditMode tests in the Unity project compare the twin with rows printed
  from the Python model. `LocalDemo\Lichttest.exe -verifyTwin` checks three
  rows against the 3D scene and ends with TWIN PASS.

## Blender pictures

![Lichttest S7 station in step 50, Measure](docs/station.png)

`docs/render/station.py` models the station from simple shapes and renders
`docs/station.png` and `docs/station-detail.png` (fixture, clamp and contact
pins over the LED module). To render them again with Blender 5.1:

```
blender -b --factory-startup -P docs/render/station.py
```

The lighting uses the HDRI `empty_warehouse_01` by Poly Haven (CC0), stored in
`docs/render/`.

![One OK module, then one NOK module into the reject box](docs/demo.gif)

The demo video ([docs/demo.mp4](docs/demo.mp4), 25 s) follows `docs/render/cycle.json`, a trace of the Python model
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

## License

MIT, see [LICENSE](LICENSE). The Poly Haven files in `unity/Assets/ThirdParty` are CC0 and keep their own license.
