# Lichttest S7 — LED end-of-line testing with CODESYS and Unity

[Watch the browser replay](https://aayushmotwani-dev.github.io/Lichttest-S7/web/) · [Windows release](https://github.com/aayushmotwani-dev/Lichttest-S7/releases/latest)

**SPS-Programmierung und Prüftechnik** · Die simulierte Prüfstation misst Spannung, Strom und Helligkeit. Nach einem fehlerhaften Modul bleibt der nächste Prüfzyklus gesperrt, bis das Teil in der Ausschussbox liegt.

End-of-line test station for LED modules, programmed in IEC 61131-3
Structured Text and running in CODESYS. An operator puts a module into the
fixture. The station clamps it, powers it, measures voltage, current and
brightness, decides OK or NOK, and stores the result with the serial number.
NOK parts must go into a locked reject box before the next test.

The program runs in the CODESYS simulation with an operator panel, automated
checks and a Unity 3D twin that follows the PLC live. The same logic is also
written in Siemens SCL for an S7-1200 G2 (`plc/`). That version is not compiled
in TIA Portal yet: [docs/tia-notes.md](docs/tia-notes.md).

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

## How it decides OK or NOK

- The outputs are not set inside the steps. One block at the end derives every
  output from the current step, so no jump can leave the test power on.
- The short check uses the raw current, before calibration. A wrong gain or
  offset cannot hide a short.
- A hard short and a broken current wire read the same while the power is on.
  The station calls both a short (NOK), then looks again with the power off: if
  the signal is still too high, it is the wire (F07).
- An E-stop after the verdict does not free a NOK part. The station homes,
  stores the record and still asks for the reject box.
- Stop during a test writes an ABORTED record, so the history shows that the
  part was in the station but not tested.

Known limit: records and counters are not retentive, a power cycle clears them
([spec, section 7](docs/01-spec.md)).

## How the parts fit together

```
plc/*.scl           the same logic in Siemens SCL for an S7-1200 G2
  |
  |-- codesys/src/*.st      port to CODESYS ST, runs in the CODESYS simulation
  |      |                  scenario checks (Test-PLC.cmd), operator panel
  |      '-- TCP 127.0.0.1  Start-Live.cmd: Unity sends switches and buttons,
  |                         the PLC answers with its outputs and values
  |
  '-- sim/lichttest_model.py  Python copy of the SCL, scan by scan, with tests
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
| `docs/04-test-plan.md` | Test cases for the Siemens version in PLCSIM |
| `docs/05-hmi.md` | Planned WinCC Unified screens, alarm texts, colour rules |
| `docs/learn.md` | How it all works, explained from the start |
| `docs/tia-notes.md` | Siemens version: what to check on the first TIA Portal import |
| `plc/*.scl` | SCL sources: data types and DBs, sequence, simulation, OB1 |
| `sim/` | Python model of the SCL, scan by scan, with tests |
| `docs/render/` | Blender scripts for the station pictures and the demo video |
| `codesys/` | The SCL ported to CODESYS ST, with operator panel and scenario checks, see its README |
| `unity/` | 3D twin of the station that replays the model or follows the CODESYS simulation live, see `UNITY-DEMO.md` |
| `web/`, `hmi/` | Browser replay of three runs and a local operator panel on the model, see `WEB.md` |

## Status

- CODESYS program, Python model and Unity twin: run and tested in simulation.
  No real hardware.
- Siemens version in `plc/`: written and compared with the Python model and the
  CODESYS port, not compiled yet.

## Tests

`sim/lichttest_model.py` is a Python copy of `TestSequence`, `Scale`,
`PlantSim` and OB1, written to behave like the S7 scan by scan (IEC timers,
edges, REAL as 32-bit float). `sim/test_lichttest.py` runs the test plan
groups A-E, edge cases and seeded random (monkey) tests, and checks safety
invariants after every scan. Python 3, standard library only:

```
python -m unittest discover sim
```

74 tests, a few seconds. The model tests the logic, not the compiled blocks:
see `docs/learn.md`, section 10. `.github/workflows/tests.yml` runs the same
command on Ubuntu with Python 3.12 on every push.

Other checks, run on Windows:

- `codesys\Test-PLC.cmd` builds the CODESYS project and runs 120 checks in
  the simulation: 97 for the station logic, with the same expected values as
  the Python tests, and 23 for the panel texts.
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

The demo video ([docs/demo.mp4](docs/demo.mp4), 25 s) follows
`docs/render/cycle.json`, a trace of the Python model through one OK and one
NOK cycle (outputs, step, U, I and lux per scan). `cycle.py` writes the trace,
`demo.py` renders one frame per 1/30 s into `docs/render/frames/` (not in
Git), ffmpeg joins them:

```
python docs/render/cycle.py
blender -b --factory-startup -P docs/render/demo.py
ffmpeg -framerate 30 -i docs/render/frames/f%04d.png -c:v libx264 -crf 20 -pix_fmt yuv420p -movflags +faststart docs/demo.mp4
```

## Tools

CODESYS V3.5 SP22 Patch 3 (integrated simulation), Unity 6000.3, Python 3.12
(standard library only), Blender 5.1, ffmpeg.

## License

MIT, see [LICENSE](LICENSE). The Poly Haven files in `unity/Assets/ThirdParty` are CC0 and keep their own license.

---

[Aayush Motwani](https://github.com/aayushmotwani-dev) · [Engineering portfolio](https://aayushmotwani.vercel.app/)
