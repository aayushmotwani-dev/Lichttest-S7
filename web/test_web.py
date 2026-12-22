"""The replay page must show what the model computes. Run from the repo root:
python -B -m unittest discover -s web
"""
import json
import re
import unittest

import build

PAGE = json.loads(re.search(r'const PAGE=(.*);\n', (build.WEB / 'index.html').read_text(encoding='utf-8')).group(1))
RUNS = {s['name'][1]: s for s in PAGE['scenarios']}
TAG = {row[0]: j for j, row in enumerate(PAGE['tags'])}


class TestWeb(unittest.TestCase):
    def test_files_match_a_fresh_model_run(self):
        self.assertEqual(build.stale(build.build()), [])

    def test_normal_cycle(self):
        rcp = build.Station().Recipe.v[1]
        powered = [f for f in RUNS['Normal cycle']['frames'] if f[0] == 50]
        self.assertTrue(powered)
        for f in powered:
            self.assertEqual((f[8], f[9]), (round(rcp.uNom, 2), round((rcp.iMin + rcp.iMax) / 2, 3)))
            self.assertGreaterEqual(f[10], rcp.luxMin)
        self.assertEqual(RUNS['Normal cycle']['verdict'], 'OK')

    def test_dim_led_is_rejected(self):
        run = RUNS['Dim LED']
        lux = {f[10] for f in run['frames'] if f[0] == 50}
        self.assertTrue(lux and max(lux) < build.Station().Recipe.v[1].luxMin)
        self.assertEqual(run['verdict'], 'NOK LUX_LOW')
        self.assertTrue(any(f[14][TAG['DI_RejectSlot']] for f in run['frames']))

    def test_estop_switches_power_off(self):
        stopped = [f for f in RUNS['E-stop']['frames'] if f[0] == 900]
        self.assertTrue(stopped)
        for f in stopped:
            self.assertEqual((f[1], f[7], f[14][TAG['DQ_TestPower']]), (1, 0, 0))

    def test_every_shown_step_and_code_has_text(self):
        for run in PAGE['scenarios']:
            for f in run['frames']:
                self.assertEqual(f[7], f[14][TAG['DQ_TestPower']])
                self.assertIn(str(f[0]), PAGE['steps'])
                for code in {f[1], f[2]} - {0}:
                    level, de, en = PAGE['faults'][str(code)]
                    self.assertTrue(de and en and level in ('alarm', 'warn', 'info'))

    def test_page_is_offline_and_plain(self):
        files = [build.WEB / 'index.html', *(build.WEB / 'src').glob('*'), build.ROOT / 'WEB-HANDOVER.md']
        for path in files:
            text = path.read_text(encoding='utf-8')
            self.assertNotRegex(text, '[\u2013\u2014]', path.name)
        self.assertNotRegex((build.WEB / 'index.html').read_text(encoding='utf-8'), r'(src|href)="(https?:)?//')


if __name__ == '__main__':
    unittest.main()
