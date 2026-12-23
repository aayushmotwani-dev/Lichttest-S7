PROGRAM PanelText
// Display texts for the native operator panel (OperatorPanel, built from
// panel.py). It only reads PLC_PRG and writes nothing back, so the station
// logic does not depend on it. MainTask calls it after PLC_PRG.
// Step names and fault texts as in docs/03-sequence.md and docs/05-hmi.md.
VAR
    stepText : STRING(60);      // 'Step 100 OK, remove the module'
    faultText : STRING(80);     // 'F01 E-stop pressed' or 'No fault'
    warnText : STRING(80);      // 'F08 No serial number', 'Info: F11 ...' or 'No warning'
    nextText : STRING(120);     // what the operator does next
    verdictText : STRING(60);   // verdict of the last record, with the reason
    partText : STRING(12);      // state words of the switches
    guardText : STRING(12);
    estopText : STRING(12);
    dimText : STRING(12);
    clampText : STRING(12);
    hideFault : BOOL;           // red fault line hidden while there is no fault
    hideWarn : BOOL;            // yellow line hidden unless a warning (F05, F06, F08, F09) is active
    hideValues : BOOL;          // 'not measured' hidden while the last record has U, I and lux
END_VAR
VAR_TEMP
    fault : INT;
    warning : INT;
    txt : STRING(120);
END_VAR

// Implementation
fault := PLC_PRG.Hmi.fault;
warning := PLC_PRG.Hmi.warning;

CASE PLC_PRG.Hmi.stepNo OF
    0: txt := 'Home';
    10: txt := 'Ready';
    20: txt := 'Clamp';
    30: txt := 'Pins down';
    40: txt := 'Power on';
    50: txt := 'Measure';
    60: txt := 'Power off';
    70: txt := 'Pins up';
    80: txt := 'Unclamp';
    90: txt := 'Store result';
    100: txt := 'OK, remove the module';
    110: txt := 'NOK, put the module in the reject box';
    200: txt := 'Manual';
    900: txt := 'Fault';
ELSE
    txt := '';
END_CASE;
stepText := CONCAT(CONCAT(CONCAT('Step ', INT_TO_STRING(PLC_PRG.Hmi.stepNo)), ' '), txt);

CASE fault OF
    0: faultText := 'No fault';
    1: faultText := 'F01 E-stop pressed';
    2: faultText := 'F02 Guard door opened during test';
    3: faultText := 'F03 Clamp did not reach position';
    4: faultText := 'F04 Contact pins did not reach position';
    7: faultText := 'F07 Current or light sensor signal broken';
    10: faultText := 'F10 Part removed during test';
ELSE
    faultText := CONCAT('Fault code ', INT_TO_STRING(fault));
END_CASE;

CASE warning OF
    0: warnText := 'No warning';
    5: warnText := 'F05 Test supply not ready';
    6: warnText := 'F06 Short circuit on the part';
    8: warnText := 'F08 No serial number';
    9: warnText := 'F09 NOK part not in the reject box';
    11: warnText := 'Info: F11 Part not tested: test again';
ELSE
    warnText := CONCAT('Warning code ', INT_TO_STRING(warning));
END_CASE;
hideFault := fault = 0;
hideWarn := warning = 0 OR warning = 11;

// What to do next: the fault first, then the step.
IF fault <> 0 THEN
    CASE fault OF
        1: IF PLC_PRG.SimCtrl.estop THEN
               nextText := 'Release the E-stop, then press Reset.';
           ELSE
               nextText := 'E-stop released. Press Reset.';
           END_IF;
        2: IF PLC_PRG.SimCtrl.guardOpen THEN
               nextText := 'Close the guard, then press Reset.';
           ELSE
               nextText := 'Guard closed. Press Reset.';
           END_IF;
        3: nextText := 'Check the clamp and its sensor (Clamp stuck off), then press Reset.';
        4: nextText := 'Check the contact pins and their sensors, then press Reset.';
        7: nextText := 'Check the sensor wire and plug, then press Reset.';
        10: nextText := 'Put the module back, then press Reset.';
    ELSE
        nextText := 'Remove the cause, then press Reset.';
    END_CASE;
    // After the verdict (afterHome 90, 100 or 110) the result stands.
    IF PLC_PRG.afterHome <> 10 THEN
        nextText := CONCAT(nextText, ' The result is kept.');
    END_IF;
ELSE
    CASE PLC_PRG.Hmi.stepNo OF
        0:
            nextText := 'Wait: the station moves to its home position.';
        10:
            txt := '';
            IF NOT PLC_PRG.DI_PartPresent THEN
                txt := CONCAT(txt, 'Put a module in. ');
            END_IF;
            IF NOT PLC_PRG.DI_GuardClosed THEN
                txt := CONCAT(txt, 'Close the guard. ');
            END_IF;
            IF LEN(PLC_PRG.Hmi.serial) = 0 THEN
                txt := CONCAT(txt, 'Type a serial number. ');
            END_IF;
            IF NOT PLC_PRG.DI_SupplyReady THEN
                txt := CONCAT(txt, 'Switch the test supply on. ');
            END_IF;
            IF NOT PLC_PRG.DI_BtnStopOk THEN
                txt := CONCAT(txt, 'Release Stop. ');
            END_IF;
            nextText := CONCAT(txt, 'Press Start.');
        20, 30, 40, 50, 60, 70, 80, 90:
            nextText := 'Wait: test running. Keep the guard closed.';
        100:
            nextText := 'Remove the module (Module in fixture: NO).';
        110:
            IF warning = 9 THEN
                nextText := 'Put the module into the reject box now. Reset silences the horn.';
            ELSE
                nextText := 'Press Put module in reject box.';
            END_IF;
        200:
            nextText := 'Key switch is on Manual. Turn it to Auto to test.';
    ELSE
        nextText := 'Press Reset.';
    END_CASE;
END_IF;

// Last result: kept until the next record, unlike the live values.
IF PLC_PRG.Results.stored = 0 THEN
    verdictText := 'No test yet';
ELSIF PLC_PRG.Hmi.last.aborted THEN
    verdictText := 'ABORTED, not tested: test again';
ELSIF PLC_PRG.Hmi.last.isOk THEN
    verdictText := 'OK';
ELSE
    CASE PLC_PRG.Hmi.last.reason OF
        1: txt := 'SHORT (short circuit)';
        2: txt := 'U_LOW (voltage too low)';
        3: txt := 'U_HIGH (voltage too high)';
        4: txt := 'I_LOW (current too low)';
        5: txt := 'I_HIGH (current too high)';
        6: txt := 'LUX_LOW (light too low)';
    ELSE
        txt := INT_TO_STRING(PLC_PRG.Hmi.last.reason);
    END_CASE;
    verdictText := CONCAT('NOK, reason ', txt);
END_IF;
IF PLC_PRG.Hmi.last.retest AND NOT PLC_PRG.Hmi.last.aborted THEN
    verdictText := CONCAT(verdictText, ', retest');
END_IF;
hideValues := PLC_PRG.Hmi.last.measured;

partText := SEL(PLC_PRG.SimCtrl.partIn, 'NO', 'YES');
guardText := SEL(PLC_PRG.SimCtrl.guardOpen, 'CLOSED', 'OPEN');
estopText := SEL(PLC_PRG.SimCtrl.estop, 'released', 'PRESSED');
dimText := SEL(PLC_PRG.SimCtrl.fLedDim, 'off', 'ON');
clampText := SEL(PLC_PRG.SimCtrl.fClampStuck, 'off', 'ON');
