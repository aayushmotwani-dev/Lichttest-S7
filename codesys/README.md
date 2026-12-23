# Lichttest | CODESYS simulation

A port of the Siemens SCL in `plc/` to CODESYS Structured Text. It runs in the
integrated simulation of CODESYS V3.5 SP22 Patch 3 only. There is no I/O
mapping, no safety controller and no hardware download.

## Files

| File | Purpose |
|---|---|
| `src/*.st` | The Structured Text source, one file per POU or type |
| `Lichttest.project` | Built from `src`, open this one in the IDE |
| `Lichttest-HMI.project` | The same program plus the native operator panel |
| `OperatorPanel.export` | Copy of the panel that Build.cmd draws from `panel.py` |
| `Build.cmd`, `build.py` | Build both projects from an empty standard project |
| `Test-PLC.cmd`, `test_simulation.py` | Run the scenario checks in the simulation |
| `session.py` | Live link to the Unity player, started by `../Start-Live.cmd` |

`src` is the source and the projects are generated from it. `build.py` creates
an empty project with a CODESYS Control Win V3 x64 device, an application with
the Standard library, a MainTask (cyclic, 10 ms) that calls PLC_PRG, and the
POUs and types from `src`. Edit `src`, close the projects in the IDE, then run
`Build.cmd`. The build stops on any compile error or warning.

## First cycle by hand

1. Open `Lichttest.project`, check Online > Simulation, log in and start.
2. Monitor `PLC_PRG.Hmi.stepNo`. It goes to 10. `SimCtrl.partIn` starts TRUE
   and `Hmi.serial` starts at DEMO-001.
3. Write `SimCtrl.start` TRUE, then FALSE. The station clamps, lowers the pins,
   powers and measures the LED and ends in step 100 (OK). See `Hmi.last`.
4. Set `SimCtrl.partIn` FALSE: the station goes back to step 10 and clears the
   serial. Set `partIn` TRUE again, write a new `Hmi.serial`, set
   `SimCtrl.fLedDim` TRUE and pulse `start`. The cycle ends in step 110 (NOK,
   reason 6). Pulse `SimCtrl.putInReject` to finish it.
5. `SimCtrl.estop` TRUE gives step 900 with the test power off. Clear it, then
   pulse `SimCtrl.reset`.

The other fault switches are in `SimCtrl`, see `src/ST_SimCtrl.st`.

## Tests

`Test-PLC.cmd` copies the project to a temporary folder, builds it, logs in to
the simulation and runs 120 checks: 97 for the station logic and 23 for the
panel texts. The logic checks follow the tests in
`sim/test_lichttest.py`, named in the log, with the same expected values:

- OK cycle with u, i, lux and cycle time, part removed, missing serial (F08),
  retest of a serial, Start blocked while Stop is pressed
- dim LED (reason 6), reject counted only after the part passed the slot
- hard short above RAW_MAX: SHORT verdict, NOK, warning 6
- 32767 while powered: SHORT, then F07 because the current is still high after
  power off, record stored after Reset
- broken light wire before power: F07, no record
- clamp and pins end positions lost while powered (F03, F04), guard open (F02),
  part removed (F10), E-stop (F01)
- ABORTED record on Stop and on the key switch, retest search that skips
  ABORTED, clamp interlock, power interlock and short check in Manual

The result is in `last-test.log`.

## Verification

Last run on 23 December 2026, integrated simulation only:

- `Build.cmd`: both projects 0 errors, 0 warnings.
- `Test-PLC.cmd`: 120 of 120 checks passed.
- Break check (22 December): with `AND NOT Results.buf[k].aborted` removed
  from the retest search, the run failed at `Hmi.last.retest`. The line was
  restored and the run passed again.

Siemens compilation, PLCSIM and real hardware are not covered by this.

## Differences from the Siemens version

- PlantSim, TestSequence and OB1 are one program, PLC_PRG, in the same order:
  plant first, then the sequence. The data blocks are structs in PLC_PRG
  (`Recipe`, `Results`, `Hmi`, `SimCtrl`) with the same start values, set on
  the first scan. The demo adds `SimCtrl.partIn := TRUE` and the serial
  DEMO-001.
- `Scale` is `LT_Scale`. `TON_TIME` and `TP_TIME` are `TON` and `TP`.
- `RD_LOC_T` is not used: `Hmi.last.stamp` is the PLC uptime from `TIME()`, a
  `TIME`, not a `DTL`.
- `Clock_1Hz` is the CPU clock memory on the S7. Here it is made from `TIME()`.

## Live link

`../Start-Live.cmd` runs `session.py` in the CODESYS script runtime. It copies
the project to a temporary folder, adds one string `UnityState` that is filled
in a single PLC scan, builds, logs in to the simulation and starts
`LocalDemo/Lichttest.exe -livePort <port> -screen-fullscreen 0 -logFile <file>`,
plus `-testLoop` for `Start-Live.cmd test`.

Protocol, lock-step over TCP on 127.0.0.1:

- `session.py` listens on the port it passes with `-livePort`. The player
  connects once and keeps the connection.
- The player sends one line: integers separated by one space, ending in `\n`:
  `partIn guardOpen fLedDim estop start reset putInReject serialNo`. The first
  seven are 0 or 1. With `start` = 1 the serial becomes `U` plus `serialNo`
  with 8 digits.
- `session.py` writes the changed inputs, waits 20 ms and answers with one
  line in the same format: `stepNo ClampClose PinsDown GuardClosed PartPresent
  TestPower uNow iNow luxNow LampGreen LampYellow LampRed RejectSlot okCount
  nokCount warning fault ClampClosed ClampOpen PinsDownSensor PinsUp StartLamp
  RejectUnlock Horn EStopOk PlcMs`, 26 values. The names are the PLC_PRG
  variables (`DQ_PinsDown` is the valve, `DI_PinsDown` the sensor). Booleans
  are 0 or 1, the three measured values are decimals with a point.
- `UnityState` is a STRING(255). The longest reply of the run is written to the
  log; the test fails if it reaches 255 characters (83 in the last run).
- The player sends the next line only after it has the answer. The session ends
  when the player closes the connection or exits. If no line arrives for 35 s,
  the session stops with an error.

Timing: the PLC runs free in real time with the times of the Siemens version:
clamp travel 400 ms, pins 300 ms, settle 500 ms, 10 samples 50 ms apart,
discharge 200 ms. One exchange takes about 200 ms on the development PC, so
one test cycle spans about 16 exchanges. `PlcMs` is the PLC uptime in ms at
the moment of the answer. The difference between two answers is the PLC time
between them, so the player can pace its motion to it.

If `LIVE_PLAYER` is set, that program is started instead of the Unity player,
to test the link without Unity. The log is `live.log`, or
`closed-loop-test.log` in test mode.

## Native operator panel

Open `Lichttest-HMI.project`, log in to the simulation, start and open
Application > OperatorPanel (1000 x 640 pixels).

| Area | Shows |
|---|---|
| Header | Step number and step name, e.g. `Step 100 OK, remove the module` |
| Fault | `No fault`, or red: `FAULT F01 E-stop pressed` |
| Warning | `No warning`, or yellow: `WARNING F08 No serial number`; F11 shows as `Info` without colour |
| Next step | What to do now, e.g. `Put a module in. Type a serial number. Press Start.` |
| Live values | Voltage, current and light now (0 while the test power is off), OK and NOK counts |
| Last result | Serial, verdict (`OK`, `NOK, reason LUX_LOW (light too low)`, `ABORTED, not tested: test again`), U, I and light of the last test, kept until the next test |
| Station | Switches `Module in fixture: YES/NO`, `Guard: CLOSED/OPEN`, `E-stop: released/PRESSED` |
| Commands | Push buttons Start, Reset and Put module in reject box (TRUE only while pressed) |
| Serial | Click the field to type the serial number. Use a new one for each test, or the record counts as a retest |
| Fault simulation | Switches `LED dim (NOK test)` and `Clamp stuck (F03)` |

Build.cmd draws the panel from `panel.py` (the list `LAYOUT`: position, size,
text, variable and colour of every element) and saves a copy to
`OperatorPanel.export`. To change the panel, edit `LAYOUT` and run Build.cmd.
The texts come from the program `PanelText` (`src/PanelText.st`). It only reads
PLC_PRG, so the station logic does not depend on it. `test_simulation.py`
checks the texts for several states.

Look: grey background (ISA-101). Colour only for an abnormal state: red with a
white square for a fault, yellow with a black circle for a warning. Every state
is also written as a word. Fields you can type into have a dark frame and a
note such as "click to change".

Project Environment dialog: Build.cmd opens the saved HMI project again with all
updates (visualization profile, symbols, libraries), saves it and checks that a
second open finds nothing to update (build.log: `updates on second open:
False`). So the dialog and the changed mark (*) should not appear on opening.
If they still do, choose "Set all to newest" and save once.

