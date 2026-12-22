PROGRAM PLC_PRG
VAR
    initialized : BOOL;
    Clock_1Hz : BOOL;
Recipe : ST_Recipe;
Results : ST_Results;
Hmi : ST_Hmi;
SimCtrl : ST_SimCtrl;
    AI_Current : INT;
    AI_Light : INT;
    AI_Voltage : INT;
    DI_BtnReset : BOOL;
    DI_BtnStart : BOOL;
    DI_BtnStopOk : BOOL;
    DI_ClampClosed : BOOL;
    DI_ClampOpen : BOOL;
    DI_EStopOk : BOOL;
    DI_GuardClosed : BOOL;
    DI_ModeAuto : BOOL;
    DI_PartPresent : BOOL;
    DI_PinsDown : BOOL;
    DI_PinsUp : BOOL;
    DI_RejectSlot : BOOL;
    DI_SupplyReady : BOOL;
    DQ_ClampClose : BOOL;
    DQ_Horn : BOOL;
    DQ_LampGreen : BOOL;
    DQ_LampRed : BOOL;
    DQ_LampYellow : BOOL;
    DQ_PinsDown : BOOL;
    DQ_RejectUnlock : BOOL;
    DQ_StartLamp : BOOL;
    DQ_TestPower : BOOL;
END_VAR
VAR
      tClampOn : TON;      // clamp travel time, closing
      tClampOff : TON;     // clamp travel time, opening
      tPinsOn : TON;
      tPinsOff : TON;
      rPut : R_TRIG;
      tSlot : TP;          // pulse of the reject slot light barrier
   END_VAR

   VAR_TEMP
      plant_u : Real;
      plant_i : Real;
      plant_lux : Real;
      rawI : Real;
   END_VAR

   VAR CONSTANT
      T_CLAMP : Time := T#400MS;
      T_PINS : Time := T#300MS;
      I_SHORT : Real := 1.8;
      I_HARD_SHORT : Real := 3.0;
   END_VAR
VAR
      stepNo : Int;
      prevStep : Int := -1;
      tStep : TON;         // time in the current step
      tCycle : TON;        // runs from step 20 to step 90
      rStart : R_TRIG;
      rReset : R_TRIG;
      rSlot : R_TRIG;
      rcp : typRecipe;        // recipe of the selected variant, frozen during a test
      serial : STRING(20);      // serial copied at start
      nSamples : Int;
      sumU : LReal;             // LReal, so 10 equal samples average to exactly that value
      sumI : LReal;
      sumLux : LReal;
      u : Real;                 // mean values of the running test
      i : Real;
      lux : Real;
      reason : Int;
      isOk : Bool;
      fault : Int;
      warning : Int;
      rejectSeen : Bool;
      aborted : Bool;           // test stopped, leave the fixture without a verdict
      abortRec : Bool;          // a started test was stopped: write an ABORTED record
      measured : Bool;          // u, i, lux hold measured values
      afterHome : Int := 10;    // where step 0 goes: 10, or back to 100/110 when a verdict waits
   END_VAR

   VAR_TEMP
      tMs : DInt;               // ms in the current step
      stepIn : Int;             // step at the start of this scan
      uNow : Real;
      iNow : Real;
      luxNow : Real;
      iShort : Real;            // current without calibration, for the short check
      k : Int;
      retest : Bool;
      now : TIME;
      
   END_VAR

   VAR CONSTANT
      T_MOVE : DInt := 2000;
      T_SETTLE : DInt := 500;
      T_SAMPLE : DInt := 50;
      N_SAMPLES : Int := 10;
      T_DISCHARGE : DInt := 200;
      T_REJECT : DInt := 30000;
      SHORT_LIMIT : Real := 1.5;
      RAW_MIN : Int := -691;    // 3.6 mA
      RAW_MAX : Int := 29376;   // 21 mA
      U_RANGE : Real := 30.0;
      I_RANGE : Real := 2.0;
      LUX_RANGE : Real := 2000.0;
   END_VAR

// Implementation
// Isolated simulation. No hardware addresses.
IF NOT initialized THEN
    Recipe.v[1].name := 'LM-12';
    Recipe.v[1].uNom := 12.0;
    Recipe.v[1].iMin := 0.30;
    Recipe.v[1].iMax := 0.40;
    Recipe.v[1].luxMin := 800.0;
    Recipe.v[2].name := 'LM-24';
    Recipe.v[2].uNom := 24.0;
    Recipe.v[2].iMin := 0.15;
    Recipe.v[2].iMax := 0.22;
    Recipe.v[2].luxMin := 900.0;
    Hmi.variantNo := 1;
    Hmi.calGain[0] := 1.0;
    Hmi.calGain[1] := 1.0;
    Hmi.calGain[2] := 1.0;
    SimCtrl.enabled := TRUE;
    SimCtrl.partIn := TRUE;
    Hmi.serial := 'DEMO-001';
    initialized := TRUE;
END_IF;
Clock_1Hz := TIME_TO_UDINT(TIME()) MOD 1000 < 500;
IF SimCtrl.enabled THEN
// ponytail: the program writes the input image here. That is fine in PLCSIM
	// and on a CPU with no input modules, but SimCtrl.enabled must be FALSE on
	// a real station, or the simulation would hide the real sensors.

	// Fixture
	    tClampOn(IN := DQ_ClampClose, PT := T_CLAMP);
	    tClampOff(IN := NOT DQ_ClampClose, PT := T_CLAMP);
	    tPinsOn(IN := DQ_PinsDown, PT := T_PINS);
	    tPinsOff(IN := NOT DQ_PinsDown, PT := T_PINS);

	    DI_ClampClosed := tClampOn.Q AND NOT SimCtrl.fClampStuck;
	    DI_ClampOpen := tClampOff.Q;
	    DI_PinsDown := tPinsOn.Q AND NOT SimCtrl.fPinsStuck;
	    DI_PinsUp := tPinsOff.Q;


	// Operator
	    DI_EStopOk := NOT SimCtrl.estop;
	    DI_GuardClosed := NOT SimCtrl.guardOpen;
	    DI_BtnStart := SimCtrl.start;
	    DI_BtnStopOk := NOT SimCtrl.stop;
	    DI_BtnReset := SimCtrl.reset;
	    DI_ModeAuto := NOT SimCtrl.manual;
	    DI_SupplyReady := NOT SimCtrl.fSupplyOff;

	    // Taking the part out for the reject box empties the fixture. The light
	    // barrier sees it unless the fault reject missed is set.
	    rPut(CLK := SimCtrl.putInReject);
	    IF rPut.Q THEN
	        SimCtrl.partIn := FALSE;
	    END_IF;
	    tSlot(IN := rPut.Q AND NOT SimCtrl.fRejectMissed, PT := T#200MS);
	    DI_RejectSlot := tSlot.Q;
	    DI_PartPresent := SimCtrl.partIn;


	// LED module
	    // The part matches the recipe the sequence uses, so changing the
	    // variant on the HMI during a test does not change the part.
	    // Powered only when the supply is on and the pins really touch the part.
	    IF DQ_TestPower AND tPinsOn.Q AND SimCtrl.partIn THEN
	        plant_u := rcp.uNom;
	        IF SimCtrl.fVoltLow THEN
	            plant_u := plant_u * 0.9;
	        ELSIF SimCtrl.fVoltHigh THEN
	            plant_u := plant_u * 1.1;
	        END_IF;
	        plant_i := (rcp.iMin + rcp.iMax) / 2.0;
	        plant_lux := rcp.luxMin * 1.25;
	        IF SimCtrl.fLedOpen THEN
	            plant_i := 0.0;
	            plant_lux := 0.0;
	        ELSIF SimCtrl.fLedHardShort THEN
	            plant_i := I_HARD_SHORT;
	            plant_lux := 0.0;
	        ELSIF SimCtrl.fLedShort THEN
	            plant_i := I_SHORT;
	            plant_lux := 0.0;
	        ELSIF SimCtrl.fCurrentHigh THEN
	            plant_i := rcp.iMax * 1.15;
	        END_IF;
	        IF SimCtrl.fLedDim THEN
	            plant_lux := rcp.luxMin * 0.6;
	        END_IF;
	    ELSE
	        plant_u := 0.0;
	        plant_i := 0.0;
	        plant_lux := 0.0;
	    END_IF;

	    // Back to raw values: 0..27648 is 0 V..30 V, 4..20 mA is 0..2 A and 0..2000 lx.
	    AI_Voltage := REAL_TO_INT(plant_u / 30.0 * 27648.0);
	    // Above 32511 (about 23.5 mA) the module reports overflow, 32767.
	    rawI := plant_i / 2.0 * 27648.0;
	    IF rawI > 32511.0 THEN
	        AI_Current := 32767;
	    ELSE
	        AI_Current := REAL_TO_INT(rawI);
	    END_IF;
	    AI_Light := REAL_TO_INT(plant_lux / 2000.0 * 27648.0);
	    // A broken 4-20 mA wire makes the module report 32767 (overflow).
	    IF SimCtrl.fCurrentWire THEN
	        AI_Current := 32767;
	    END_IF;
	    IF SimCtrl.fLightWire THEN
	        AI_Light := 32767;
	    END_IF;
END_IF;
// Timers, edges, analog values
	    // The step timer restarts whenever the step changes.
	    tStep(IN := stepNo = prevStep, PT := T#1H);
	    prevStep := stepNo;
	    tMs := TIME_TO_DINT(tStep.ET);
	    tCycle(IN := stepNo >= 20 AND stepNo <= 90, PT := T#1H);

	    rStart(CLK := DI_BtnStart);
	    rReset(CLK := DI_BtnReset);
	    rSlot(CLK := DI_RejectSlot);

	    uNow := LT_Scale(raw := AI_Voltage, fullScale := U_RANGE, gain := Hmi.calGain[0], offset := Hmi.calOffset[0]);
	    iNow := LT_Scale(raw := AI_Current, fullScale := I_RANGE, gain := Hmi.calGain[1], offset := Hmi.calOffset[1]);
	    luxNow := LT_Scale(raw := AI_Light, fullScale := LUX_RANGE, gain := Hmi.calGain[2], offset := Hmi.calOffset[2]);
	    // A wrong gain or offset must not hide a short, so this one is not calibrated.
	    iShort := LT_Scale(raw := AI_Current, fullScale := I_RANGE, gain := 1.0, offset := 0.0);


	// Checks that run in many steps
	    // Order matters: the broken-signal checks (F07) come before the short check.
	    // A current above the sensor range while powered is treated as a short,
	    // because a broken wire and a hard short read the same (fail-safe NOK).
	    stepIn := stepNo;
	    IF NOT DI_EStopOk AND stepNo <> 900 THEN
	        fault := 1;
	        stepNo := 900;
	    ELSIF stepNo >= 20 AND stepNo <= 80 AND NOT DI_GuardClosed THEN
	        fault := 2;
	        stepNo := 900;
	    ELSIF stepNo >= 20 AND stepNo <= 80 AND NOT aborted AND NOT DI_PartPresent THEN
	        fault := 10;
	        stepNo := 900;
	    ELSIF stepNo >= 30 AND stepNo <= 60 AND NOT DI_ClampClosed THEN
	        // end position lost while the pins are on the part
	        fault := 3;
	        stepNo := 900;
	    ELSIF (stepNo = 40 OR stepNo = 50) AND NOT DI_PinsDown THEN
	        // end position lost while powered
	        fault := 4;
	        stepNo := 900;
	    ELSIF stepNo >= 20 AND stepNo <= 50
	        AND (AI_Current < RAW_MIN OR AI_Light < RAW_MIN OR AI_Light > RAW_MAX) THEN
	        fault := 7;
	        stepNo := 900;
	    ELSIF AI_Current > RAW_MAX
	        AND (stepNo = 20 OR stepNo = 30 OR stepNo = 70 OR stepNo = 80) THEN
	        // Above 21 mA with the power off: no real current, so the wire is broken.
	        // In 70 and 80 a verdict made before is stored after Reset (step 0 to 90).
	        fault := 7;
	        stepNo := 900;
	    ELSIF (stepNo = 40 OR stepNo = 50) AND iShort > SHORT_LIMIT THEN
	        // Above 1.5 A, or above the sensor range (a broken wire too): NOK SHORT.
	        warning := 6;
	        reason := 1;
	        u := uNow;
	        i := iNow;
	        lux := luxNow;
	        measured := TRUE;
	        stepNo := 60;            // power goes off in this PLC cycle
	    ELSIF NOT DI_ModeAuto AND (stepNo = 0 OR stepNo = 10) THEN
	        stepNo := 200;
	    ELSIF (NOT DI_ModeAuto OR NOT DI_BtnStopOk) AND stepNo >= 20 AND stepNo <= 80
	        AND NOT aborted AND reason = 0 AND afterHome = 10 THEN
	        // Test aborted, no verdict. Leave the fixture in order:
	        // power off, pins up, clamp open. Steps 60, 70, 80 just carry on.
	        // Once a short is found (reason = 1) or the verdict is made
	        // (afterHome = 90) the test runs to its record.
	        aborted := TRUE;
	        abortRec := TRUE;
	        CASE stepNo OF
	            20:
	                stepNo := 80;
	            30:
	                stepNo := 70;
	            40, 50:
	                stepNo := 60;
	        END_CASE;
	    END_IF;
	    // After a jump above, the new step starts at 0 ms in this scan too.
	    IF stepNo <> stepIn THEN
	        tMs := 0;
	    END_IF;


	// Step sequence
	    CASE stepNo OF
	        0:  // Home
	            IF DI_ClampOpen AND DI_PinsUp THEN
	                aborted := FALSE;
	                stepNo := afterHome;
	            ELSIF tMs > T_MOVE THEN
	                IF NOT DI_ClampOpen THEN
	                    fault := 3;
	                ELSE
	                    fault := 4;
	                END_IF;
	                stepNo := 900;
	            END_IF;

	        10: // Ready
	            IF Hmi.variantNo >= 1 AND Hmi.variantNo <= 2 THEN
	                rcp := Recipe.v[Hmi.variantNo];
	            END_IF;
	            IF rStart.Q THEN
	                IF NOT DI_SupplyReady THEN
	                    warning := 5;
	                ELSIF LEN(Hmi.serial) = 0 THEN
	                    warning := 8;
	                ELSIF DI_PartPresent AND DI_GuardClosed AND DI_BtnStopOk
	                    AND Hmi.variantNo >= 1 AND Hmi.variantNo <= 2 THEN
	                    warning := 0;
	                    serial := Hmi.serial;
	                    reason := 0;
	                    isOk := FALSE;
	                    abortRec := FALSE;
	                    measured := FALSE;
	                    stepNo := 20;
	                END_IF;
	            END_IF;

	        20: // Clamp
	            IF DI_ClampClosed THEN
	                stepNo := 30;
	            ELSIF tMs > T_MOVE THEN
	                fault := 3;
	                stepNo := 900;
	            END_IF;

	        30: // Pins down
	            IF DI_PinsDown THEN
	                stepNo := 40;
	            ELSIF tMs > T_MOVE THEN
	                fault := 4;
	                stepNo := 900;
	            END_IF;

	        40: // Power on, settle
	            IF tMs >= T_SETTLE THEN
	                nSamples := 0;
	                sumU := 0.0;
	                sumI := 0.0;
	                sumLux := 0.0;
	                stepNo := 50;
	            END_IF;

	        50: // Measure: one sample every 50 ms
	            IF tMs >= (nSamples + 1) * T_SAMPLE THEN
	                sumU := sumU + REAL_TO_LREAL(uNow);
	                sumI := sumI + REAL_TO_LREAL(iNow);
	                sumLux := sumLux + REAL_TO_LREAL(luxNow);
	                nSamples := nSamples + 1;
	                IF nSamples >= N_SAMPLES THEN
	                    u := LREAL_TO_REAL(sumU / INT_TO_LREAL(nSamples));
	                    i := LREAL_TO_REAL(sumI / INT_TO_LREAL(nSamples));
	                    lux := LREAL_TO_REAL(sumLux / INT_TO_LREAL(nSamples));
	                    measured := TRUE;
	                    stepNo := 60;
	                END_IF;
	            END_IF;

	        60: // Power off, wait, verdict
	            IF tMs >= T_DISCHARGE THEN
	                IF reason = 0 AND NOT aborted THEN
	                    IF u < rcp.uNom * 0.95 THEN
	                        reason := 2;
	                    ELSIF u > rcp.uNom * 1.05 THEN
	                        reason := 3;
	                    ELSIF i < rcp.iMin THEN
	                        reason := 4;
	                    ELSIF i > rcp.iMax THEN
	                        reason := 5;
	                    ELSIF lux < rcp.luxMin THEN
	                        reason := 6;
	                    END_IF;
	                END_IF;
	                isOk := reason = 0 AND NOT aborted;
	                // From here on the verdict is kept. After a fault the station
	                // homes and then stores it in step 90.
	                IF NOT aborted THEN
	                    afterHome := 90;
	                END_IF;
	                stepNo := 70;
	            END_IF;

	        70: // Pins up
	            IF DI_PinsUp THEN
	                stepNo := 80;
	            ELSIF tMs > T_MOVE THEN
	                fault := 4;
	                stepNo := 900;
	            END_IF;

	        80: // Unclamp
	            // Leaving manual mode needs no record; a stopped test gets ABORTED in 90.
	            IF DI_ClampOpen AND aborted AND NOT abortRec THEN
	                stepNo := 0;
	            ELSIF DI_ClampOpen THEN
	                stepNo := 90;
	            ELSIF tMs > T_MOVE THEN
	                fault := 3;
	                stepNo := 900;
	            END_IF;

	        90: // Store result (OK, NOK or ABORTED)
	            // ponytail: linear search over the last 100 records only. A real line
	            // would ask the MES or a database whether the serial was tested before.
	            // ABORTED records do not count: a serial with only those is untested.
	            retest := FALSE;
	            FOR k := 0 TO 99 DO
	                IF k < Results.stored AND Results.buf[k].serial = serial
	                    AND NOT Results.buf[k].aborted THEN
	                    retest := TRUE;
	                END_IF;
	            END_FOR;

	            now := TIME(); // simulation uptime

	            Hmi.last.serial := serial;
	            Hmi.last.variantName := rcp.name;
	            Hmi.last.stamp := now;
	            Hmi.last.u := u;
	            Hmi.last.i := i;
	            Hmi.last.lux := lux;
	            Hmi.last.isOk := isOk;
	            Hmi.last.reason := reason;
	            Hmi.last.retest := retest;
	            Hmi.last.cycleTime := tCycle.ET;
	            Hmi.last.aborted := abortRec;
	            Hmi.last.measured := measured;
	            IF NOT measured THEN
	                Hmi.last.u := 0.0;
	                Hmi.last.i := 0.0;
	                Hmi.last.lux := 0.0;
	            END_IF;

	            Results.buf[Results.nextIdx] := Hmi.last;
	            Results.nextIdx := (Results.nextIdx + 1) MOD 100;
	            IF Results.stored < 100 THEN
	                Results.stored := Results.stored + 1;
	            END_IF;

	            IF abortRec THEN
	                // Stopped before the verdict: no OK, NOK or FPY count.
	                Hmi.abortedCount := Hmi.abortedCount + 1;
	                warning := 11;
	                abortRec := FALSE;
	                stepNo := 0;
	            ELSE
	                Hmi.total := Hmi.total + 1;
	                IF isOk THEN
	                    Hmi.okCount := Hmi.okCount + 1;
	                ELSE
	                    Hmi.nokCount := Hmi.nokCount + 1;
	                END_IF;
	                IF NOT retest THEN
	                    Hmi.firstTested := Hmi.firstTested + 1;
	                    IF isOk THEN
	                        Hmi.firstOk := Hmi.firstOk + 1;
	                    END_IF;
	                END_IF;

	                // A fault from now on returns to step 100 or 110 after Reset (via
	                // step 0), so a NOK part can never skip the reject box.
	                IF isOk THEN
	                    afterHome := 100;
	                    stepNo := 100;
	                ELSE
	                    rejectSeen := FALSE;
	                    afterHome := 110;
	                    stepNo := 110;
	                END_IF;
	            END_IF;

	        100: // OK, operator removes the part
	            IF NOT DI_PartPresent THEN
	                Hmi.serial := '';
	                afterHome := 10;
	                stepNo := 10;
	            END_IF;

	        110: // NOK, part must go into the reject box
	            // The part must leave the fixture first, then pass the slot, so
	            // something else in the slot cannot stand in for the part.
	            IF rSlot.Q AND NOT DI_PartPresent THEN
	                rejectSeen := TRUE;
	            END_IF;
	            IF rejectSeen AND NOT DI_PartPresent THEN
	                Hmi.serial := '';
	                IF warning = 9 THEN
	                    warning := 0;
	                END_IF;
	                afterHome := 10;
	                stepNo := 10;
	            ELSIF tMs > T_REJECT THEN
	                warning := 9;          // horn, see outputs
	                IF rReset.Q THEN
	                    warning := 0;
	                    prevStep := -1;    // restarts the 30 s
	                END_IF;
	            END_IF;

	        200: // Manual
	            // Not while a verdict waits: step 90 still needs the recipe of the test.
	            IF afterHome = 10 AND Hmi.variantNo >= 1 AND Hmi.variantNo <= 2 THEN
	                rcp := Recipe.v[Hmi.variantNo];
	            END_IF;
	            IF DI_ModeAuto AND DI_PinsUp THEN
	                stepNo := 0;
	            ELSIF DI_ModeAuto THEN
	                aborted := TRUE;       // pins up first, then clamp open
	                stepNo := 70;
	            ELSE
	                IF NOT DI_ClampClosed THEN
	                    Hmi.manPins := FALSE;
	                END_IF;
	                IF NOT (DI_ClampClosed AND DI_PinsDown AND DI_GuardClosed) THEN
	                    Hmi.manPower := FALSE;
	                END_IF;
	            END_IF;

	        900: // Fault
	            abortRec := FALSE;     // a fault ends the cycle without a record
	            // tMs > 0: a Reset in the same scan as the fault does not count,
	            // so the fault always shows on the HMI.
	            IF rReset.Q AND tMs > 0 AND DI_EStopOk THEN
	                fault := 0;
	                warning := 0;
	                stepNo := 0;
	            END_IF;

	        ELSE
	            stepNo := 0;
	    END_CASE;


	// Outputs from the step
	    DQ_ClampClose := (stepNo >= 20 AND stepNo <= 70)
	        OR (stepNo = 200 AND (Hmi.manClamp OR Hmi.manPins OR NOT DI_PinsUp));
	    DQ_PinsDown := (stepNo >= 30 AND stepNo <= 60)
	        OR (stepNo = 200 AND Hmi.manPins);
	    DQ_TestPower := stepNo = 40 OR stepNo = 50
	        OR (stepNo = 200 AND Hmi.manPower);
	    DQ_LampGreen := stepNo = 100;
	    DQ_LampRed := stepNo = 110 OR (stepNo = 900 AND Clock_1Hz);
	    DQ_LampYellow := (stepNo >= 20 AND stepNo <= 90) OR (stepNo = 110 AND Clock_1Hz);
	    DQ_StartLamp := stepNo = 10;
	    DQ_RejectUnlock := stepNo = 110;
	    DQ_Horn := warning = 9 AND stepNo <> 900;


	// HMI values
	    // Manual commands only live in step 200, so none is left set after
	    // a fault or a mode change.
	    IF stepNo <> 200 THEN
	        Hmi.manClamp := FALSE;
	        Hmi.manPins := FALSE;
	        Hmi.manPower := FALSE;
	    END_IF;
	    IF Hmi.newShift THEN
	        Hmi.newShift := FALSE;
	        Hmi.total := 0;
	        Hmi.okCount := 0;
	        Hmi.nokCount := 0;
	        Hmi.firstTested := 0;
	        Hmi.firstOk := 0;
	        Hmi.abortedCount := 0;
	    END_IF;
	    IF Hmi.firstTested > 0 THEN
	        Hmi.fpy := DINT_TO_REAL(Hmi.firstOk) / DINT_TO_REAL(Hmi.firstTested) * 100.0;
	    ELSE
	        Hmi.fpy := 0.0;
	    END_IF;
	    Hmi.stepNo := stepNo;
	    Hmi.fault := fault;
	    Hmi.warning := warning;
	    Hmi.uNow := uNow;
	    Hmi.iNow := iNow;
	    Hmi.luxNow := luxNow;
