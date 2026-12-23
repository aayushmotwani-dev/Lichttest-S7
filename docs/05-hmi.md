# Lichttest S7: HMI screens

Version 0.1, December 2026

The planned screens for WinCC Unified. They follow ISA-101 (grey screens,
colour only for abnormal states) and read and write only the tags of DB `"Hmi"`,
DB `"SimCtrl"`, the PLC tags from `02-io-list.md` and a few values of
`"TestSequence_DB"`. Not built yet. The panel that exists
is the CODESYS one, see `codesys/README.md`.

Screen size 1280 × 800 (a 12" panel). This is a choice; the layout scales to a
PC runtime.

## 1. Frame

Every screen sits in the same frame. Only the work area changes.

| Area | Size | Content | Tags |
|------|------|---------|------|
| Header | 1280 × 60 | "Lichttest S7", mode text AUTO / MANUAL, step name, date and time, logged-in user | `DI_ModeAuto`, `Hmi.stepNo` |
| Alarm line | 1280 × 40 | Newest active fault or warning: code and text, red for a fault, yellow for a warning, grey "No alarm" | `Hmi.fault`, `Hmi.warning` |
| Work area | 1280 × 640 | The screen of the selected level | |
| Navigation | 1280 × 60 | Overview, Results, Diagnostics, Service (password), Alarms | |

The step name comes from a text list on `Hmi.stepNo`: 0 Home, 10 Ready,
20 Clamp, 30 Pins down, 40 Power on, 50 Measure, 60 Power off, 70 Pins up,
80 Unclamp, 90 Store, 100 OK remove part, 110 NOK reject part, 200 Manual,
900 Fault.

## 2. Screen levels

| Level | Screen | Who | Password |
|-------|--------|-----|----------|
| 1 | Overview | operator | no |
| 2 | Results | operator, shift lead | no (New shift: yes) |
| 3 | Diagnostics | maintenance | no, read only |
| 4 | Service: manual, calibration, simulation | maintenance | yes |

## 3. Overview (level 1)

```
+------------------------------------------------------------------------------+
| Lichttest S7     AUTO     Step 50 Measure          20.12.2026 14:32  operator|
+------------------------------------------------------------------------------+
| No alarm                                                                     |
+------------------------------------------------------------------------------+
|  ORDER                         | LAST RESULT                                 |
|  Variant  [ LM-12        v]    |  Serial   SN-000123       Variant  LM-12    |
|  Serial   [ SN-000124      ]   |  Verdict  [ NOK ]  Reason  U_LOW            |
|                                |                                             |
|  STATION                       |  U    10.80 V   |--[#|  ok band  |]------|  |
|  [x] 1 Part present            |  I    0.350 A   |------[|###ok###|]------|  |
|  [x] 1 Guard closed            |  E     1000 lx  |--------[|##ok####]-----|  |
|  [x] 1 Supply ready            |  Cycle time  2.7 s     Retest  no           |
|                                |                                             |
|  TOWER  ( ) green              |  SHIFT                                      |
|         (#) yellow "RUN"       |  Total 124   OK 118   NOK 6   FPY 95.2 %    |
|         ( ) red                |                                             |
+------------------------------------------------------------------------------+
| Overview | Results | Diagnostics | Service | Alarms                          |
+------------------------------------------------------------------------------+
```

| Element | Type | Tag | Rule |
|---------|------|-----|------|
| Variant | symbolic IO field, text list 1 LM-12, 2 LM-24 | `Hmi.variantNo` | writable only in step 10 (enable on `Hmi.stepNo` = 10) |
| Serial | IO field, string, 20 characters | `Hmi.serial` | stands in for the barcode scanner |
| Part present, guard, supply | square, filled = 1, plus the text 0 / 1 | `DI_PartPresent`, `DI_GuardClosed`, `DI_SupplyReady` | grey; no green |
| Signal tower | three circles with the word next to each | `DQ_LampGreen`, `DQ_LampYellow`, `DQ_LampRed` | the only green on any screen, because it is a picture of the real lamp |
| Last result | IO fields, output only | `Hmi.last.serial`, `.variantName`, `.u`, `.i`, `.lux`, `.cycleTime`, `.retest` | U with 2 decimals, I with 3, E with 0. When `.measured` = 0 the fields show "not measured" instead of 0 |
| Verdict | text field | `Hmi.last.isOk`, `Hmi.last.aborted` | "OK" on grey, "NOK" on red with the reason text, "ABORTED" on grey with "Part not tested: test again" |
| Reason | text list | `Hmi.last.reason` | 0 OK, 1 SHORT, 2 U_LOW, 3 U_HIGH, 4 I_LOW, 5 I_HIGH, 6 LUX_LOW |
| Limit bars | bar, with the OK band drawn as two lines | value and `TestSequence_DB.rcp` | grey bar, the value marker turns red outside the band |
| Shift counters | IO fields, output only | `Hmi.total`, `.okCount`, `.nokCount`, `.abortedCount`, `.fpy` | FPY with 1 decimal and "%". Aborted is shown apart from total |

The limit bars read the recipe of the running test from the instance DB, so
they match the verdict even if the variant was changed on the screen. That
needs the instance DB values to be visible to the HMI (on by default).

## 4. Results (level 2)

- The last record in full, as on the overview, plus the time stamp `Hmi.last.stamp`.
- Shift counters (total, OK, NOK, aborted) and FPY.
- Button "Start new shift": opens a confirm window ("Clear the counters of this
  shift?" Yes / No). Yes writes `Hmi.newShift` = 1. Needs the shift lead login.
- The ring buffer `"Results".buf` holds the last 100 records. The screen shows
  the last record only; the full history is the HMI log file (see section 9).

## 5. Diagnostics (level 3)

- Step number and step name, `Hmi.stepNo`.
- The digital inputs and outputs in the order of the I/O list, each as a
  square plus 0 / 1 and the tag name from `02-io-list.md`.
- Analog: raw value (`AI_Voltage`, `AI_Current`, `AI_Light`) next to the scaled
  value (`Hmi.uNow`, `.iNow`, `.luxNow`) with units.
- Active fault and warning codes as numbers and texts.

Read only. Nothing on this screen moves the machine.

## 6. Service (level 4, password)

### Manual

Shown only while `Hmi.stepNo` = 200 (key switch on Manual). The key switch is
the deliberate step, so the buttons act on a single press.

| Button | Writes | Shown as active when |
|--------|--------|----------------------|
| "Close clamp" / "Open clamp" | `Hmi.manClamp` 1 / 0 | `DI_ClampClosed` |
| "Lower pins" / "Raise pins" | `Hmi.manPins` 1 / 0 | `DI_PinsDown` |
| "Power on" / "Power off" | `Hmi.manPower` 1 / 0 | `DQ_TestPower` |

The PLC refuses a command whose interlock is missing and writes the bit back
to 0 (see `03-sequence.md`, Manual mode). The screen shows the reason under
the button, for example "Clamp not closed", from the same conditions.

### Calibration

| Channel | Gain | Offset | Shows |
|---------|------|--------|-------|
| Voltage | `Hmi.calGain[0]` | `Hmi.calOffset[0]` in V | raw, scaled |
| Current | `Hmi.calGain[1]` | `Hmi.calOffset[1]` in A | raw, scaled |
| Light | `Hmi.calGain[2]` | `Hmi.calOffset[2]` in lx | raw, scaled |

Gain fields are limited to 0.5-1.5 and offsets to ±10 % of the range. These
limits are a design choice: a gain outside them means a broken sensor, not a
calibration. The short-circuit check does not use the calibration at all.

### Simulation

Shown only when `SimCtrl.enabled` = 1, with a cyan banner "SIMULATION: inputs
come from PlantSim" in the header.

- Operator controls: E-stop, guard open, part in, put in reject box, start,
  stop, reset, key switch (`SimCtrl.estop`, `.guardOpen`, `.partIn`,
  `.putInReject`, `.start`, `.stop`, `.reset`, `.manual`).
- Fault injection: one switch per bit (`SimCtrl.fLedOpen` ... `.fRejectMissed`),
  labelled with the fault it causes, for example "LED short (gives F06)".

## 7. Alarms

Faults stop the station (red, alarm class "Alarm"). Warnings only inform
(yellow, class "Warning"). F11 is information only (cyan, class "Message"). Text = what the operator sees in the alarm line.

| Code | Class | Text | Cause | Action |
|------|-------|------|-------|--------|
| F01 | Alarm | E-stop pressed | E-stop button pressed or safety relay off | Clear the danger, release the E-stop, press Reset |
| F02 | Alarm | Guard door opened during test | Door opened in steps 20-80 | Close the door, press Reset. Before the verdict the part is tested again, after it the result is kept |
| F03 | Alarm | Clamp did not reach position | No "closed" within 2 s, no "open" within 2 s, or "closed" lost during the test | Check air pressure and the clamp sensor, press Reset |
| F04 | Alarm | Contact pins did not reach position | No "down" or "up" within 2 s, or "down" lost while powered | Check the pin unit and its sensors, press Reset |
| F05 | Warning | Test supply not ready | Supply "ready" contact off at Start | Switch on or reset the test supply, press Start again |
| F06 | Warning | Short circuit on the part | Current above 1.5 A, or current signal above 21 mA, while powered | None at the station. The part is NOK and goes into the reject box |
| F07 | Alarm | Current or light sensor signal broken | Light signal below 3.6 mA or above 21 mA, current below 3.6 mA, or current above 21 mA with the power off | Check the sensor wire and plug, press Reset. If F06 came first, the part is NOK SHORT and goes into the reject box; otherwise no verdict was made |
| F08 | Warning | No serial number | Start pressed with an empty serial | Scan or type the serial, press Start again |
| F09 | Warning | NOK part not in the reject box | 30 s in step 110 without the reject slot seeing the part | Put the part into the reject box. Reset silences the horn for another 30 s |
| F10 | Alarm | Part removed during test | "Part present" lost in steps 20-80 | Put the part back, press Reset. Before the verdict it is tested again, after it the result is kept |
| F11 | Message (cyan) | Part not tested: test again | Stop or the key switch ended the test before the verdict. An ABORTED record was stored | Test the part again. Shown until the next Start |

The alarm screen (navigation "Alarms") shows active alarms first, newest at
the top, with acknowledged and unacknowledged shown by text and icon, and the
history on a second tab.

## 8. Colour and text rules

- Background #DCDCDC, equipment in darker greys, text black or dark grey.
- Red only for a fault or a NOK verdict, yellow only for a warning, cyan only
  for the simulation banner and information. Normal running is grey and white.
- No state by colour alone: every coloured element also has a word or a code
  ("NOK", "F03", "AUTO", a filled square).
- Numbers with units and fixed decimals: V with 2, A with 3, lx with 0, s with 1,
  % with 1.
- Buttons say what they do ("Close clamp", "Start new shift").
- Tag names and fault codes on screen are the same as in the code and docs.

## 9. To check in the trial

These are planned but not confirmed against WinCC Unified yet:

- Alarms triggered by an Int code. Unified discrete alarms trigger on a bit.
  Either use analog alarms with the "equal" limit mode on `Hmi.fault` and
  `Hmi.warning`, or add a Word with one bit per code in the PLC.
- Writing each new record to a CSV file from a script on a change of
  `Hmi.total`.
- Showing a screen part only for one step (visibility bound to `Hmi.stepNo`).
