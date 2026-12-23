# Lichttest S7: Test plan

Version 0.1, December 2026

Runs in PLCSIM with `"SimCtrl".enabled = TRUE`. All inputs come from the
simulation block. You press buttons and set faults by writing the `"SimCtrl"`
values (on the HMI test page or in a watch table).

"Normal start" below means: no fault bit set, `manual` = 0, variant chosen,
`partIn` = 1, a serial number typed into `"Hmi".serial`, then `start` 1 and
back to 0.

Write the result in the last column (pass / fail, and what happened).

The Python model in `sim/` runs groups A-E and more without TIA Portal
(`python -m unittest discover sim`). It tests a copy of the logic, not the
compiled blocks, so this table still has to be worked through in PLCSIM.

## A. Normal cycles

| No. | Setup | Action | Expected | Result |
|-----|-------|--------|----------|--------|
| A1 | After download | Wait 1 s | Step 0 → 10, Start lamp on | |
| A2 | Variant 1 (LM-12) | Normal start | Steps 20...90 → 100. Green lamp. Record: OK, reason 0, U ≈ 12.0 V, I ≈ 0.35 A, E ≈ 1000 lx, cycle time ≈ 2.6 s | |
| A3 | After A2 | `partIn` = 0 | Step 10, serial cleared | |
| A4 | Variant 2 (LM-24) | Normal start | OK, U ≈ 24.0 V, I ≈ 0.185 A, E ≈ 1125 lx | |
| A5 | Same serial as A2 | Normal start | OK, record marked retest. FPY unchanged | |
| A6 | Any | Start without serial | Warning F08, stays in step 10 | |
| A7 | `fSupplyOff` = 1 | Normal start | Warning F05, stays in step 10 | |
| A8 | Guard open or `partIn` = 0 | Start | Nothing happens, step 10 | |
| A9 | During a test | Change the variant on the HMI | Running test unaffected, verdict uses the old variant | |
| A10 | Step 10 | `stop` = 1 and Start together | Nothing moves, stays in step 10 | |

## B. NOK parts

Each: normal start with the fault bit set, then `putInReject` 1 and back to 0.

| No. | Fault bit | Expected reason | Also check | Result |
|-----|-----------|-----------------|------------|--------|
| B1 | `fLedShort` | 1 SHORT | Power off at once in step 40 (no 500 ms wait), warning F06 | |
| B2 | `fVoltLow` | 2 U_LOW | U ≈ 10.8 V (LM-12) | |
| B3 | `fVoltHigh` | 3 U_HIGH | U ≈ 13.2 V | |
| B4 | `fLedOpen` | 4 I_LOW | I = 0, E = 0 | |
| B5 | `fCurrentHigh` | 5 I_HIGH | I ≈ 0.46 A | |
| B6 | `fLedDim` | 6 LUX_LOW | E ≈ 480 lx | |
| B7 | `fVoltLow` + `fLedDim` | 2 U_LOW | first failing check wins | |
| B8 | any NOK | - | Red lamp, flap unlocked, yellow flashing. Step 110 until the part is in the box, then step 10 | |
| B9 | any NOK, `fRejectMissed` | - | `putInReject`: part leaves the fixture but the slot does not see it. After 30 s warning F09 and horn. Reset: horn off, 30 s again. Clear `fRejectMissed`, `partIn` 1 then `putInReject` again → step 10 | |
| B10 | `fLedHardShort` (3 A, module reads 32767) | 1 SHORT | Power off at once in step 40, warning F06, no F07 | |
| B11 | any NOK | - | Light barrier interrupted while the part is still in the fixture, then the part taken out: stays in step 110 | |

## C. Faults

| No. | Setup | Action | Expected | Result |
|-----|-------|--------|----------|--------|
| C1 | Any step | `estop` = 1 | F01, step 900, all outputs off, red flashing | |
| C2 | After C1 | Reset while `estop` = 1 | Stays in 900 | |
| C3 | After C1 | `estop` = 0, Reset | Step 0 → 10 | |
| C4 | During test | `guardOpen` = 1 | F02, power off, step 900 | |
| C5 | `fClampStuck` | Normal start | F03 after 2 s in step 20 | |
| C6 | `fPinsStuck` | Normal start | F04 after 2 s in step 30 | |
| C7 | `fCurrentWire` | Normal start | F07 in step 20, power never on, no verdict, no record | |
| C8 | `fLightWire` | Normal start | F07 in step 20 | |
| C9 | During steps 20-80 | `partIn` = 0 | F10, step 900 | |
| C10 | After any fault | Reset, normal start | Same serial tested again, record written once | |
| C11 | NOK part in step 110 | `estop` = 1, then 0, Reset | Back to step 110, part must still go into the reject box | |
| C12 | During test | `guardOpen` = 1 and Reset in the same moment | F02 shows, station stays in 900 until a later Reset | |
| C13 | F09 horn on in step 110 | `estop` = 1 | Horn off in step 900 | |
| C14 | `fVoltLow`, step 70 (after the verdict) | `estop` = 1, then 0, Reset | Steps 0, 90, 110: record U_LOW written once, part must go into the reject box | |
| C15 | Normal start, in step 40 | `fClampStuck` = 1 | F03 at once, power off, step 900 | |
| C16 | Normal start, in step 50 | `fCurrentWire` = 1 | Power off at once, NOK SHORT. F07 in step 70. Reset: steps 0, 90, 110, one record SHORT, part into the reject box | |
| C17 | Normal start, in step 30 | `fCurrentWire` = 1 | F07 at once, power never on, no record. Clear the bit, Reset: tested again, OK | |

## D. Stop and modes

| No. | Setup | Action | Expected | Result |
|-----|-------|--------|----------|--------|
| D1 | During step 50 | `stop` = 1 | Steps 60, 70, 80, 90, 0 in that order (power off, pins up, clamp open). One ABORTED record: values 0 and not measured, cycle time so far. Aborted counter 1, total and FPY unchanged, F11 shown | |
| D2 | In step 110 | `stop` = 1 | Stays in 110 until the part is in the box | |
| D3 | In step 10 | `manual` = 1 | Step 200 | |
| D4 | Step 200 | `manPins` = 1 with clamp open | Pins stay up, command cleared | |
| D5 | Step 200 | Clamp, then pins, then power | Power on only with clamp closed, pins down, guard closed | |
| D6 | D5, power on | `guardOpen` = 1 | Power off, `manPower` cleared | |
| D7 | Step 200, pins down | `manClamp` = 0 | Clamp stays closed until the pins are up | |
| D8 | Step 200, pins up | `manual` = 0 | Step 0 → 10, all manual commands cleared | |
| D9 | Step 200, pins down | `manual` = 0 | Steps 70, 80, 0: pins up before the clamp opens | |
| D10 | `fLedShort`, normal start | `stop` = 1 right after the short | Stop ignored, part ends NOK SHORT | |
| D11 | Step 70 (verdict made) | `stop` = 1 | Stop ignored until the part is out, record written | |
| D12 | During step 60 (measured) | `stop` = 1 | ABORTED record with the measured values, marked measured | |
| D13 | D1, then `guardOpen` = 1 in step 70 | Reset | F02, no record, aborted counter 0. Then Manual, pins down, back to Auto: still no record | |
| D14 | D6 with test power on, then `fLedShort` = 1 | - | Test power off, `manPower` = 0, warning F06, still step 200, no record | |

## E. Data

| No. | Action | Expected | Result |
|-----|--------|----------|--------|
| E1 | 101 normal cycles (watch table or a loop on the HMI) | `stored` = 100, `nextIdx` wraps to 1, oldest record overwritten | |
| E2 | `newShift` = 1 | Counters 0, FPY 0, `newShift` back to 0 | |
| E3 | Calibration gain 1.1 on voltage | U shown ≈ 13.2 V for LM-12, part NOK U_HIGH | |
| E4 | Calibration gain 0 on current, `fLedShort`, normal start | NOK SHORT, power off at once (the short check ignores calibration) | |
| E5 | Serial with an ABORTED record only | Normal start, then the same serial again | First run OK, not a retest, FPY counts it. Second run is a retest. F11 cleared by the first Start | |

The expected cycle time in A2 comes from the simulation: clamp 0.4 s, pins
0.3 s, settle 0.5 s, measure 0.5 s, discharge 0.2 s, pins up 0.3 s, unclamp
0.4 s ≈ 2.6 s, plus a few PLC cycles per step change.
