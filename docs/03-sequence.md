# Lichttest S7: Step sequence

Version 0.1, December 2026

The station program is one step sequence (in German: Schrittkette). The
variable `stepNo` holds the current step. Each step does one thing and waits
for one condition to move on. Step numbers go up in tens so a step can be
added later without renumbering.

The outputs are not switched inside the steps. A separate part at the end of
the block decides every output from the current step. So you can read off what
the machine does in each step from one table, and an output can never be
forgotten "on" when a step is left early.

## Steps

| Step | Name | Outputs on | Next step when | Timeout / fault |
|------|------|-----------|----------------|-----------------|
| 0 | Home | none | clamp open and pins up → 10, or to 90 / 100 / 110 if a verdict waits | 2 s → F03 or F04 |
| 10 | Ready | Start lamp | Start pressed and all start conditions true → 20 | see "Start conditions" |
| 20 | Clamp | Clamp, yellow | clamp closed → 30 | 2 s → F03 |
| 30 | Pins down | Clamp, pins, yellow | pins down → 40 | 2 s → F04 |
| 40 | Power on, settle | Clamp, pins, power, yellow | 500 ms passed → 50 | |
| 50 | Measure | Clamp, pins, power, yellow | 10 samples taken (one per 50 ms) → 60 | |
| 60 | Power off | Clamp, pins, yellow | 200 ms passed, verdict made → 70 | |
| 70 | Pins up | Clamp, yellow | pins up → 80 | 2 s → F04 |
| 80 | Unclamp | yellow | clamp open → 90 (after leaving manual mode: → 0) | 2 s → F03 |
| 90 | Store result | yellow | record written → 100 (OK), 110 (NOK) or 0 (ABORTED) | |
| 100 | OK, remove part | green | part removed → 10 | |
| 110 | NOK, reject part | red, reject flap unlocked, yellow flashing | part out of the fixture, then seen in the reject slot → 10 | 30 s → warning F09, horn until Reset, then 30 s again |
| 200 | Manual | as commanded on the HMI | key switch back to Auto → 0 (pins down: via 70 and 80) | |
| 900 | Fault | red flashing | Reset pressed and E-stop released → 0 | |

The 200 ms wait in step 60 lets the current die down before the pins lift,
so the pins do not spark.

## Messages that do not stop the station

F05, F06, F08, F09 and F11 are warnings. They show on the HMI but do not lead
to step 900. They are cleared when the next test starts, and F09 also when the
part is in the reject box or Reset is pressed. Reset after a fault clears them
as well.

## Start conditions (step 10)

All must be true when Start is pressed:

- Key switch on Auto
- Stop not pressed
- Part present
- Guard door closed
- Test supply ready (else warning F05, stay in step 10)
- Serial number entered (else warning F08, stay in step 10)
- Variant 1 or 2 selected

When the cycle starts, the serial number and the recipe of the selected
variant are copied into the block. Changing them on the HMI during a cycle
has no effect on the running test.

## Checks that run in many steps

These are checked before the step logic on every PLC cycle:

| Check | Active in steps | Result |
|-------|-----------------|--------|
| E-stop pressed | all except 900 | F01 → step 900 |
| Guard door open | 20-80 | F02 → step 900 |
| Part missing | 20-80, not after Stop or the key switch | F10 → step 900 |
| Clamp closed signal lost | 30-60 | F03 → step 900 |
| Pins down signal lost | 40-50 | F04 → step 900 |
| Light signal broken, or current below 3.6 mA | 20-50 | F07 → step 900 |
| Current signal above 21 mA, power off | 20-30, 70-80 | F07 → step 900 (in 70-80 the verdict is stored after Reset) |
| Current above 1.5 A without calibration, or signal above 21 mA | 40-50 | F06, reason SHORT → step 60 (power off in the same PLC cycle) |
| Key switch moved to Manual | 0, 10 | → step 200 |
| Key switch moved to Manual | 20-80 | test aborted, see below |
| Stop pressed | 20-80 | test aborted, see below |

An aborted test gets the verdict ABORTED, not OK or NOK. The fixture is
emptied in order: power off (step 60), pins up (70), clamp open (80), then
step 90 writes the ABORTED record, sets F11 "Part not tested: test again"
and goes to step 0. The record does not count in total, OK, NOK or FPY, only
in the aborted counter. A fault on the way out ends the cycle without a
record. Leaving manual mode uses the same path (70, 80) but writes no record,
because no test was started. Once a short has been found, Stop no longer
aborts: the part must get its NOK. A fault before the end of step 60, such as
an E-stop in the 200 ms after the power went off, still ends the test without
a record. The part is then tested again and the short shows again.

From the verdict at the end of step 60 on, Stop and the key switch wait
until the part is out. The next test cannot start until a NOK part has gone
through the reject slot. One exception: the program keeps no values over a
power cycle, so a waiting NOK is forgotten then (spec, section 7).

Step 900 switches every actuator off. The valves spring back, so the clamp
opens and the pins lift without the PLC. After Reset the station goes to
step 0 and checks that it is home before it is ready again. If the fault came
before the verdict, the part is tested again with the same serial number. If
it came in steps 70-90, after the verdict but before the record, step 0 goes to
step 90 once the fixture is home, stores the record and goes on to 100 or 110.
If it came in step 100 or 110, the station goes back to that step, so a NOK
part still has to go into the reject box.

A Reset in the same PLC cycle as the fault is ignored, so every fault shows on
the HMI at least once. The horn is off in step 900.

## Verdict (end of step 60)

Mean values U, I and E (brightness) are compared with the recipe of the
running variant, in this order. The samples are summed as LReal, so ten equal
samples give exactly that value as the mean, and a value on a limit passes. The first failing check sets the reason:

1. SHORT already set → NOK
2. U below nominal - 5 % → U_LOW, above nominal + 5 % → U_HIGH
3. I below I min → I_LOW, above I max → I_HIGH
4. E below E min → LUX_LOW
5. none failed → OK

## Manual mode (step 200)

The HMI has three toggle buttons. Each has an interlock:

| Command | Allowed only if |
|---------|-----------------|
| Clamp close | - |
| Pins down | clamp closed |
| Test power | clamp closed, pins down, guard closed |

If an interlock drops (for example the clamp opens), the commands that
depend on it are switched off too. In this mode the clamp also stays closed
while the pins are commanded down or not up, so it does not open on a part with
the pins still on it. After a fault (step 900) both valves drop at once.

A current above 1.5 A switches the test power off within the same PLC cycle and
shows F06, as in the automatic test. There is no verdict and no record.
Outside manual mode all three commands are cleared, so none is left set
after a fault or a mode change.

## Timers used

One step timer restarts at every step change, and the timeouts, the settle
time and the sample times are read from it. When one of the checks jumps to
another step, the time for the new step starts at 0 in that same cycle. A second timer runs from step 20
to step 90 and gives the cycle time stored in the record.
