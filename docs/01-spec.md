# Lichttest S7: Specification

Version 0.1, December 2026

## 1. Purpose

Lichttest S7 is an end-of-line test station for LED modules. An operator puts
one module into the fixture, and the station clamps it, powers it up, measures
voltage, current and brightness, and decides OK or NOK (not OK). Every result
is stored with the serial number so a part can be traced later.

The program runs in the CODESYS simulation with an operator panel. The same
logic is written in SCL for a Siemens S7-1200 G2; it has not been compiled in
TIA Portal yet. A simulation block inside the PLC plays the role of the machine
and the LED module, so the whole station can be tested without hardware.

## 2. Parts under test

Two product variants. The operator picks the variant on the HMI.

| Variant | Supply | Current min | Current max | Brightness min |
|---------|--------|-------------|-------------|----------------|
| LM-12   | 12 V   | 0.30 A      | 0.40 A      | 800 lx         |
| LM-24   | 24 V   | 0.15 A      | 0.22 A      | 900 lx         |

Shared limits for both variants:

- Supply voltage at the module must be within ±5 % of nominal.
- Short circuit: current above 1.5 A at any time during the test → stop the
  test at once and switch the power off. This check uses the current without
  calibration, so a wrong gain or offset cannot hide a short. A current
  signal above the sensor range (21 mA) while powered counts as a short too.
- Settle time after power on: 500 ms before measuring.
- Each value is the mean of 10 samples, one every 50 ms.

The limits are stored as recipe data, so a new variant needs no code change.

## 3. Hardware (as it would be built)

- CPU 1214C G2 (DC/DC/DC).
- One analog input module, 4 channels, for voltage, current and brightness.
- Fixture with a pneumatic clamp and a pneumatic contact unit (spring-loaded
  pins). Both valves are single-acting with spring return: if power or air is
  lost, the clamp opens and the pins go up.
- Switchable test supply (relay output) with a "ready" contact.
- Light sensor above the module (4-20 mA).
- Guard door with a door switch.
- Reject box with a light barrier in its slot and a lockable flap.
- Signal tower (green, yellow, red) and a horn.
- Buttons: Start (lit), Stop, Reset. Key switch Auto / Manual. E-stop.

The E-stop and guard door are wired through a safety relay that cuts the
valve and test supply power. The PLC only reads the status contacts. Safety
does not depend on the PLC program.

## 4. Normal cycle (Auto mode)

1. Station ready: Start button light on, yellow lamp off.
2. Operator selects the variant (once per batch) and places a module.
   "Part present" sensor turns on.
3. Serial number is read (here: typed into the HMI, standing in for a
   barcode scanner).
4. Operator closes the guard door and presses Start.
5. Clamp closes, then contact pins go down. Each move has a 2 s timeout.
6. Test power on. Short-circuit check runs for the whole powered time.
7. After 500 ms, measure voltage, current, brightness (10 samples each).
8. Test power off. Pins up, clamp opens.
9. The result record is stored and the counters update.
10. Verdict:
    - OK: green lamp. Operator removes the part.
    - NOK: red lamp, reject flap unlocks. The operator must drop the part
      into the reject box. The light barrier confirms it, and it only counts
      once the part has left the fixture. Only then can the next cycle start.

Target cycle time: 12 s or less from Start to verdict.

## 5. Modes

- Auto: the cycle above.
- Manual (key switch): the operator can move clamp and pins and switch
  test power from the HMI, one at a time, for setup and fault finding. Test
  power in manual only with clamp closed, pins down and guard door closed.
  A short switches the test power off here too (F06), but there is no verdict
  and no record, because no test was started.

## 6. Faults and alarms

| Code | Fault | Reaction |
|------|-------|----------|
| F01 | E-stop pressed | Everything off, cycle aborted |
| F02 | Guard door opened during cycle | Test power off, cycle aborted |
| F03 | Clamp did not close / open in 2 s, or lost "closed" while the pins are on the part | Cycle aborted |
| F04 | Contact pins did not reach position in 2 s, or lost "down" while powered | Cycle aborted |
| F05 | Test supply not ready | Cycle does not start |
| F06 | Short circuit (current > 1.5 A, or current signal above 21 mA while powered) | Power off at once, part is NOK |
| F07 | Sensor signal broken: light below 3.6 mA or above 21 mA, or current below 3.6 mA, from clamping to the end of measuring; current above 21 mA while the power is off | Cycle aborted. Before power on: no verdict, no record. After a short: the NOK SHORT record is kept |
| F08 | No serial number | Cycle does not start |
| F09 | NOK part not put in reject box within 30 s | Horn, waits for reset |
| F10 | Part removed during cycle | Cycle aborted |
| F11 | Test stopped before the verdict (Stop or key switch) | Message "Part not tested: test again" until the next Start, ABORTED record |

Measurement results outside the limits are not faults. They make the part
NOK with a reason code: U_LOW, U_HIGH, I_LOW, I_HIGH, LUX_LOW, SHORT.
If more than one check fails, the record keeps the first one in this order:
SHORT, voltage, current, brightness. All measured values are still stored.

After F01-F04, F07 and F10 the station needs Reset, and the part is tested again.
If the fault comes after the verdict (end of step 60), the station homes,
stores the record if it is not stored yet, and goes back to the verdict step
instead, so a NOK part still has to pass the reject box.

A hard short and a broken current wire read the same while powered: the
signal is above 21 mA. The station treats both as a short, so the part is NOK
SHORT and the power goes off at once. After the power is off (steps 70 and 80)
it checks the current again. If the signal is still above 21 mA there was no
real current, so the wire is broken: F07. The NOK record is still stored after
Reset and the part still goes into the reject box. So a wire that breaks
during the measurement gives a NOK SHORT record plus F07. This is on purpose:
a part is never passed, and never tested again and again, on a reading the
station cannot trust.

## 7. Traceability and counters

Each started cycle writes one record, unless a fault ends it before the
verdict:

- serial number, variant, date and time
- measured voltage, current, brightness, and whether they were measured
- verdict (OK, NOK or ABORTED) and reason code
- cycle time

A test stopped before the verdict (Stop or key switch) gets the verdict
ABORTED, so the history shows that the serial was in the station but not
tested. The record holds the cycle time so far. Voltage, current and
brightness are stored only if the measurement had finished; otherwise they
are 0 and marked as not measured. An ABORTED record never counts as OK.

The PLC keeps the last 100 records in a ring buffer. Counters per shift: total, OK, NOK, aborted, first pass
yield (FPY). Total, OK, NOK and FPY count OK and NOK records only.
A serial number that already has an OK or NOK record is flagged as a retest.
FPY counts only first tests, so a serial with only ABORTED records counts as
a first test when it is tested. The check looks at the last 100 records only,
and ABORTED records take buffer places too: a serial whose verdict is more
than 100 records back counts as a first test again. A record stored after a
fault has cycle time 0, because the cycle was interrupted.

Limit of this version: the data blocks are not retentive. A power cycle clears
the records, the counters and the calibration. It also clears a NOK verdict
that waits for the reject box, so after a power failure the operator has to
treat the part in the fixture as untested. A real station would keep these
values in retentive memory and send each record to a file or a database.

## 8. Fault injection (for testing)

The simulation block can be told to misbehave, from a separate HMI page:

- LED open (no current), LED short (1.8 A), hard LED short (3 A, above the
  sensor range), dim LED (low brightness)
- LED current too high (but below the short-circuit level)
- supply voltage too low or too high
- broken current or light sensor wire
- clamp or pin sensor stuck
- test supply not ready
- part never reaches the reject box

The same page has simulated operator controls: E-stop, guard door, part in or
out, serial number. Every fault in section 6 and every NOK reason must be
reachable with these controls or the list above. The test plan uses both.

## 9. Calibration

Each analog channel has an offset and a gain. The WinCC screens are meant to put
them behind a password; the CODESYS panel does not show them.
Defaults are offset 0 and gain 1.

## 10. Out of scope

Real hardware wiring, safety PLC (F-CPU), barcode scanner driver, MES link,
OPC UA.
