"""Records three runs of the Python station model and writes the replay page.

python -B web/build.py          writes web/index.html and web/data/*.csv
python -B web/build.py --check  fails if any of them differs from a fresh run

The page only replays the recorded frames. Commands go through hmi/server.py,
so the runs obey the same interlocks as the operator panel. Step names and
alarm texts are read from hmi/ui.js, alarm classes from docs/05-hmi.md and
addresses from docs/02-io-list.md, so the page uses the panel's words.
"""
import csv
import hashlib
import io
import json
import re
import sys
from pathlib import Path

WEB = Path(__file__).resolve().parent
ROOT = WEB.parent
NAME = 'Lichttest-S7'
sys.path.insert(0, str(ROOT / 'hmi'))
from server import Panel  # noqa: E402  (server.py puts sim/ on the path)
from lichttest_model import STEPS, PlantSim, Station  # noqa: E402

T_GUARD = 400  # ms, display only: the model has no guard door travel time
LEVEL = {'Alarm': 'alarm', 'Warning': 'warn', 'Message': 'info'}


def csv_text(rows):
    out = io.StringIO()
    csv.writer(out, delimiter=';', lineterminator='\n').writerows(rows)
    return out.getvalue()


def tags():
    """Tag list from docs/02-io-list.md; every DI_/DQ_/AI_ symbol in plc/ must be in it."""
    entries = {}
    for line in (ROOT / 'docs/02-io-list.md').read_text(encoding='utf-8-sig').splitlines():
        cells = [c.strip() for c in line.split('|')]
        if len(cells) < 4 or not re.fullmatch(r'[IQ](?:W\d+|\d+\.[0-7])', cells[1]) or cells[2] in ('', '-'):
            continue
        addr, name, comment = cells[1:4]
        if name in entries or addr in [a for a, _ in entries.values()]:
            raise ValueError('Duplicate in io list: ' + line)
        entries[name] = (addr, comment)
    scl = '\n'.join(f.read_text(encoding='utf-8-sig') for f in sorted((ROOT / 'plc').glob('*.*')))
    symbols = set(re.findall(r'"((?:DI|DQ|AI)_\w+)"', scl))
    if symbols != set(entries):
        raise ValueError(f'io list and SCL differ: {sorted(symbols ^ set(entries))}')
    return [[n, 'Int' if a.startswith('IW') else 'Bool', '%' + a, c] for n, (a, c) in entries.items()]


def sources():
    # Hash with LF line ends, as stored in Git, so the sums match on every checkout.
    return [[NAME, i, f.name, hashlib.sha256(f.read_bytes().replace(b'\r\n', b'\n')).hexdigest(), 'Pending', 'Pending']
            for i, f in enumerate(sorted((ROOT / 'plc').glob('*.*')), 1)]


def panel_text():
    ui = (ROOT / 'hmi/ui.js').read_text(encoding='utf-8')
    steps = {int(n): [de, en] for n, de, en in
             re.findall(r"(\d+):'([^'|]*)\|([^']*)'", ui.split('const steps={')[1].split('};')[0])}
    alarms = [s.split('|') for s in re.findall(r"'([^']*)'", ui.split('const alarms=[')[1].split('];')[0])]
    levels = {int(code): LEVEL[cls.split()[0]] for code, cls in
              re.findall(r'^\| F(\d+) \| (\w[\w ()]*?) \|', (ROOT / 'docs/05-hmi.md').read_text(encoding='utf-8'), re.M)}
    if set(steps) != set(STEPS) or set(levels) != set(range(1, len(alarms))):
        raise ValueError('Step names or alarm texts do not cover the model')
    return steps, {code: [levels[code], *alarms[code]] for code in levels}


def travel(old, on, ms):
    return round(max(0.0, min(1.0, old + (1 if on else -1) * 50 / ms)), 4)


def record(case, tag_names):
    """One run, sampled every 50 ms (5 scans). Commands are sent at fixed frames."""
    p = Panel()

    def send(cmd, value=None):
        p.command(dict(cmd=cmd, value=value, serial='DEMO-1'))

    for _ in range(100):
        p.scan()
    send('guardOpen', True)
    for _ in range(10):
        p.scan()
    if case == 'dim':
        send('case', 'fLedDim')
    frames, clamp, pins, guard, reject, estop_step = [], 0.0, 0.0, 1.0, None, None
    for i in range(121):
        if i == 8:
            send('guardOpen', False)
        if i == 20:
            send('start', 1)
        if i == 42 and case == 'stop':
            estop_step = p.st.Hmi.stepNo
            send('estop', True)
        if i == 88 and case != 'stop':
            send('guardOpen', True)
        if i == 99 and case == 'ok':
            send('remove')
        if i == 99 and case == 'dim':
            send('putInReject')
            reject = i
        for _ in range(5):
            p.scan()
        st, h = p.st.io, p.st.Hmi
        clamp = travel(clamp, st.DQ_ClampClose, PlantSim.T_CLAMP)
        pins = travel(pins, st.DQ_PinsDown, PlantSim.T_PINS)
        guard = travel(guard, not st.DI_GuardClosed, T_GUARD)
        frames.append([h.stepNo, h.fault, h.warning, clamp, pins, guard, int(st.DI_PartPresent),
                       int(st.DQ_TestPower), round(h.uNow, 2), round(h.iNow, 3), round(h.luxNow),
                       int(st.DQ_LampGreen), int(st.DQ_LampYellow), int(st.DQ_LampRed),
                       [int(getattr(st, n)) for n in tag_names]])
    return frames, list(p.records), reject, estop_step


def de(x, d):
    return f'{x:.{d}f}'.replace('.', ',')


def build():
    tag_rows = tags()
    names = [r[0] for r in tag_rows]
    steps, faults = panel_text()
    rcp = Station().Recipe.v[1]
    lux_min = round(rcp.luxMin)
    scenarios, accept = [], []
    trace = [['Scenario', 'ms', 'Step', 'Fault', 'Warning', 'V', 'A', 'lx'] + names]
    for case, name in [('ok', ['Normalbetrieb', 'Normal cycle']), ('dim', ['LED zu dunkel', 'Dim LED']),
                       ('stop', ['Not-Halt', 'E-stop'])]:
        frames, records, reject, estop_step = record(case, names)
        goal = {'ok': 100, 'dim': 110, 'stop': 900}[case]
        if goal not in [f[0] for f in frames] or any(f[7] for f in frames if f[0] == 900):
            raise ValueError(f'{case}: step {goal} not reached, or power on in step 900')
        verdict = ' '.join(dict.fromkeys([records[0]['verdict'], records[0]['code']])) if records else ''  # 'OK', 'NOK LUX_LOW'
        if case == 'ok':
            r = records[0]
            hint = [f'{rcp.name}: {de(r["u"], 2)} V, {de(r["i"], 3)} A und {r["lux"]:.0f} lx bei mindestens {lux_min} lx. Ergebnis {verdict}, danach wird das Modul entnommen.',
                    f'{rcp.name}: {r["u"]:.2f} V, {r["i"]:.3f} A and {r["lux"]:.0f} lx against a {lux_min} lx minimum. Verdict {verdict}, then the module is unloaded.']
            accept.append([f'{rcp.name} normal', f'Step 100, {verdict}, {r["u"]:.2f} V, {r["i"]:.3f} A, {r["lux"]:.0f} lx'])
        elif case == 'dim':
            lux = f'{records[0]["lux"]:.0f}'
            hint = [f'{lux} lx liegen unter dem Mindestwert {lux_min} lx. Ergebnis {verdict}. Das Modul kommt in die Ausschussbox.',
                    f'{lux} lx is below the {lux_min} lx minimum. Verdict {verdict}. The module goes into the reject box.']
            accept.append([f'{rcp.name} dim LED', f'Step 110, {verdict}, {lux} lx, part placed in the reject box'])
        else:
            code = next(f[1] for f in frames if f[0] == 900)
            hint = [f'Not-Halt in Schritt {estop_step} ({steps[estop_step][0]}): F{code:02d}, Schritt 900, Prüfspannung aus.',
                    f'E-stop in step {estop_step} ({steps[estop_step][1]}): F{code:02d}, step 900, test power off.']
            accept.append(['E-stop while powered', f'F{code:02d}, step 900, DQ_TestPower = 0'])
        events, seen = [], set()
        for i, f in enumerate(frames):
            if f[0] in (20, 40, 50, 100, 110, 900) and f[0] not in seen:
                seen.add(f[0])
                events.append([i, steps[f[0]]])
        if reject is not None:
            events.append([reject, ['In Ausschussbox', 'Place in reject box']])
        scenarios.append(dict(name=name, hint=hint, events=events, frames=frames, reject=reject,
                              verdict=verdict, variant=rcp.name))
        trace += [[case, 50 * (n + 1), *f[:3], *f[8:11], *f[14]] for n, f in enumerate(frames)]
    page = dict(
        name=NAME, frameMs=50, ioIndex=14, tags=tag_rows, steps=steps, faults=faults, scenarios=scenarios,
        files=[f'data/{NAME}-tags.csv', f'data/{NAME}-trace.csv'],
        views=[['Übersicht', 'Overview'], ['Nahansicht', 'Close-up']],
        title=['LED-Endprüfung', 'LED end-of-line test'],
        lead=['Wiedergabe von drei Abläufen, aufgezeichnet aus dem Python-Modell der SPS-Logik mit 10 ms Zyklus. Keine Verbindung zu einer echten Siemens-SPS.',
              'Replay of three runs recorded from the Python model of the PLC logic with a 10 ms scan. No connection to a real Siemens PLC.'],
        ioNote=['Adressen aus docs/02-io-list.md, gegen die SCL-Quellen in plc/ geprüft. Die Werte kommen aus dem Modell, nicht aus PLCSIM.',
                'Addresses from docs/02-io-list.md, checked against the SCL sources in plc/. The values come from the model, not from PLCSIM.'],
        note=['Erstellt mit web/build.py aus hmi/server.py und sim/lichttest_model.py. Bewegungen sind schematisch. Die SCL-Quellen sind noch nicht in TIA Portal übersetzt.',
              'Built by web/build.py from hmi/server.py and sim/lichttest_model.py. Motion is schematic. The SCL sources have not been compiled in TIA Portal yet.'])
    src = WEB / 'src'
    data = json.dumps(page, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c')
    html = ((src / 'template.html').read_text(encoding='utf-8').replace('@TITLE@', NAME)
            .replace('@GEOMETRY@', (src / 'geometry.js').read_text(encoding='utf-8'))
            .replace('@SCENE@', (src / 'scene.js').read_text(encoding='utf-8'))
            .replace('@PAGE@', data))
    out = WEB / 'data'
    return {
        WEB / 'index.html': html,
        out / f'{NAME}-tags.csv': csv_text([['Name', 'Data type', 'Logical address', 'Comment']] + tag_rows),
        out / f'{NAME}-trace.csv': csv_text(trace),
        out / 'Source-order.csv': csv_text([['Project', 'Order', 'File', 'SHA256 (LF)', 'TIA import', 'Compiled']] + sources()),
        out / 'Acceptance.csv': csv_text([['Project', 'Test', 'Model result', 'TIA result', 'Evidence']]
                                         + [[NAME, *a, 'Pending', ''] for a in accept]),
    }


def stale(files):
    return [p.relative_to(ROOT).as_posix() for p, text in files.items()
            if not p.exists() or p.read_text(encoding='utf-8-sig') != text]


if __name__ == '__main__':
    files = build()
    if '--check' in sys.argv:
        if stale(files):
            sys.exit('Out of date, run python -B web/build.py: ' + ', '.join(stale(files)))
        print(NAME, 'page and data match the model')
    else:
        for path, text in files.items():
            path.write_text(text, encoding='utf-8-sig' if path.suffix == '.csv' else 'utf-8', newline='\n')
        print('Wrote', ', '.join(p.relative_to(ROOT).as_posix() for p in files))
