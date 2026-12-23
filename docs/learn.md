# Learning guide: how Lichttest S7 works

This guide explains the ideas behind the project, in the order you meet them.
It uses the names of the Siemens version in `plc/`. The CODESYS version in
`codesys/src` has the same steps and variables; `codesys/README.md` lists the
differences.

## 1. How a PLC runs a program

A PLC repeats the same loop all the time, every few milliseconds:

1. Read all inputs into memory (the *process image of inputs*, the I area).
2. Run the program once from top to bottom.
3. Write the Q area (the *process image of outputs*) to the real outputs.

So the program never "waits". A step like "wait until the clamp is closed" just
means: in every loop, check the sensor; if it is not there yet, do nothing and
check again next loop. That is why the program is built as a step sequence.

## 2. The building blocks in TIA Portal

| Block | What it is | In this project |
|-------|-----------|-----------------|
| OB (organization block) | Called by the CPU itself. OB1 "Main" is the loop from section 1. | `Main` calls the simulation and the sequence |
| FB (function block) | Code with its own memory. Values survive from one loop to the next. | `TestSequence`, `PlantSim` |
| Instance DB | The memory of one FB call. | `TestSequence_DB`, `PlantSim_DB` |
| FC (function) | Code without memory. Same input, same output. | `Scale` |
| Global DB (data block) | Shared data that any block or the HMI can read. | `Recipe`, `Results`, `Hmi`, `SimCtrl` |
| UDT (PLC data type) | Your own structure, like a form with fields. | `typRecipe`, `typResult` |
| Tag table | Names for the I and Q addresses. | the I/O list |

Rule of thumb: use an FB when the code must remember something (a step, a
timer), and an FC for pure calculations.

## 3. Reading SCL

SCL (Structured Control Language, Siemens' version of IEC 61131-3
Structured Text) looks like Pascal. Three things to know:

- `#stepNo` with a hash is a variable of this block. `"DI_PartPresent"` in quotes
  is a global name, here a PLC tag from the tag table.
- `:=` assigns, `=` compares.
- `REGION ... END_REGION` only folds the code in the editor. It changes nothing.

Example from `TestSequence`, step 20:

```
20: // Clamp
    IF "DI_ClampClosed" THEN
        #stepNo := 30;
    ELSIF #tMs > #T_MOVE THEN
        #fault := 3;
        #stepNo := 900;
    END_IF;
```

In words: if the clamp sensor says closed, go to step 30. If more than 2 s
have passed in this step, raise fault F03 and go to the fault step.

## 4. The step sequence pattern

`TestSequence` has four parts, always in this order:

1. Timers, edges, analog values. Everything the rest needs.
2. Checks that run in many steps. E-stop, guard door, broken wire. They can
   jump to step 900 from anywhere.
3. The steps (`CASE #stepNo OF`). Each step only decides when to move on.
4. Outputs from the step. Each output is one line, for example
   `"DQ_TestPower" := #stepNo = 40 OR #stepNo = 50 ...`.

Part 4 is the important habit. In a test the power is on in steps 40 and 50
only; the one other case is the manual command in step 200. You can see both in
one line, and no jump to another step can leave the power on by mistake.

## 5. Timers and edges

- `TON_TIME` is an on-delay timer. While `IN` is true, `ET` (elapsed time)
  counts up. When `IN` goes false, it resets. The step timer uses
  `IN := #stepNo = #prevStep`, so it resets for one loop every time the step
  changes. All timeouts read its time.
- `R_TRIG` detects a rising edge: its `Q` is true for exactly one loop when the
  signal goes from 0 to 1. Without it, a Start button that is held down or
  stuck would start the next test as soon as a new part is in place.
- `TP_TIME` (in the simulation) makes a pulse of fixed length, like a part
  flying through a light barrier.

## 6. Analog values

The analog module gives a number from 0 to 27648. `Scale` turns it into volts,
amps or lux, with the calibration gain and offset from the HMI. A 4-20 mA
signal has a built-in wire check: 4 mA means "zero", so 0 mA can only mean a
broken wire. The module then reports 32767, and the program raises F07
instead of failing a good part. One case is different: on the current channel,
32767 while the power is on can also be a hard short, and the two cannot be
told apart. The program then plays safe: it switches the power off and marks
the part NOK SHORT. If the signal stays at 32767 with the power off, the wire
is broken and F07 follows, but the NOK record is kept.

## 7. Why the simulation block exists

There is no real station. `PlantSim` runs before `TestSequence` in every loop.
It looks at the outputs (is the clamp valve on?), waits the travel time, and
switches the matching sensor input. It also plays the LED: with power on it
writes the voltage, current and light values the real sensors would give.

The fault bits in `SimCtrl` change that behaviour: a stuck sensor, a shorted
LED, a broken wire. That is how the test plan proves every fault reaction.

On a real station `SimCtrl.enabled` is set to FALSE, and the same
`TestSequence` reads real sensors. Nothing else changes.

## 8. Traceability

Each test writes one `typResult` record into a ring buffer of 100 in DB
`Results`. *Ring buffer* means: after record 99 the next one goes to 0 again
and overwrites the oldest. Older results are gone, and so is everything after
a power cycle; a real station would also write each record to a file or a
database. Counters give the first pass yield: of all parts tested
for the first time, how many passed.

## 9. German terms

| German | English |
|--------|---------|
| Schrittkette | step sequence |
| i. O. / n. i. O. (in Ordnung / nicht in Ordnung) | OK / NOK |
| EOL-Prüfstand | end-of-line test station |
| Rückverfolgbarkeit | traceability |
| Verriegelung | interlock |
| Drahtbruchüberwachung | wire-break detection |
| Inbetriebnahme | commissioning |

## 10. Testing PLC logic without a PLC

`sim/lichttest_model.py` copies the SCL into Python, step by step and with the
same names. One call of `scan()` is one
PLC cycle: PlantSim, then TestSequence, with the timers, edges and 32-bit REAL
values behaving as on the S7. The tests then do in seconds what would take
hours in PLCSIM: every limit value, an E-stop in every step, 101 cycles for
the ring buffer, and 100,000 scans of random button presses and faults while
safety rules are checked after every scan (power only with the pins down, no
NOK part out without the reject box, and so on).

This found real faults in the SCL that reading had missed, for example a
verdict that was lost after an E-stop in step 70. Each fix went into the SCL,
the docs and the model together.

The CODESYS version closes part of the remaining gap: there the Structured Text
is compiled and runs in a PLC runtime, and `codesys/test_simulation.py` repeats
the main cases of the Python tests with the same expected values.

The limits: the model is a second copy of the logic, not the compiled code. A
typo in the SCL that the Python copy does not have stays hidden, and so does
anything that only the Siemens compiler or CPU decides: types, instruction
behaviour, timing of a real scan, what the analog module really reports. The
model also only knows the simulated plant. So the PLCSIM test plan still has
to be run, and the model is checked against PLCSIM once it can be.
