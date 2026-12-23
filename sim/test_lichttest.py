"""Tests for the Python model of the Lichttest S7 PLC code.

Groups A-E follow docs/04-test-plan.md. Edge and monkey tests come after.
Every scan in every test also runs the safety and data invariants below.
Run: python -m unittest discover sim
"""
import random
import unittest

from lichttest_model import STEPS, Station, r32

MOVING = ('DQ_ClampClose', 'DQ_PinsDown', 'DQ_TestPower')
RAW_1A5 = 20736          # 1.5 A on the 0-2 A current channel, exact


class Invariants:
    """Checks after every scan. Raises AssertionError with the time and steps."""

    def __init__(self, st):
        self.st, self.seq = st, st.TestSequence_DB
        self.records = 0              # records written since power on
        self.verdict_open = False     # verdict made in step 60, record not written yet
        self.verdict_ok = None
        self.nok_open = False         # NOK record written, part not seen in the reject slot yet
        self.slot_seen = False
        self.records_this_cycle = 0
        self.slot_before = False
        self.cycle = dict(fault=False, aborted=False, short=False, f07=False)
        self.in_cycle = False

    def before(self):
        h = self.st.Hmi
        self.t = self.st.now
        self.step_before = self.seq.stepNo
        self.new_shift = h.newShift
        self.counts = (h.total, h.okCount, h.nokCount, h.firstTested, h.firstOk, h.abortedCount)

    def fail(self, msg):
        raise AssertionError(f't={self.t} ms, step {self.step_before}->{self.seq.stepNo}: {msg}')

    def after(self):
        st, io, h, seq = self.st, self.st.io, self.st.Hmi, self.seq
        s, sb = seq.stepNo, self.step_before
        if s not in STEPS:
            self.fail('undocumented step')
        if io.DI_PinsDown and io.DI_ClampOpen:
            self.fail('pins down while the clamp is open')
        if io.DQ_PinsDown and not io.DQ_ClampClose:
            self.fail('pins valve on with the clamp valve off')
        if io.DQ_TestPower and not (io.DI_PinsDown and io.DI_ClampClosed
                                    and io.DI_GuardClosed and io.DI_EStopOk):
            self.fail('power on without pins down, clamp closed, guard closed and E-stop OK')
        if io.DQ_TestPower and s not in (40, 50, 200):
            self.fail('power on outside steps 40, 50, 200')
        if s == 900 and any(getattr(io, q) for q in MOVING + ('DQ_RejectUnlock', 'DQ_Horn')):
            self.fail('actuator, flap or horn on in step 900')
        if not io.DI_EStopOk and any(getattr(io, q) for q in MOVING):
            self.fail('moving output on while the E-stop is pressed')
        if s != 200 and (h.manClamp or h.manPins or h.manPower):
            self.fail('manual command left set outside step 200')
        if io.DQ_Horn and s != 110:
            self.fail('horn outside step 110')
        if io.DQ_RejectUnlock != (s == 110) or io.DQ_StartLamp != (s == 10):
            self.fail('flap or start lamp does not match the step')
        if io.DQ_LampGreen and io.DQ_LampRed:
            self.fail('green and red together')
        if sb in (40, 50) and io.AI_Current > RAW_1A5 and io.DQ_TestPower:
            self.fail('power still on in the scan that read more than 1.5 A')

        counts = (h.total, h.okCount, h.nokCount, h.firstTested, h.firstOk, h.abortedCount)
        record = sb == 90 and s in (100, 110)         # OK or NOK
        abort_record = sb == 90 and s == 0            # ABORTED
        if not self.new_shift:
            if any(a < b for a, b in zip(counts, self.counts)):
                self.fail('a counter went down without newShift')
            if h.total - self.counts[0] != (1 if record else 0):
                self.fail('total changed without an OK or NOK record')
            if h.abortedCount - self.counts[5] != (1 if abort_record else 0):
                self.fail('aborted counter does not match the ABORTED records')
            if abort_record and h.okCount != self.counts[1]:
                self.fail('ABORTED part counted as OK')
        if h.total != h.okCount + h.nokCount or not 0 <= h.firstOk <= h.firstTested <= h.total:
            self.fail(f'counters inconsistent {counts}')
        if not 0.0 <= h.fpy <= 100.0:
            self.fail(f'FPY {h.fpy}')

        cyc = self.cycle
        if sb == 10 and s == 20:
            self.in_cycle = True
            self.cycle = cyc = dict(fault=False, aborted=False, short=False, f07=False)
        cyc['fault'] |= s == 900
        cyc['f07'] |= s == 900 and seq.fault == 7
        cyc['aborted'] |= seq.aborted
        cyc['short'] |= sb in (40, 50) and io.AI_Current > RAW_1A5

        if sb == 60 and s == 70 and not seq.aborted:
            if self.verdict_open:
                self.fail('second verdict before the first was stored')
            self.verdict_open, self.verdict_ok = True, seq.isOk
        if record:
            if not self.verdict_open:
                self.fail('record without a verdict')
            last = h.last
            if last.isOk != self.verdict_ok or last.isOk != (last.reason == 0):
                self.fail('record does not match the verdict')
            if last.aborted:
                self.fail('verdict record marked ABORTED')
            if cyc['short'] and last.reason != 1:
                self.fail('more than 1.5 A was read while powered, but the record is not SHORT')
        if abort_record:
            last = h.last
            if self.verdict_open or not cyc['aborted'] or not last.aborted or last.isOk:
                self.fail('ABORTED record without a Stop abort, or with a verdict')
        if record or abort_record:
            if not self.in_cycle:
                self.fail('record outside a started test cycle')
            self.records += 1
            self.records_this_cycle += 1
            if self.records_this_cycle > 1:
                self.fail('two records in one cycle')
        if record:
            self.verdict_open = False
            self.nok_open, self.slot_seen = not h.last.isOk, False
        if st.Results.stored != min(self.records, 100) or st.Results.nextIdx != self.records % 100:
            self.fail('ring buffer index or count wrong')
        if io.DI_RejectSlot and not self.slot_before and sb == 110 and not io.DI_PartPresent:
            self.slot_seen = True
        self.slot_before = io.DI_RejectSlot
        if s == 10 and sb != 10:
            if self.verdict_open:
                self.fail('verdict lost: ready again without a record')
            if self.nok_open and not self.slot_seen:
                self.fail('NOK part left without passing the reject slot')
            if self.in_cycle and self.records_this_cycle != 1 and not cyc['fault']:
                self.fail('test cycle ended without exactly one record and without a fault')
            self.in_cycle = False
            if cyc['short'] and self.records_this_cycle == 0 and not cyc['fault']:
                self.fail('short read, but neither a NOK record nor a fault')
            if cyc['short'] and self.records_this_cycle == 0 and cyc['f07']:
                self.fail('short read but ended as F07 without a NOK record: '
                          'the part would be tested again and again')
            self.cycle = dict(fault=False, aborted=False, short=False, f07=False)
            self.nok_open = False
            self.records_this_cycle = 0


class Bench:
    def __init__(self, scan_ms=10):
        self.st = Station(scan_ms)
        self.seq, self.io, self.hmi, self.sim = (self.st.TestSequence_DB, self.st.io,
                                                 self.st.Hmi, self.st.SimCtrl)
        self.inv = Invariants(self.st)
        self.trace = []

    @property
    def step(self):
        return self.seq.stepNo

    def scan(self, n=1, dt=None):
        for _ in range(n):
            self.inv.before()
            self.st.scan(dt)
            self.inv.after()
            if not self.trace or self.trace[-1] != self.step:
                self.trace.append(self.step)

    def run(self, ms):
        self.scan(-(-ms // self.st.scan_ms))

    def until(self, cond, ms=60000):
        t0 = self.st.now
        while not cond():
            if self.st.now - t0 > ms:
                raise AssertionError(f'timeout after {ms} ms, step {self.step}, trace {self.trace}')
            self.scan()
        return self.st.now - t0

    def press(self, name, scans=1):
        setattr(self.sim, name, True)
        self.scan(scans)
        setattr(self.sim, name, False)
        self.scan()

    def ready(self):
        self.until(lambda: self.step == 10)
        return self

    def start(self, serial='SN-0001', part=True):
        self.hmi.serial = serial
        self.sim.partIn = part
        self.press('start')

    def test_part(self, serial='SN-0001'):
        self.start(serial)
        self.until(lambda: self.step in (100, 110, 900))
        return self.hmi.last

    def clear(self):
        """Takes the part out after the verdict: OK by hand, NOK through the reject box."""
        if self.step == 100:
            self.sim.partIn = False
        else:
            self.press('putInReject')
        self.until(lambda: self.step == 10)

    def fault_bits(self, **bits):
        for k, v in bits.items():
            setattr(self.sim, k, v)


def ready_bench(scan_ms=10):
    return Bench(scan_ms).ready()


class A_NormalCycles(unittest.TestCase):
    def test_A1_power_up_goes_home_then_ready(self):
        b = Bench()
        b.run(1000)
        self.assertEqual(b.trace, [0, 10])
        self.assertTrue(b.io.DQ_StartLamp)

    def test_A2_lm12_ok(self):
        b = ready_bench()
        rec = b.test_part()
        self.assertEqual(b.trace, [0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100])
        self.assertTrue(b.io.DQ_LampGreen)
        self.assertTrue(rec.isOk)
        self.assertEqual(rec.reason, 0)
        self.assertEqual(rec.variantName, 'LM-12')
        self.assertAlmostEqual(rec.u, 12.0, delta=0.01)
        self.assertAlmostEqual(rec.i, 0.35, delta=0.001)
        self.assertAlmostEqual(rec.lux, 1000.0, delta=1.0)
        # 2.6 s of travel and wait time plus a few 10 ms scans per step change
        self.assertTrue(2600 <= rec.cycleTime <= 2800, rec.cycleTime)

    def test_A3_part_removed_clears_serial(self):
        b = ready_bench()
        b.test_part()
        b.sim.partIn = False
        b.scan(2)
        self.assertEqual(b.step, 10)
        self.assertEqual(b.hmi.serial, '')

    def test_A4_lm24_ok(self):
        b = ready_bench()
        b.hmi.variantNo = 2
        rec = b.test_part()
        self.assertTrue(rec.isOk)
        self.assertEqual(rec.variantName, 'LM-24')
        self.assertAlmostEqual(rec.u, 24.0, delta=0.01)
        self.assertAlmostEqual(rec.i, 0.185, delta=0.001)
        self.assertAlmostEqual(rec.lux, 1125.0, delta=1.0)

    def test_A5_same_serial_is_retest_fpy_unchanged(self):
        b = ready_bench()
        b.test_part('SN-7')
        b.clear()
        fpy, first = b.hmi.fpy, b.hmi.firstTested
        rec = b.test_part('SN-7')
        self.assertTrue(rec.isOk and rec.retest)
        self.assertEqual((b.hmi.fpy, b.hmi.firstTested, b.hmi.total), (fpy, first, 2))

    def test_A6_no_serial_warning_f08(self):
        b = ready_bench()
        b.start(serial='')
        b.run(200)
        self.assertEqual((b.step, b.hmi.warning), (10, 8))

    def test_A7_supply_off_warning_f05(self):
        b = ready_bench()
        b.sim.fSupplyOff = True
        b.start()
        b.run(200)
        self.assertEqual((b.step, b.hmi.warning), (10, 5))

    def test_A8_guard_open_or_no_part_nothing_happens(self):
        b = ready_bench()
        b.sim.guardOpen = True
        b.start()
        b.run(200)
        self.assertEqual((b.step, b.hmi.warning), (10, 0))
        b.sim.guardOpen = False
        b.start(part=False)
        b.run(200)
        self.assertEqual((b.step, b.hmi.warning), (10, 0))

    def test_A9_variant_change_during_test_has_no_effect(self):
        b = ready_bench()
        b.start()
        b.until(lambda: b.step == 50)
        b.hmi.variantNo = 2
        b.until(lambda: b.step in (100, 110))
        self.assertTrue(b.hmi.last.isOk)
        self.assertEqual(b.hmi.last.variantName, 'LM-12')
        self.assertAlmostEqual(b.hmi.last.u, 12.0, delta=0.01)


class B_NokParts(unittest.TestCase):
    def nok(self, **bits):
        b = ready_bench()
        b.fault_bits(**bits)
        rec = b.test_part()
        self.assertEqual(b.step, 110)
        self.assertFalse(rec.isOk)
        return b, rec

    def test_B1_short_power_off_at_once(self):
        b = ready_bench()
        b.sim.fLedShort = True
        b.start()
        b.until(lambda: b.step == 40)
        powered = 0
        while b.step not in (110, 900):
            powered += b.io.DQ_TestPower
            b.scan()
        self.assertEqual(powered, 1)        # the scan that switched it on
        self.assertNotIn(50, b.trace)
        self.assertEqual((b.hmi.last.reason, b.hmi.warning), (1, 6))
        self.assertAlmostEqual(b.hmi.last.i, 1.8, delta=0.001)

    def test_B10_hard_short_3A(self):
        b = ready_bench()
        b.sim.fLedHardShort = True
        b.start()
        b.until(lambda: b.step == 40)
        self.assertEqual(b.io.AI_Current, 0)
        b.scan()
        self.assertEqual((b.step, b.io.DQ_TestPower), (60, False))
        b.until(lambda: b.step in (110, 900))
        self.assertEqual((b.step, b.hmi.fault, b.hmi.warning), (110, 0, 6))
        self.assertEqual((b.hmi.last.reason, b.hmi.last.isOk), (1, False))

    def test_B2_volt_low(self):
        _, rec = self.nok(fVoltLow=True)
        self.assertEqual(rec.reason, 2)
        self.assertAlmostEqual(rec.u, 10.8, delta=0.01)

    def test_B3_volt_high(self):
        _, rec = self.nok(fVoltHigh=True)
        self.assertEqual(rec.reason, 3)
        self.assertAlmostEqual(rec.u, 13.2, delta=0.01)

    def test_B4_led_open(self):
        _, rec = self.nok(fLedOpen=True)
        self.assertEqual((rec.reason, rec.i, rec.lux), (4, 0.0, 0.0))

    def test_B5_current_high(self):
        _, rec = self.nok(fCurrentHigh=True)
        self.assertEqual(rec.reason, 5)
        self.assertAlmostEqual(rec.i, 0.46, delta=0.001)

    def test_B6_dim(self):
        _, rec = self.nok(fLedDim=True)
        self.assertEqual(rec.reason, 6)
        self.assertAlmostEqual(rec.lux, 480.0, delta=1.0)

    def test_B7_first_failing_check_wins(self):
        _, rec = self.nok(fVoltLow=True, fLedDim=True)
        self.assertEqual(rec.reason, 2)

    def test_B8_lamps_and_reject_box(self):
        b, _ = self.nok(fLedOpen=True)
        yellow = set()
        for _ in range(100):
            b.scan()
            self.assertTrue(b.io.DQ_LampRed and b.io.DQ_RejectUnlock)
            yellow.add(b.io.DQ_LampYellow)
        self.assertEqual(yellow, {True, False})
        b.run(5000)
        self.assertEqual(b.step, 110)
        b.press('putInReject')
        self.assertEqual(b.step, 10)

    def test_B11_slot_before_part_out_does_not_count(self):
        b, _ = self.nok(fLedOpen=True)
        b.st.force = {'DI_RejectSlot': True}       # a hand in the slot, part still in place
        b.scan(3)
        b.st.force = {}
        b.scan()
        b.sim.partIn = False
        b.run(1000)
        self.assertEqual(b.step, 110)
        b.press('putInReject')
        self.assertEqual(b.step, 10)

    def test_B9_reject_missed_horn_and_reset(self):
        b, _ = self.nok(fLedOpen=True, fRejectMissed=True)
        b.press('putInReject')
        self.assertFalse(b.sim.partIn)
        b.run(29000)
        self.assertFalse(b.io.DQ_Horn)
        b.until(lambda: b.io.DQ_Horn, ms=2000)
        self.assertEqual((b.step, b.hmi.warning), (110, 9))
        b.press('reset')
        self.assertFalse(b.io.DQ_Horn)
        self.assertEqual(b.hmi.warning, 0)
        t = b.until(lambda: b.io.DQ_Horn, ms=31000)
        self.assertTrue(29900 <= t <= 30200, t)
        b.sim.fRejectMissed = False
        b.sim.partIn = True
        b.scan()
        b.press('putInReject')
        self.assertEqual((b.step, b.io.DQ_Horn, b.hmi.warning), (10, False, 0))


class C_Faults(unittest.TestCase):
    def test_C1_C2_C3_estop(self):
        b = ready_bench()
        b.start()
        b.until(lambda: b.step == 50)
        b.sim.estop = True
        b.scan()
        self.assertEqual((b.step, b.hmi.fault), (900, 1))
        self.assertFalse(any(getattr(b.io, q) for q in MOVING))
        red = set()
        for _ in range(150):
            b.scan()
            red.add(b.io.DQ_LampRed)
        self.assertEqual(red, {True, False})
        b.press('reset')                                          # C2
        self.assertEqual(b.step, 900)
        b.sim.estop = False
        b.scan()
        b.press('reset')                                          # C3
        self.assertEqual(b.trace[-3:], [900, 0, 10])

    def test_C4_guard_open(self):
        b = ready_bench()
        b.start()
        b.until(lambda: b.step == 50)
        b.sim.guardOpen = True
        b.scan()
        self.assertEqual((b.step, b.hmi.fault, b.io.DQ_TestPower), (900, 2, False))

    def test_C5_clamp_stuck_f03_after_2s(self):
        b = ready_bench()
        b.sim.fClampStuck = True
        b.start()
        b.until(lambda: b.step == 20)
        t = b.until(lambda: b.step == 900)
        self.assertEqual(b.hmi.fault, 3)
        self.assertTrue(2000 < t <= 2050, t)

    def test_C6_pins_stuck_f04_after_2s(self):
        b = ready_bench()
        b.sim.fPinsStuck = True
        b.start()
        b.until(lambda: b.step == 30)
        t = b.until(lambda: b.step == 900)
        self.assertEqual(b.hmi.fault, 4)
        self.assertTrue(2000 < t <= 2050, t)

    def test_C7_C8_broken_wire_f07_no_record(self):
        for bit in ('fCurrentWire', 'fLightWire'):
            with self.subTest(bit=bit):
                b = ready_bench()
                setattr(b.sim, bit, True)
                b.start()
                powered = False
                while b.step not in (100, 110, 900):
                    b.scan()
                    powered |= b.io.DQ_TestPower
                self.assertEqual((b.step, b.hmi.fault, b.trace[-2]), (900, 7, 20))
                self.assertFalse(powered)
                self.assertEqual((b.hmi.total, b.st.Results.stored), (0, 0))

    def test_C16_wire_break_while_measuring_gives_nok_and_f07(self):
        b = ready_bench()
        b.start()
        b.until(lambda: b.step == 50)
        b.sim.fCurrentWire = True
        b.scan()
        self.assertEqual((b.step, b.io.DQ_TestPower, b.hmi.warning), (60, False, 6))
        b.until(lambda: b.step == 900)
        self.assertEqual((b.trace[-2], b.hmi.fault, b.hmi.total), (70, 7, 0))
        b.scan(3)
        b.press('reset')
        b.until(lambda: b.step == 110, ms=1000)       # wire still broken
        self.assertEqual(b.trace[-3:], [0, 90, 110])
        self.assertEqual((b.hmi.total, b.hmi.last.reason, b.hmi.last.isOk), (1, 1, False))
        b.press('putInReject')
        self.assertEqual(b.step, 10)

    def test_C17_wire_break_in_step_30_before_power(self):
        b = ready_bench()
        b.start()
        b.until(lambda: b.step == 30)
        b.sim.fCurrentWire = True
        b.scan()
        self.assertEqual((b.step, b.hmi.fault, b.io.DQ_TestPower), (900, 7, False))
        b.sim.fCurrentWire = False
        b.scan(3)
        b.press('reset')
        b.ready()
        rec = b.test_part()                             # repaired wire: tested again
        self.assertTrue(rec.isOk)
        self.assertEqual(b.hmi.total, 1)

    def test_C9_part_removed_in_every_step_20_to_80(self):
        for step in (20, 30, 40, 50, 60, 70, 80):
            with self.subTest(step=step):
                b = ready_bench()
                b.start()
                b.until(lambda: b.step == step)
                b.sim.partIn = False
                b.scan()
                self.assertEqual((b.step, b.hmi.fault), (900, 10))

    def test_C10_reset_and_retest_writes_one_record(self):
        b = ready_bench()
        b.start('SN-10')
        b.until(lambda: b.step == 40)
        b.sim.guardOpen = True
        b.scan()
        b.sim.guardOpen = False
        b.scan(5)
        b.press('reset')
        b.ready()
        rec = b.test_part('SN-10')
        self.assertTrue(rec.isOk)
        self.assertFalse(rec.retest)
        self.assertEqual((b.hmi.total, b.st.Results.stored), (1, 1))

    def test_C11_estop_in_110_returns_to_110(self):
        b = ready_bench()
        b.sim.fLedOpen = True
        b.test_part()
        b.sim.estop = True
        b.scan(3)
        b.sim.estop = False
        b.scan()
        b.press('reset')
        b.until(lambda: b.step == 110, ms=1000)
        self.assertEqual(b.trace[-3:], [900, 0, 110])
        b.run(1000)
        self.assertEqual(b.step, 110)
        b.press('putInReject')
        self.assertEqual(b.step, 10)
        self.assertEqual(b.hmi.total, 1)

    def test_C12_fault_and_reset_in_same_scan(self):
        b = ready_bench()
        b.start()
        b.until(lambda: b.step == 50)
        b.sim.guardOpen = True
        b.press('reset')
        self.assertEqual((b.step, b.hmi.fault), (900, 2))
        b.run(500)
        self.assertEqual((b.step, b.hmi.fault), (900, 2))
        b.press('reset')
        self.assertEqual((b.trace[-3:], b.hmi.fault), ([900, 0, 10], 0))

    def test_C13_horn_off_in_900(self):
        b = ready_bench()
        b.fault_bits(fLedOpen=True, fRejectMissed=True)
        b.test_part()
        b.until(lambda: b.io.DQ_Horn)
        b.sim.estop = True
        b.scan()
        self.assertEqual(b.step, 900)
        self.assertFalse(b.io.DQ_Horn)


    def test_C14_estop_after_verdict_keeps_record(self):
        b = ready_bench()
        b.sim.fVoltLow = True
        b.start()
        b.until(lambda: b.step == 70)
        b.sim.estop = True
        b.scan()
        b.sim.estop = False
        b.scan(3)
        b.press('reset')
        b.until(lambda: b.step == 110, ms=1000)
        self.assertEqual(b.trace[-4:], [900, 0, 90, 110])
        self.assertEqual((b.hmi.total, b.hmi.last.reason, b.hmi.last.cycleTime), (1, 2, 0))

    def test_C15_clamp_signal_lost_while_powered(self):
        b = ready_bench()
        b.start()
        b.until(lambda: b.step == 40)
        b.sim.fClampStuck = True
        b.scan()
        self.assertEqual((b.step, b.hmi.fault, b.io.DQ_TestPower), (900, 3, False))


class D_StopAndModes(unittest.TestCase):
    def manual_bench(self):
        b = ready_bench()
        b.sim.manual = True
        b.scan()
        self.assertEqual(b.step, 200)
        return b

    def test_D1_stop_in_50_empties_fixture_aborted_record(self):
        b = ready_bench()
        b.test_part('SN-D0')                   # leaves measured values in the block
        b.clear()
        b.start('SN-D1')
        b.until(lambda: b.step == 50)
        b.press('stop')
        self.assertFalse(b.io.DQ_TestPower)
        b.until(lambda: b.step == 10)
        self.assertEqual(b.trace[-7:], [50, 60, 70, 80, 90, 0, 10])
        last = b.hmi.last
        self.assertEqual((last.serial, last.aborted, last.isOk, last.measured),
                         ('SN-D1', True, False, False))
        self.assertEqual((last.u, last.i, last.lux), (0.0, 0.0, 0.0))
        self.assertTrue(1000 < last.cycleTime < 2600, last.cycleTime)
        self.assertEqual((b.hmi.total, b.hmi.abortedCount, b.hmi.fpy, b.hmi.warning),
                         (1, 1, 100.0, 11))
        self.assertEqual(b.st.Results.stored, 2)

    def test_D12_stop_after_measuring_keeps_values(self):
        b = ready_bench()
        b.start()
        b.until(lambda: b.step == 60)
        b.press('stop')
        b.until(lambda: b.step == 10)
        last = b.hmi.last
        self.assertEqual((last.aborted, last.isOk, last.measured), (True, False, True))
        self.assertAlmostEqual(last.u, 12.0, delta=0.01)

    def test_D13_fault_while_leaving_after_stop_no_record(self):
        b = ready_bench()
        b.start()
        b.until(lambda: b.step == 50)
        b.press('stop')
        b.until(lambda: b.step == 70)
        b.sim.guardOpen = True
        b.scan()
        b.sim.guardOpen = False
        b.scan(3)
        b.press('reset')
        b.ready()
        self.assertEqual((b.st.Results.stored, b.hmi.abortedCount), (0, 0))
        b.sim.manual = True                    # manual mode exit writes no record
        b.scan()
        b.hmi.manClamp = True
        b.run(500)
        b.hmi.manPins = True
        b.run(400)
        b.sim.manual = False
        b.until(lambda: b.step == 10)
        self.assertEqual((b.st.Results.stored, b.hmi.abortedCount), (0, 0))

    def test_D2_stop_in_110_waits_for_reject(self):
        b = ready_bench()
        b.sim.fLedOpen = True
        b.test_part()
        b.press('stop')
        b.run(1000)
        self.assertEqual(b.step, 110)
        b.press('putInReject')
        self.assertEqual(b.step, 10)

    def test_D3_manual_in_10(self):
        self.manual_bench()

    def test_D4_pins_refused_with_clamp_open(self):
        b = self.manual_bench()
        b.hmi.manPins = True
        b.scan()
        self.assertFalse(b.hmi.manPins or b.io.DQ_PinsDown)
        b.run(500)
        self.assertTrue(b.io.DI_PinsUp)

    def setup_powered(self):
        b = self.manual_bench()
        b.hmi.manPower = True
        b.scan()
        self.assertFalse(b.hmi.manPower)
        b.hmi.manClamp = True
        b.run(500)
        b.hmi.manPower = True
        b.scan()
        self.assertFalse(b.hmi.manPower)
        b.hmi.manPins = True
        b.run(400)
        b.hmi.manPower = True
        b.scan()
        self.assertTrue(b.io.DQ_TestPower)
        return b

    def test_D5_power_only_with_clamp_pins_guard(self):
        self.setup_powered()

    def test_D6_guard_open_drops_power(self):
        b = self.setup_powered()
        b.sim.guardOpen = True
        b.scan()
        self.assertFalse(b.io.DQ_TestPower or b.hmi.manPower)

    def test_D14_short_in_manual_switches_power_off(self):
        for bit in ('fLedShort', 'fLedHardShort'):
            with self.subTest(bit):
                b = self.setup_powered()
                b.sim.partIn = True
                b.run(100)
                self.assertTrue(b.io.DQ_TestPower)
                setattr(b.sim, bit, True)
                b.scan()
                self.assertFalse(b.io.DQ_TestPower or b.hmi.manPower)
                self.assertEqual((b.hmi.warning, b.step), (6, 200))

    def test_D7_clamp_waits_for_pins_up(self):
        b = self.setup_powered()
        b.hmi.manClamp = False
        b.hmi.manPins = False
        while not b.io.DI_PinsUp:
            self.assertTrue(b.io.DQ_ClampClose)
            b.scan()
        b.scan()
        self.assertFalse(b.io.DQ_ClampClose)

    def test_D8_back_to_auto_with_pins_up(self):
        b = self.manual_bench()
        b.hmi.manClamp = True
        b.run(500)
        b.sim.manual = False
        b.scan()
        self.assertEqual(b.step, 0)
        self.assertFalse(b.hmi.manClamp)
        b.until(lambda: b.step == 10, ms=1000)

    def test_D9_back_to_auto_with_pins_down(self):
        b = self.setup_powered()
        b.sim.manual = False
        b.until(lambda: b.step == 10)
        self.assertEqual(b.trace[-5:], [200, 70, 80, 0, 10])

    def test_D10_stop_after_short_is_ignored(self):
        b = ready_bench()
        b.sim.fLedShort = True
        b.start()
        b.until(lambda: b.step == 60)
        b.sim.stop = True
        b.until(lambda: b.step in (110, 900, 0))
        self.assertEqual((b.step, b.hmi.last.reason), (110, 1))


    def test_D11_stop_after_verdict_waits_for_record(self):
        b = ready_bench()
        b.start()
        b.until(lambda: b.step == 70)
        b.sim.stop = True
        b.until(lambda: b.step in (0, 100, 900))
        self.assertEqual((b.step, b.hmi.total, b.hmi.last.isOk), (100, 1, True))


class E_Data(unittest.TestCase):
    def test_E1_ring_buffer_wraps_after_100(self):
        b = ready_bench()
        for n in range(101):
            b.test_part(f'SN-{n}')
            b.clear()
        r = b.st.Results
        self.assertEqual((r.stored, r.nextIdx), (100, 1))
        self.assertEqual((r.buf[0].serial, r.buf[1].serial), ('SN-100', 'SN-1'))
        # the check looks at the last 100 records only: SN-0 is gone, SN-50 is still there
        self.assertFalse(b.test_part('SN-0').retest)
        b.clear()
        self.assertTrue(b.test_part('SN-50').retest)

    def test_E5_aborted_serial_counts_as_first_test(self):
        b = ready_bench()
        b.start('SN-E5')
        b.until(lambda: b.step == 40)
        b.press('stop')
        b.until(lambda: b.step == 10)
        self.assertEqual(b.hmi.warning, 11)
        rec = b.test_part('SN-E5')
        self.assertEqual(b.hmi.warning, 0)
        self.assertEqual((rec.isOk, rec.retest, b.hmi.firstTested, b.hmi.fpy), (True, False, 1, 100.0))
        b.clear()
        self.assertTrue(b.test_part('SN-E5').retest)
        self.assertEqual((b.hmi.total, b.hmi.abortedCount, b.st.Results.stored), (2, 1, 3))

    def test_E2_new_shift(self):
        b = ready_bench()
        b.test_part()
        b.hmi.newShift = True
        b.scan()
        h = b.hmi
        self.assertEqual((h.total, h.okCount, h.nokCount, h.firstTested, h.firstOk,
                          h.abortedCount, h.fpy, h.newShift), (0, 0, 0, 0, 0, 0, 0.0, False))

    def test_E4_gain_zero_short_still_found(self):
        b = ready_bench()
        b.hmi.calGain[1] = 0.0
        b.sim.fLedShort = True
        b.start()
        b.until(lambda: b.step == 40)
        b.scan()
        self.assertEqual((b.step, b.io.DQ_TestPower, b.hmi.warning), (60, False, 6))

    def test_E3_voltage_gain(self):
        b = ready_bench()
        b.hmi.calGain[0] = 1.1
        rec = b.test_part()
        self.assertEqual(rec.reason, 3)
        self.assertAlmostEqual(rec.u, 13.2, delta=0.01)


def forced_test(variant, raw_u, raw_i, raw_lux, gain=None, offset=None):
    """One test with the analog inputs forced to fixed raw values."""
    b = ready_bench()
    b.hmi.variantNo = variant
    if gain is not None:
        b.hmi.calGain, b.hmi.calOffset = list(gain), list(offset)
    b.st.force = {'AI_Voltage': raw_u, 'AI_Current': raw_i, 'AI_Light': raw_lux}
    b.test_part()
    return b


# Normal raw values of the simulated LED, used where a channel is not under test.
NORMAL = {1: (11059, 4838, 13824), 2: (22118, 2557, 15552)}


class Edge_Limits(unittest.TestCase):
    # raw for the last value that passes and the first that fails, worked out by hand:
    # raw = value / range * 27648, for example 0.30 A -> 4147.2, so 4148 passes, 4147 fails.
    CASES = [  # variant, channel, pass raw, fail raw, reason
        (1, 0, 10507, 10506, 2), (1, 0, 11612, 11613, 3),
        (1, 1, 4148, 4147, 4), (1, 1, 5529, 5530, 5), (1, 2, 11060, 11059, 6),
        (2, 0, 21013, 21012, 2), (2, 0, 23224, 23225, 3),
        (2, 1, 2074, 2073, 4), (2, 1, 3041, 3042, 5), (2, 2, 12442, 12441, 6),
    ]

    def test_raw_either_side_of_each_limit(self):
        for variant, ch, good, bad, reason in self.CASES:
            for raw, expect in ((good, 0), (bad, reason)):
                with self.subTest(variant=variant, channel=ch, raw=raw):
                    vals = list(NORMAL[variant])
                    vals[ch] = raw
                    b = forced_test(variant, *vals)
                    self.assertEqual(b.hmi.last.reason, expect)

    def test_value_exactly_on_each_limit_passes(self):
        # Gain 0 makes the reading equal the offset, so a value can sit exactly on the
        # PLC's own limit. The spec says the limits are inclusive.
        for v in (1, 2):
            rcp = Station().Recipe.v[v]
            limits = [(0, r32(rcp.uNom * r32(0.95))), (0, r32(rcp.uNom * r32(1.05))),
                      (1, rcp.iMin), (1, rcp.iMax), (2, rcp.luxMin)]
            for ch, limit in limits:
                with self.subTest(variant=v, channel=ch, limit=limit):
                    offset = [r32(rcp.uNom), r32((rcp.iMin + rcp.iMax) / 2), rcp.luxMin * 1.25]
                    offset[ch] = limit
                    gain = [0.0, 0.0, 0.0]
                    b = forced_test(v, *NORMAL[v], gain=gain, offset=offset)
                    self.assertEqual(b.hmi.last.reason, 0)

    def test_short_limit_1_5_A(self):
        u, _, lux = NORMAL[1]
        b = forced_test(1, u, RAW_1A5, lux)        # exactly 1.5 A: no short, just I_HIGH
        self.assertEqual((b.hmi.last.reason, b.hmi.warning), (5, 0))
        b = forced_test(1, u, RAW_1A5 + 1, lux)
        self.assertEqual((b.hmi.last.reason, b.hmi.warning), (1, 6))

    def test_wire_break_limits(self):
        u, i, lux = NORMAL[1]
        cases = [  # current raw, light raw, expected fault, expected reason
            (-691, lux, 0, 4), (-692, lux, 7, None),
            (29376, lux, 0, 1),          # 2.125 A is a short, not a broken wire
            (29377, lux, 7, None), (32767, lux, 7, None),
            (i, -691, 0, 6), (i, -692, 7, None),
            (i, 29376, 0, 0), (i, 29377, 7, None), (i, 32767, 7, None)]
        for raw_i, raw_l, fault, reason in cases:
            with self.subTest(current=raw_i, light=raw_l):
                b = forced_test(1, u, raw_i, raw_l)
                self.assertEqual(b.hmi.fault, fault)
                if fault:
                    self.assertEqual((b.step, b.hmi.total), (900, 0))
                else:
                    self.assertEqual(b.hmi.last.reason, reason)


class Edge_Buttons(unittest.TestCase):
    def test_start_and_stop_in_same_scan_does_not_start(self):
        b = ready_bench()
        b.hmi.serial, b.sim.partIn, b.sim.stop = 'SN-1', True, True
        b.press('start')
        b.sim.stop = False
        b.run(3000)
        self.assertEqual(b.trace, [0, 10])
        self.assertEqual(b.hmi.total, 0)

    def test_start_held_down_runs_one_cycle(self):
        b = ready_bench()
        b.hmi.serial, b.sim.partIn, b.sim.start = 'SN-1', True, True
        b.until(lambda: b.step == 100)
        b.sim.partIn = False
        b.scan()
        b.sim.partIn = True
        b.hmi.serial = 'SN-2'
        b.run(5000)
        self.assertEqual((b.step, b.hmi.total), (10, 1))
        b.sim.start = False
        b.scan()
        b.press('start')
        self.assertEqual(b.step, 20)

    def test_reset_held_through_a_fault(self):
        b = ready_bench()
        b.start()
        b.until(lambda: b.step == 40)
        b.sim.reset = True
        b.scan()
        b.sim.guardOpen = True
        b.run(1000)
        b.sim.guardOpen = False
        b.run(1000)
        self.assertEqual(b.step, 900)          # held button is no edge
        b.sim.reset = False
        b.scan()
        b.press('reset')
        self.assertEqual(b.trace[-3:], [900, 0, 10])


def bench_in_step(step, nok=False):
    """A bench that is in the given step, with an OK or a NOK part."""
    b = Bench()
    if step == 0:
        b.scan()
        return b
    b.ready()
    b.sim.fVoltLow = nok
    if step == 200:
        b.sim.manual = True
        b.scan()
    elif step != 10:
        b.start()
        b.until(lambda: b.step == step)
    return b


class Edge_EStopEveryStep(unittest.TestCase):
    # step where the station ends up after E-stop, release and Reset
    AFTER = {0: 10, 10: 10, 20: 10, 30: 10, 40: 10, 50: 10, 60: 10,
             70: None, 80: None, 90: None, 100: 100, 110: 110, 200: 200}

    def test_estop_in_every_step(self):
        for step, after in self.AFTER.items():
            for nok in (False, True):
                if (step, nok) in ((100, True), (110, False)):
                    continue
                with self.subTest(step=step, nok=nok):
                    b = bench_in_step(step, nok)
                    self.assertEqual(b.step, step)
                    b.sim.estop = True
                    b.scan()
                    self.assertEqual((b.step, b.hmi.fault), (900, 1))
                    self.assertFalse(any(getattr(b.io, q) for q in MOVING))
                    b.sim.estop = False
                    b.scan(3)
                    b.press('reset')
                    # a verdict made before the E-stop is stored after homing
                    expect = after if after is not None else (110 if nok else 100)
                    b.until(lambda: b.step == expect, ms=3000)
                    if after is None:
                        self.assertEqual(b.hmi.total, 1)
                        self.assertEqual(b.hmi.last.isOk, not nok)


class Edge_Data(unittest.TestCase):
    def test_variant_invalid_does_not_start(self):
        for v in (0, 3, -1):
            with self.subTest(variant=v):
                b = ready_bench()
                b.hmi.variantNo = v
                b.start()
                b.run(500)
                self.assertEqual(b.step, 10)

    def test_variant_change_while_nok_waits(self):
        b = ready_bench()
        b.sim.fLedOpen = True
        b.test_part()
        b.hmi.variantNo = 2
        b.clear()
        b.sim.fLedOpen = False
        rec = b.test_part('SN-2')
        self.assertEqual((rec.variantName, rec.isOk), ('LM-24', True))

    def test_variant_change_in_manual_while_verdict_waits(self):
        b = ready_bench()
        b.start()
        b.until(lambda: b.step == 70)
        b.sim.estop = True
        b.scan()
        b.sim.estop, b.sim.manual = False, True
        b.scan(3)
        b.press('reset')
        self.assertEqual(b.trace[-2:], [0, 200])
        b.hmi.variantNo = 2
        b.sim.manual = False
        b.until(lambda: b.step == 100, ms=2000)
        self.assertEqual(b.hmi.last.variantName, 'LM-12')

    def test_serial_zero_and_duplicate(self):
        b = ready_bench()
        self.assertFalse(b.test_part('0').retest)
        b.clear()
        self.assertTrue(b.test_part('0').retest)
        b.clear()
        self.assertFalse(b.test_part('00').retest)
        self.assertEqual((b.hmi.firstTested, b.hmi.total), (2, 3))

    def test_fpy_with_no_tests(self):
        b = ready_bench()
        self.assertEqual(b.hmi.fpy, 0.0)
        b.hmi.newShift = True
        b.scan()
        self.assertEqual(b.hmi.fpy, 0.0)

    def test_fpy_counts_first_tests_only(self):
        b = ready_bench()
        b.sim.fLedOpen = True
        b.test_part('X')
        b.clear()
        b.sim.fLedOpen = False
        b.test_part('X')
        b.clear()
        b.test_part('Y')
        self.assertAlmostEqual(b.hmi.fpy, 50.0)

    def test_gain_zero_or_negative_still_finds_short(self):
        for gain in (0.0, -1.0):
            with self.subTest(gain=gain):
                b = ready_bench()
                b.hmi.calGain = [gain, gain, gain]
                b.sim.fLedShort = True
                b.test_part()
                self.assertEqual((b.hmi.last.reason, b.hmi.warning), (1, 6))

    def test_gain_zero_or_negative_fails_good_part(self):
        for gain in (0.0, -1.0):
            with self.subTest(gain=gain):
                b = ready_bench()
                b.hmi.calGain = [gain, 1.0, 1.0]
                self.assertEqual(b.test_part().reason, 2)


class Edge_ScanTimes(unittest.TestCase):
    def test_cycle_at_each_scan_time(self):
        for ms in (1, 10, 50, 100):
            with self.subTest(scan_ms=ms):
                b = ready_bench(ms)
                rec = b.test_part()
                self.assertTrue(rec.isOk)
                # Each of the 8 step changes costs up to 2 scans before the step timer
                # runs, and step 50 takes at most one sample per scan.
                upper = 2100 + max(500, 10 * ms) + 8 * 2 * ms + 2 * ms
                self.assertTrue(2600 <= rec.cycleTime <= upper, (ms, rec.cycleTime))
                b.clear()
                b.sim.fLedShort = True
                self.assertEqual(b.test_part('SN-2').reason, 1)
                b.clear()
                b.sim.fLedShort = False
                b.sim.fClampStuck = True
                b.start('SN-3')
                b.until(lambda: b.step == 20)
                t = b.until(lambda: b.step == 900)
                self.assertTrue(2000 < t <= 2000 + 3 * ms, (ms, t))

    def test_jittered_scan_time(self):
        b = ready_bench()
        rng = random.Random(7)
        b.start()
        while b.step not in (100, 110, 900):
            b.scan(dt=rng.choice((1, 3, 10, 27, 60)))
        self.assertTrue(b.hmi.last.isOk)


class Edge_HomeTimeouts(unittest.TestCase):
    """2 s timeouts on the way out (steps 70, 80) and in step 0. PlantSim has no
    fault for a sensor stuck on "up" or "open", so the input is forced."""

    def stuck(self, tag, step, fault, nok):
        b = ready_bench()
        b.sim.fVoltLow = nok
        b.start()
        b.until(lambda: b.step == step)
        b.st.force[tag] = False
        t = b.until(lambda: b.step == 900)
        self.assertEqual(b.hmi.fault, fault)
        self.assertTrue(2000 < t <= 2050, t)
        # after Reset the fixture is still not home: same fault from step 0
        b.scan(2)
        b.press('reset')
        self.assertEqual(b.step, 0)
        t = b.until(lambda: b.step == 900)
        self.assertEqual(b.hmi.fault, fault)
        self.assertTrue(2000 < t <= 2050, t)
        # sensor repaired: home, then the verdict made in step 60 is stored
        del b.st.force[tag]
        b.scan(2)
        b.press('reset')
        b.until(lambda: b.step in (100, 110), ms=1000)
        self.assertEqual(b.trace[-4:], [900, 0, 90, 110 if nok else 100])
        self.assertEqual((b.hmi.total, b.hmi.last.isOk), (1, not nok))

    def test_pins_not_up_f04_in_70_and_0(self):
        self.stuck('DI_PinsUp', 70, 4, nok=False)

    def test_clamp_not_open_f03_in_80_and_0(self):
        self.stuck('DI_ClampOpen', 80, 3, nok=True)


SEEDS = (11, 22, 33, 44, 55)
SCANS = 20000


def monkey(seed, scans=SCANS):
    """Random operator, HMI and fault injection. Invariants are checked every scan."""
    rng = random.Random(seed)
    b = Bench()
    sim, hmi = b.sim, b.hmi
    faults = ('fLedOpen', 'fLedShort', 'fLedHardShort', 'fLedDim', 'fCurrentHigh', 'fVoltLow', 'fVoltHigh',
              'fCurrentWire', 'fLightWire', 'fClampStuck', 'fPinsStuck', 'fSupplyOff',
              'fRejectMissed')
    seen = set()

    def flip(name, p_on, p_off):
        on = getattr(sim, name)
        if rng.random() < (p_off if on else p_on):
            setattr(sim, name, not on)

    for n in range(scans):
        flip('start', 0.02, 0.3)
        flip('stop', 0.001, 0.05)
        flip('reset', 0.01, 0.3)
        flip('estop', 0.0005, 0.01)
        flip('guardOpen', 0.0005, 0.02)
        flip('manual', 0.0005, 0.003)
        flip('partIn', 0.01, 0.0005)
        flip('putInReject', 0.001 if b.step == 110 else 0.0005, 0.3)
        for f in faults:
            flip(f, 0.0003, 0.004)
        if rng.random() < 0.003:
            hmi.serial = rng.choice(('', 'A', 'B', '0', 'SN-1234567890123456'))
        if rng.random() < 0.001:
            hmi.variantNo = rng.choice((0, 1, 1, 2, 2, 3))
        if rng.random() < 0.03:      # the manual screen writes several commands at once
            hmi.manClamp, hmi.manPins, hmi.manPower = (rng.random() < 0.6 for _ in range(3))
        if rng.random() < 0.0003:
            hmi.newShift = True
        if rng.random() < 0.0005:
            k = rng.randrange(3)
            hmi.calGain[k] = rng.choice((1.0, 1.0, 1.1, 0.9, 0.0, -1.0))
            hmi.calOffset[k] = rng.choice((0.0, 0.0, 0.05, -0.05))
        try:
            b.scan(dt=rng.choice((1, 10, 10, 10, 50)))
        except AssertionError as e:
            raise AssertionError(f'monkey seed {seed}, scan {n}: {e}') from None
        seen.update((b.step, ('F', b.hmi.fault), ('W', b.hmi.warning)))
    return b, seen


class Monkey(unittest.TestCase):
    def test_monkey(self):
        seen, records, faults = set(), 0, 0
        for seed in SEEDS:
            with self.subTest(seed=seed):
                print(f'monkey seed {seed}, {SCANS} scans')
                b, s = monkey(seed)
                seen |= s
                records += b.inv.records
        # the random operator must reach every step and every fault and warning code,
        # or the invariants prove little
        codes = {('F', f) for f in (0, 1, 2, 3, 4, 7, 10)} | {('W', w) for w in (0, 5, 6, 8, 9, 11)}
        self.assertEqual(seen, set(STEPS) | codes)
        self.assertGreater(records, 20)


if __name__ == '__main__':
    unittest.main()
