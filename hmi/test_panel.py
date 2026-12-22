"""Integration checks with the real station model. No browser required.
From the repo root: python -B -m unittest discover -s hmi
"""
import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from server import Panel  # noqa: E402


class TestPanel(unittest.TestCase):
    def setUp(self):
        self.p = Panel()
        self.until(10)

    def send(self,cmd,value=None,serial='T-1'):
        return self.p.command(dict(cmd=cmd,value=value,serial=serial),self.p.key)

    def until(self,step):
        for _ in range(500):
            if self.p.st.Hmi.stepNo==step:
                return
            self.p.scan()
        self.fail(f'Expected {step}, got {self.p.st.Hmi.stepNo}')

    def test_dim_and_retest(self):
        self.send('case','fLedDim')
        self.send('start',1)
        self.until(110)
        self.assertEqual(self.p.records[0]['code'],'LUX_LOW')
        self.assertAlmostEqual(self.p.records[0]['lux'],480,delta=.1)
        with self.assertRaises(ValueError):
            self.send('start',1)
        self.send('putInReject')
        self.until(10)
        self.send('load')
        self.send('clear')
        self.send('start',1)
        self.until(100)
        self.assertTrue(self.p.records[0]['retest'])
        self.assertEqual(self.p.st.Hmi.fpy,0)
        self.assertEqual(self.p.st.Hmi.total,2)
        self.assertIn(b'LUX_LOW',self.p.export())
        self.send('remove')
        self.send('shift')
        self.assertEqual(self.p.st.Hmi.total,0)
        self.assertEqual(len(self.p.records),2)

    def test_abort(self):
        self.send('start',2)
        self.until(50)
        self.send('stop')
        self.until(10)
        self.assertEqual(self.p.records[0]['verdict'],'ABORTED')
        self.assertFalse(self.p.records[0]['measured'])
        self.assertEqual(self.p.st.Hmi.total,0)
        self.send('start',2)
        self.until(100)
        self.assertFalse(self.p.records[0]['retest'])
        self.assertEqual(self.p.records[0]['variantName'],'LM-24')

    def test_alarm_and_recovery(self):
        self.send('case','fLightWire')
        self.send('start',1)
        self.until(900)
        self.send('ack')
        self.assertTrue(self.p.active[7]['ack'])
        self.send('clear')
        for _ in range(5):
            self.p.scan()
        self.send('reset')
        self.until(10)
        self.assertFalse(self.p.records)
        self.assertTrue(self.p.alarms[0]['end'])

    def test_recovery_after_verdict(self):
        self.send('case','fVoltLow')
        self.send('start',1)
        self.until(70)
        self.send('estop',True)
        self.until(900)
        self.send('estop',False)
        self.p.scan()
        self.send('reset')
        self.until(110)
        self.assertEqual(len(self.p.records),1)
        self.assertEqual(self.p.records[0]['code'],'U_LOW')

    def test_manual(self):
        with self.assertRaises(PermissionError):
            self.p.command({'cmd':'manual','value':True})
        self.send('manual',True)
        self.until(200)
        with self.assertRaises(ValueError):
            self.send('manPower',True)
        self.send('manClamp',True)
        for _ in range(45):
            self.p.scan()
        self.send('manPins',True)
        for _ in range(35):
            self.p.scan()
        self.send('manPower',True)
        self.assertTrue(self.p.st.io.DQ_TestPower)
        self.send('guardOpen',True)
        self.assertFalse(self.p.st.io.DQ_TestPower)
        with self.assertRaises(ValueError):
            self.send('cal',[1,1,1,0,1,0])

    def test_inputs(self):
        for serial in ['','=1+2','<script>','x'*21]:
            with self.assertRaises(ValueError):
                self.send('start',1,serial)
        with self.assertRaises(ValueError):
            self.send('inject','manual')

    def test_interlocks(self):
        with self.assertRaises(ValueError):
            self.send('putInReject')
        self.send('case','fLedDim')
        self.send('start',1)
        self.until(110)
        with self.assertRaises(ValueError):
            self.send('remove')
        with self.assertRaises(ValueError):
            self.send('start',1)


class TestPanelText(unittest.TestCase):
    """The panel uses the step names of docs/03-sequence.md and the alarm texts of docs/05-hmi.md."""
    ui = (HERE / 'ui.js').read_text(encoding='utf-8')

    def test_step_names(self):
        doc = dict(re.findall(r'^\| (\d+) \| ([^|]+?) \|', (HERE.parent / 'docs/03-sequence.md').read_text(encoding='utf-8'), re.M))
        names = dict(re.findall(r"(\d+):'[^'|]*\|([^']*)'", self.ui.split('const steps={')[1].split('};')[0]))
        self.assertEqual(names, doc)

    def test_alarm_texts(self):
        doc = re.findall(r'^\| F(\d+) \| [^|]+ \| ([^|]+?) \|', (HERE.parent / 'docs/05-hmi.md').read_text(encoding='utf-8'), re.M)
        alarms = re.findall(r"'[^'|]*\|([^']*)'", self.ui.split('const alarms=[')[1].split('];')[0])
        for code, text in doc:
            self.assertTrue(alarms[int(code)].startswith(text + '.'), code)


if __name__=='__main__':
    unittest.main()
