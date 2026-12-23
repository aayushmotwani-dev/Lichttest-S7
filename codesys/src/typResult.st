TYPE typResult :
STRUCT
    serial : STRING(20);
    variantName : STRING(8);
        stamp : TIME;        // PLC uptime at the verdict (RD_LOC_T in the Siemens version)
        u : Real;            // mean voltage in V
        i : Real;            // mean current in A
        lux : Real;          // mean brightness in lx
        isOk : Bool;
        reason : Int;        // 0 OK, 1 SHORT, 2 U_LOW, 3 U_HIGH, 4 I_LOW, 5 I_HIGH, 6 LUX_LOW
        retest : Bool;       // serial has an OK or NOK record already
        cycleTime : Time;
        aborted : Bool;      // ABORTED: test stopped before the verdict, isOk is FALSE
        measured : Bool;     // FALSE: u, i, lux were not measured and are stored as 0
    END_STRUCT
END_TYPE
