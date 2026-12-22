TYPE ST_SimCtrl :
STRUCT
enabled : Bool;           // TRUE = PlantSim writes the inputs. Must be FALSE on real hardware.
      // operator controls
      estop : Bool;             // TRUE = E-stop pressed
      guardOpen : Bool;
      start : Bool;
      stop : Bool;
      reset : Bool;
      manual : Bool;            // key switch on Manual
      partIn : Bool;            // part placed in the fixture
      putInReject : Bool;       // operator takes the part out and drops it in the reject box
      // fault injection
      fLedOpen : Bool;
      fLedShort : Bool;
      fLedHardShort : Bool;     // 3 A, above the current sensor range
      fLedDim : Bool;
      fCurrentHigh : Bool;
      fVoltLow : Bool;
      fVoltHigh : Bool;
      fCurrentWire : Bool;      // broken 4-20 mA wire, current sensor
      fLightWire : Bool;        // broken 4-20 mA wire, light sensor
      fClampStuck : Bool;       // clamp closed sensor never switches
      fPinsStuck : Bool;        // pins down sensor never switches
      fSupplyOff : Bool;
      fRejectMissed : Bool;     // part never passes the reject slot
END_STRUCT
END_TYPE
