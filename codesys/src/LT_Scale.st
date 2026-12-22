FUNCTION LT_Scale : REAL
VAR_INPUT
      raw : Int;          // 0..27648 from the analog module
      fullScale : Real;   // engineering value at raw 27648
      gain : Real;
      offset : Real;
   END_VAR

// Implementation
LT_Scale := INT_TO_REAL(raw) / 27648.0 * fullScale * gain + offset;
