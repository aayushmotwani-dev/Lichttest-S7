TYPE ST_Results :
STRUCT
buf : Array[0..99] of typResult;   // ring buffer, last 100 tests
      nextIdx : Int;                        // where the next record goes
      stored : Int;                         // records in the buffer, max 100
END_STRUCT
END_TYPE
