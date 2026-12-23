# Lichttest S7: I/O list

Version 0.1, December 2026

The addresses below follow the default layout of a CPU 1214C (14 digital
inputs, 10 digital outputs). The analog module addresses are set when the
hardware is configured in TIA Portal and may change then. The tag names
stay the same, and the program only uses the names.

"NC" means normally closed: the signal is 1 when everything is fine and drops
to 0 when the button is pressed or a wire breaks. Stop and E-stop are wired
this way so a broken wire stops the machine instead of hiding a fault.

## Digital inputs

| Address | Tag | Meaning when 1 | Note |
|---------|-----|----------------|------|
| I0.0 | DI_EStopOk | E-stop not pressed, safety relay OK | NC, from safety relay |
| I0.1 | DI_GuardClosed | Guard door closed | from safety relay |
| I0.2 | DI_BtnStart | Start pressed | |
| I0.3 | DI_BtnStopOk | Stop not pressed | NC |
| I0.4 | DI_BtnReset | Reset pressed | |
| I0.5 | DI_PartPresent | Module in fixture | |
| I0.6 | DI_ClampClosed | Clamp closed end position | |
| I0.7 | DI_ClampOpen | Clamp open end position | |
| I1.0 | DI_PinsDown | Contact pins down | |
| I1.1 | DI_PinsUp | Contact pins up | |
| I1.2 | DI_SupplyReady | Test supply ready | |
| I1.3 | DI_RejectSlot | Part passing reject box slot | light barrier |
| I1.4 | DI_ModeAuto | Key switch on Auto | 0 = Manual |
| I1.5 | - | spare | |

## Digital outputs

| Address | Tag | Does when 1 | Note |
|---------|-----|-------------|------|
| Q0.0 | DQ_ClampClose | Closes the clamp | spring return opens it |
| Q0.1 | DQ_PinsDown | Lowers the contact pins | spring return lifts them |
| Q0.2 | DQ_TestPower | Switches test supply to the module | |
| Q0.3 | DQ_LampGreen | Green lamp (OK) | |
| Q0.4 | DQ_LampRed | Red lamp (NOK or fault) | |
| Q0.5 | DQ_LampYellow | Yellow lamp (running / waiting for operator) | |
| Q0.6 | DQ_StartLamp | Light in Start button (ready) | |
| Q0.7 | DQ_RejectUnlock | Unlocks the reject box flap | |
| Q1.0 | DQ_Horn | Horn | |
| Q1.1 | - | spare | |

## Analog inputs (4-channel module)

Raw value range of a Siemens analog input: 0 to 27648 for the full signal.

| Address | Tag | Signal | Range | Engineering range |
|---------|-----|--------|-------|-------------------|
| IW96 | AI_Current | 4-20 mA | 0-27648 | 0-2 A (current transducer) |
| IW98 | AI_Light | 4-20 mA | 0-27648 | 0-2000 lx |
| IW100 | AI_Voltage | 0-10 V | 0-27648 | 0-30 V (voltage divider) |
| IW102 | - | spare | | |

The SM 1231 AI4 sets voltage or current for two channels at a time, so the two
4-20 mA signals share the first pair and the voltage is in the second.

Scaling: value = raw / 27648 × range × gain + offset (gain and offset from
the calibration page, spec section 9).

For 4-20 mA, a raw value below about -691 (3.6 mA) or above about 29376 (21 mA)
counts as a broken signal (fault F07). The exact limits are checked in the
module's manual during the TIA Portal step.

## Data types and system tags

Digital tags are Bool, analog tags are Int. The flashing lamps use the clock
memory bit `Clock_1Hz` (M0.5). It exists once the clock memory byte is switched
on in the CPU properties (address MB0).

## Count check

- Digital inputs: 13 used of 14, 1 spare.
- Digital outputs: 9 used of 10, 1 spare.
- Analog inputs: 3 used of 4, 1 spare.
