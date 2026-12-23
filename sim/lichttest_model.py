"""Scan-by-scan Python port of the Lichttest S7 PLC code.

Mirrors plc/02-TestSequence.scl (FB TestSequence, FC Scale) and
plc/03-PlantSim-and-Main.scl (FB PlantSim, OB Main). Names are the same as in
the SCL so the two can be read side by side. This is a model of the source,
not the compiled program: see docs/learn.md, section 10.

S7 semantics chosen where Python differs:
- REAL is IEEE 754 single precision, LREAL double. Every REAL operation is
  rounded to single with r32(). Rounding a double result to single gives the
  correctly rounded single result for + - * /, so this matches the CPU.
- TON/TP (IEC timers): ET is sampled when the instance is called. TON: the
  timer starts on the call where IN is first TRUE, with ET = 0, and Q is TRUE
  on the first call where ET >= PT. IN FALSE resets ET and Q.
- All calls in one scan see the same time (the scan start).
- REAL_TO_INT rounds to the nearest integer, ties to even (IEEE default).
  Not checked against the Siemens manual yet; the sim values never hit a tie.
- TIME_TO_DINT gives milliseconds. DB start values as in 01-Types-and-Data.scl.
"""
import copy
import struct
from types import SimpleNamespace

STEPS = (0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 110, 200, 900)


def r32(x):
    return struct.unpack('f', struct.pack('f', x))[0]


def REAL_TO_INT(x):
    return round(x)   # Python round() is ties-to-even


class TON:
    def __init__(self):
        self.Q, self.ET, self._run, self._start = False, 0, False, 0

    def __call__(self, IN, PT, now):
        if IN:
            if not self._run:
                self._run, self._start = True, now
            self.ET = min(now - self._start, PT)
            self.Q = self.ET >= PT
        else:
            self._run, self.ET, self.Q = False, 0, False


class TP:
    def __init__(self):
        self.Q, self.ET, self._in, self._start = False, 0, False, 0

    def __call__(self, IN, PT, now):
        if self.Q:
            self.ET = min(now - self._start, PT)
            self.Q = self.ET < PT
        elif IN and not self._in:
            self._start, self.ET, self.Q = now, 0, PT > 0
        elif not IN:
            self.ET = 0
        self._in = IN


class R_TRIG:
    def __init__(self):
        self.Q, self._m = False, False

    def __call__(self, CLK):
        self.Q = CLK and not self._m
        self._m = CLK


def Scale(raw, fullScale, gain, offset):
    # INT_TO_REAL(raw) / 27648.0 * fullScale * gain + offset, left to right
    return r32(r32(r32(r32(raw / 27648.0) * fullScale) * r32(gain)) + r32(offset))


def typResult():
    return SimpleNamespace(serial='', variantName='', stamp=0, u=0.0, i=0.0, lux=0.0,
                           isOk=False, reason=0, retest=False, cycleTime=0,
                           aborted=False, measured=False)


def typRecipe(name='', uNom=0.0, iMin=0.0, iMax=0.0, luxMin=0.0):
    return SimpleNamespace(name=name, uNom=r32(uNom), iMin=r32(iMin), iMax=r32(iMax),
                           luxMin=r32(luxMin))


class TestSequence:
    T_MOVE = 2000
    T_SETTLE = 500
    T_SAMPLE = 50
    N_SAMPLES = 10
    T_DISCHARGE = 200
    T_REJECT = 30000
    SHORT_LIMIT = r32(1.5)
    RAW_MIN = -691
    RAW_MAX = 29376
    U_RANGE = 30.0
    I_RANGE = 2.0
    LUX_RANGE = 2000.0

    def __init__(self, st):
        self.st = st
        self.stepNo = 0
        self.prevStep = -1
        self.tStep, self.tCycle = TON(), TON()
        self.rStart, self.rReset, self.rSlot = R_TRIG(), R_TRIG(), R_TRIG()
        self.rcp = typRecipe()
        self.serial = ''
        self.nSamples = 0
        self.sumU = self.sumI = self.sumLux = 0.0     # LReal
        self.u = self.i = self.lux = 0.0
        self.reason = 0
        self.isOk = False
        self.fault = 0
        self.warning = 0
        self.rejectSeen = False
        self.aborted = False
        self.abortRec = False
        self.measured = False
        self.afterHome = 10

    def __call__(self):
        st, io, Hmi, Results, Recipe = self.st, self.st.io, self.st.Hmi, self.st.Results, self.st.Recipe
        now = st.now

        # REGION Timers, edges, analog values
        self.tStep(IN=self.stepNo == self.prevStep, PT=3600000, now=now)
        self.prevStep = self.stepNo
        tMs = self.tStep.ET
        self.tCycle(IN=20 <= self.stepNo <= 90, PT=3600000, now=now)

        self.rStart(io.DI_BtnStart)
        self.rReset(io.DI_BtnReset)
        self.rSlot(io.DI_RejectSlot)

        uNow = Scale(io.AI_Voltage, self.U_RANGE, Hmi.calGain[0], Hmi.calOffset[0])
        iNow = Scale(io.AI_Current, self.I_RANGE, Hmi.calGain[1], Hmi.calOffset[1])
        luxNow = Scale(io.AI_Light, self.LUX_RANGE, Hmi.calGain[2], Hmi.calOffset[2])
        iShort = Scale(io.AI_Current, self.I_RANGE, 1.0, 0.0)

        # REGION Checks that run in many steps
        stepIn = self.stepNo
        if not io.DI_EStopOk and self.stepNo != 900:
            self.fault = 1
            self.stepNo = 900
        elif 20 <= self.stepNo <= 80 and not io.DI_GuardClosed:
            self.fault = 2
            self.stepNo = 900
        elif 20 <= self.stepNo <= 80 and not self.aborted and not io.DI_PartPresent:
            self.fault = 10
            self.stepNo = 900
        elif 30 <= self.stepNo <= 60 and not io.DI_ClampClosed:
            self.fault = 3
            self.stepNo = 900
        elif self.stepNo in (40, 50) and not io.DI_PinsDown:
            self.fault = 4
            self.stepNo = 900
        elif (20 <= self.stepNo <= 50
              and (io.AI_Current < self.RAW_MIN or io.AI_Light < self.RAW_MIN
                   or io.AI_Light > self.RAW_MAX)):
            self.fault = 7
            self.stepNo = 900
        elif io.AI_Current > self.RAW_MAX and self.stepNo in (20, 30, 70, 80):
            self.fault = 7
            self.stepNo = 900
        elif self.stepNo in (40, 50) and iShort > self.SHORT_LIMIT:
            self.warning = 6
            self.reason = 1
            self.u, self.i, self.lux = uNow, iNow, luxNow
            self.measured = True
            self.stepNo = 60
        elif not io.DI_ModeAuto and self.stepNo in (0, 10):
            self.stepNo = 200
        elif ((not io.DI_ModeAuto or not io.DI_BtnStopOk) and 20 <= self.stepNo <= 80
              and not self.aborted and self.reason == 0 and self.afterHome == 10):
            self.aborted = True
            self.abortRec = True
            self.stepNo = {20: 80, 30: 70, 40: 60, 50: 60}.get(self.stepNo, self.stepNo)
        if self.stepNo != stepIn:
            tMs = 0

        # REGION Step sequence
        s = self.stepNo
        if s == 0:
            if io.DI_ClampOpen and io.DI_PinsUp:
                self.aborted = False
                self.stepNo = self.afterHome
            elif tMs > self.T_MOVE:
                self.fault = 3 if not io.DI_ClampOpen else 4
                self.stepNo = 900
        elif s == 10:
            if 1 <= Hmi.variantNo <= 2:
                self.rcp = copy.copy(Recipe.v[Hmi.variantNo])
            if self.rStart.Q:
                if not io.DI_SupplyReady:
                    self.warning = 5
                elif len(Hmi.serial) == 0:
                    self.warning = 8
                elif (io.DI_PartPresent and io.DI_GuardClosed and io.DI_BtnStopOk
                      and 1 <= Hmi.variantNo <= 2):
                    self.warning = 0
                    self.serial = Hmi.serial
                    self.reason = 0
                    self.isOk = False
                    self.abortRec = False
                    self.measured = False
                    self.stepNo = 20
        elif s == 20:
            if io.DI_ClampClosed:
                self.stepNo = 30
            elif tMs > self.T_MOVE:
                self.fault = 3
                self.stepNo = 900
        elif s == 30:
            if io.DI_PinsDown:
                self.stepNo = 40
            elif tMs > self.T_MOVE:
                self.fault = 4
                self.stepNo = 900
        elif s == 40:
            if tMs >= self.T_SETTLE:
                self.nSamples = 0
                self.sumU = self.sumI = self.sumLux = 0.0
                self.stepNo = 50
        elif s == 50:
            if tMs >= (self.nSamples + 1) * self.T_SAMPLE:
                self.sumU = self.sumU + uNow
                self.sumI = self.sumI + iNow
                self.sumLux = self.sumLux + luxNow
                self.nSamples += 1
                if self.nSamples >= self.N_SAMPLES:
                    self.u = r32(self.sumU / self.nSamples)
                    self.i = r32(self.sumI / self.nSamples)
                    self.lux = r32(self.sumLux / self.nSamples)
                    self.measured = True
                    self.stepNo = 60
        elif s == 60:
            if tMs >= self.T_DISCHARGE:
                if self.reason == 0 and not self.aborted:
                    rcp = self.rcp
                    if self.u < r32(rcp.uNom * r32(0.95)):
                        self.reason = 2
                    elif self.u > r32(rcp.uNom * r32(1.05)):
                        self.reason = 3
                    elif self.i < rcp.iMin:
                        self.reason = 4
                    elif self.i > rcp.iMax:
                        self.reason = 5
                    elif self.lux < rcp.luxMin:
                        self.reason = 6
                self.isOk = self.reason == 0 and not self.aborted
                if not self.aborted:
                    self.afterHome = 90
                self.stepNo = 70
        elif s == 70:
            if io.DI_PinsUp:
                self.stepNo = 80
            elif tMs > self.T_MOVE:
                self.fault = 4
                self.stepNo = 900
        elif s == 80:
            if io.DI_ClampOpen and self.aborted and not self.abortRec:
                self.stepNo = 0
            elif io.DI_ClampOpen:
                self.stepNo = 90
            elif tMs > self.T_MOVE:
                self.fault = 3
                self.stepNo = 900
        elif s == 90:
            retest = False
            for k in range(100):
                if (k < Results.stored and Results.buf[k].serial == self.serial
                        and not Results.buf[k].aborted):
                    retest = True
            last = Hmi.last
            last.serial = self.serial
            last.variantName = self.rcp.name
            last.stamp = now                      # RD_LOC_T
            last.u, last.i, last.lux = self.u, self.i, self.lux
            last.isOk = self.isOk
            last.reason = self.reason
            last.retest = retest
            last.cycleTime = self.tCycle.ET
            last.aborted = self.abortRec
            last.measured = self.measured
            if not self.measured:
                last.u = last.i = last.lux = 0.0
            Results.buf[Results.nextIdx] = copy.copy(last)
            Results.nextIdx = (Results.nextIdx + 1) % 100
            if Results.stored < 100:
                Results.stored += 1
            if self.abortRec:
                Hmi.abortedCount += 1
                self.warning = 11
                self.abortRec = False
                self.stepNo = 0
            else:
                Hmi.total += 1
                if self.isOk:
                    Hmi.okCount += 1
                else:
                    Hmi.nokCount += 1
                if not retest:
                    Hmi.firstTested += 1
                    if self.isOk:
                        Hmi.firstOk += 1
                if self.isOk:
                    self.afterHome = 100
                    self.stepNo = 100
                else:
                    self.rejectSeen = False
                    self.afterHome = 110
                    self.stepNo = 110
        elif s == 100:
            if not io.DI_PartPresent:
                Hmi.serial = ''
                self.afterHome = 10
                self.stepNo = 10
        elif s == 110:
            if self.rSlot.Q and not io.DI_PartPresent:
                self.rejectSeen = True
            if self.rejectSeen and not io.DI_PartPresent:
                Hmi.serial = ''
                if self.warning == 9:
                    self.warning = 0
                self.afterHome = 10
                self.stepNo = 10
            elif tMs > self.T_REJECT:
                self.warning = 9
                if self.rReset.Q:
                    self.warning = 0
                    self.prevStep = -1
        elif s == 200:
            if self.afterHome == 10 and 1 <= Hmi.variantNo <= 2:
                self.rcp = copy.copy(Recipe.v[Hmi.variantNo])
            if io.DI_ModeAuto and io.DI_PinsUp:
                self.stepNo = 0
            elif io.DI_ModeAuto:
                self.aborted = True
                self.stepNo = 70
            else:
                if not io.DI_ClampClosed:
                    Hmi.manPins = False
                if not (io.DI_ClampClosed and io.DI_PinsDown and io.DI_GuardClosed):
                    Hmi.manPower = False
                if Hmi.manPower and iShort > self.SHORT_LIMIT:
                    Hmi.manPower = False
                    self.warning = 6
        elif s == 900:
            self.abortRec = False
            if self.rReset.Q and tMs > 0 and io.DI_EStopOk:
                self.fault = 0
                self.warning = 0
                self.stepNo = 0
        else:
            self.stepNo = 0

        # REGION Outputs from the step
        s = self.stepNo
        io.DQ_ClampClose = 20 <= s <= 70 or (s == 200 and (Hmi.manClamp or Hmi.manPins or not io.DI_PinsUp))
        io.DQ_PinsDown = 30 <= s <= 60 or (s == 200 and Hmi.manPins)
        io.DQ_TestPower = s in (40, 50) or (s == 200 and Hmi.manPower)
        io.DQ_LampGreen = s == 100
        io.DQ_LampRed = s == 110 or (s == 900 and io.Clock_1Hz)
        io.DQ_LampYellow = 20 <= s <= 90 or (s == 110 and io.Clock_1Hz)
        io.DQ_StartLamp = s == 10
        io.DQ_RejectUnlock = s == 110
        io.DQ_Horn = self.warning == 9 and s != 900

        # REGION HMI values
        if s != 200:
            Hmi.manClamp = Hmi.manPins = Hmi.manPower = False
        if Hmi.newShift:
            Hmi.newShift = False
            Hmi.total = Hmi.okCount = Hmi.nokCount = Hmi.firstTested = Hmi.firstOk = 0
            Hmi.abortedCount = 0
        if Hmi.firstTested > 0:
            Hmi.fpy = r32(r32(r32(Hmi.firstOk) / r32(Hmi.firstTested)) * 100.0)
        else:
            Hmi.fpy = 0.0
        Hmi.stepNo = s
        Hmi.fault = self.fault
        Hmi.warning = self.warning
        Hmi.uNow, Hmi.iNow, Hmi.luxNow = uNow, iNow, luxNow


class PlantSim:
    T_CLAMP = 400
    T_PINS = 300
    I_SHORT = r32(1.8)
    I_HARD_SHORT = r32(3.0)

    def __init__(self, st):
        self.st = st
        self.tClampOn, self.tClampOff, self.tPinsOn, self.tPinsOff = TON(), TON(), TON(), TON()
        self.rPut = R_TRIG()
        self.tSlot = TP()

    def __call__(self):
        st, io, Sim = self.st, self.st.io, self.st.SimCtrl
        now = st.now
        rcp = st.TestSequence_DB.rcp

        # REGION Fixture
        self.tClampOn(IN=io.DQ_ClampClose, PT=self.T_CLAMP, now=now)
        self.tClampOff(IN=not io.DQ_ClampClose, PT=self.T_CLAMP, now=now)
        self.tPinsOn(IN=io.DQ_PinsDown, PT=self.T_PINS, now=now)
        self.tPinsOff(IN=not io.DQ_PinsDown, PT=self.T_PINS, now=now)
        io.DI_ClampClosed = self.tClampOn.Q and not Sim.fClampStuck
        io.DI_ClampOpen = self.tClampOff.Q
        io.DI_PinsDown = self.tPinsOn.Q and not Sim.fPinsStuck
        io.DI_PinsUp = self.tPinsOff.Q

        # REGION Operator
        io.DI_EStopOk = not Sim.estop
        io.DI_GuardClosed = not Sim.guardOpen
        io.DI_BtnStart = Sim.start
        io.DI_BtnStopOk = not Sim.stop
        io.DI_BtnReset = Sim.reset
        io.DI_ModeAuto = not Sim.manual
        io.DI_SupplyReady = not Sim.fSupplyOff
        self.rPut(Sim.putInReject)
        if self.rPut.Q:
            Sim.partIn = False
        self.tSlot(IN=self.rPut.Q and not Sim.fRejectMissed, PT=200, now=now)
        io.DI_RejectSlot = self.tSlot.Q
        io.DI_PartPresent = Sim.partIn

        # REGION LED module
        if io.DQ_TestPower and self.tPinsOn.Q and Sim.partIn:
            u = rcp.uNom
            if Sim.fVoltLow:
                u = r32(u * r32(0.9))
            elif Sim.fVoltHigh:
                u = r32(u * r32(1.1))
            i = r32(r32(rcp.iMin + rcp.iMax) / 2.0)
            lux = r32(rcp.luxMin * r32(1.25))
            if Sim.fLedOpen:
                i, lux = 0.0, 0.0
            elif Sim.fLedHardShort:
                i, lux = self.I_HARD_SHORT, 0.0
            elif Sim.fLedShort:
                i, lux = self.I_SHORT, 0.0
            elif Sim.fCurrentHigh:
                i = r32(rcp.iMax * r32(1.15))
            if Sim.fLedDim:
                lux = r32(rcp.luxMin * r32(0.6))
        else:
            u = i = lux = 0.0
        io.AI_Voltage = REAL_TO_INT(r32(r32(u / 30.0) * 27648.0))
        rawI = r32(r32(i / 2.0) * 27648.0)
        io.AI_Current = 32767 if rawI > 32511.0 else REAL_TO_INT(rawI)
        io.AI_Light = REAL_TO_INT(r32(r32(lux / 2000.0) * 27648.0))
        if Sim.fCurrentWire:
            io.AI_Current = 32767
        if Sim.fLightWire:
            io.AI_Light = 32767


class Station:
    """Global data, tags and OB1. scan() runs one PLC cycle."""

    def __init__(self, scan_ms=10):
        self.scan_ms = scan_ms
        self.now = 0
        self.io = SimpleNamespace(
            DI_EStopOk=False, DI_GuardClosed=False, DI_BtnStart=False, DI_BtnStopOk=False,
            DI_BtnReset=False, DI_PartPresent=False, DI_ClampClosed=False, DI_ClampOpen=False,
            DI_PinsDown=False, DI_PinsUp=False, DI_SupplyReady=False, DI_RejectSlot=False,
            DI_ModeAuto=False,
            DQ_ClampClose=False, DQ_PinsDown=False, DQ_TestPower=False, DQ_LampGreen=False,
            DQ_LampRed=False, DQ_LampYellow=False, DQ_StartLamp=False, DQ_RejectUnlock=False,
            DQ_Horn=False,
            AI_Voltage=0, AI_Current=0, AI_Light=0, Clock_1Hz=False)
        self.Recipe = SimpleNamespace(v={1: typRecipe('LM-12', 12.0, 0.30, 0.40, 800.0),
                                         2: typRecipe('LM-24', 24.0, 0.15, 0.22, 900.0)})
        self.Results = SimpleNamespace(buf=[typResult() for _ in range(100)], nextIdx=0, stored=0)
        self.Hmi = SimpleNamespace(
            variantNo=1, serial='', newShift=False, manClamp=False, manPins=False,
            manPower=False, calGain=[1.0, 1.0, 1.0], calOffset=[0.0, 0.0, 0.0],
            stepNo=0, fault=0, warning=0, uNow=0.0, iNow=0.0, luxNow=0.0, last=typResult(),
            total=0, okCount=0, nokCount=0, firstTested=0, firstOk=0, abortedCount=0,
            fpy=0.0)
        self.SimCtrl = SimpleNamespace(
            enabled=True, estop=False, guardOpen=False, start=False, stop=False, reset=False,
            manual=False, partIn=False, putInReject=False, fLedOpen=False, fLedShort=False, fLedHardShort=False,
            fLedDim=False, fCurrentHigh=False, fVoltLow=False, fVoltHigh=False,
            fCurrentWire=False, fLightWire=False, fClampStuck=False, fPinsStuck=False,
            fSupplyOff=False, fRejectMissed=False)
        self.TestSequence_DB = TestSequence(self)
        self.PlantSim_DB = PlantSim(self)
        self.force = {}     # test hook: input tags overwritten after PlantSim, like a forced input

    def scan(self, dt=None):
        self.io.Clock_1Hz = (self.now // 500) % 2 == 1
        # OB1 "Main"
        if self.SimCtrl.enabled:
            self.PlantSim_DB()
        for tag, value in self.force.items():
            setattr(self.io, tag, value)
        self.TestSequence_DB()
        self.now += self.scan_ms if dt is None else dt
