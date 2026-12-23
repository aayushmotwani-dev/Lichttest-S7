TYPE ST_Hmi :
STRUCT
    // written by the HMI
    variantNo : Int;          // 1 = LM-12, 2 = LM-24
        serial : STRING(20);      // stands in for the barcode scanner
        newShift : Bool;          // clears the counters
        manClamp : Bool;          // manual mode commands
        manPins : Bool;
        manPower : Bool;
        calGain : Array[0..2] of Real;     // 0 voltage, 1 current, 2 light
        calOffset : Array[0..2] of Real;
        // written by the PLC
        stepNo : Int;
        fault : Int;              // stops the station (F01..F04, F07, F10)
        warning : Int;            // message only (F05, F06, F08, F09, F11)
        uNow : Real;
        iNow : Real;
        luxNow : Real;
        last : typResult;
        total : DInt;
        okCount : DInt;
        nokCount : DInt;
        firstTested : DInt;
        firstOk : DInt;
        abortedCount : DInt;      // tests stopped before the verdict, not in total or FPY
        fpy : Real;               // first pass yield in %
    END_STRUCT
END_TYPE
