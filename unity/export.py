"""Records the three Lichttest scenarios (Pass, Dim LED, E-stop) from the
Python model and writes them as Assets/Resources/run0.csv to run2.csv for
the Unity replay.

    python unity/export.py

The model runs through hmi/server.py, so commands obey the same interlocks as
the operator panel. One row every 50 ms (5 scans of 10 ms). The commands come
at the same rows as in the web replay. The column names are the field names
of Station.Frame, so a column can not end up in the wrong field. Only model
signals are written; the twin moves clamp, pins and door from them.
"""
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'hmi'))
from server import Panel  # noqa: E402  (server.py puts sim/ on the path)

IO = {'clampCmd': 'DQ_ClampClose', 'pinsCmd': 'DQ_PinsDown', 'clampClosed': 'DI_ClampClosed',
      'clampOpen': 'DI_ClampOpen', 'pinsDown': 'DI_PinsDown', 'pinsUp': 'DI_PinsUp',
      'power': 'DQ_TestPower', 'green': 'DQ_LampGreen', 'yellow': 'DQ_LampYellow',
      'red': 'DQ_LampRed', 'startLamp': 'DQ_StartLamp', 'unlock': 'DQ_RejectUnlock',
      'horn': 'DQ_Horn', 'guardClosed': 'DI_GuardClosed', 'part': 'DI_PartPresent',
      'slot': 'DI_RejectSlot', 'estopOk': 'DI_EStopOk'}
COLUMNS = ['step', 'fault', 'warning', 'volt', 'amp', 'lux'] + list(IO)


def record(case):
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
    rows = []
    for i in range(121):
        if i == 8:
            send('guardOpen', False)
        if i == 20:
            send('start', 1)
        if i == 42 and case == 'stop':
            send('estop', True)
        if i == 88 and case != 'stop':
            send('guardOpen', True)
        if i == 99 and case == 'ok':
            send('remove')
        if i == 99 and case == 'dim':
            send('putInReject')
        for _ in range(5):
            p.scan()
        io, h = p.st.io, p.st.Hmi
        rows.append([h.stepNo, h.fault, h.warning, round(h.uNow, 2), round(h.iNow, 3),
                     round(h.luxNow)] + [int(getattr(io, t)) for t in IO.values()])
    goal = {'ok': 100, 'dim': 110, 'stop': 900}[case]
    assert goal in [r[0] for r in rows], f'{case}: step {goal} not reached'
    return rows


if __name__ == '__main__':
    for n, case in enumerate(('ok', 'dim', 'stop')):
        path = ROOT / 'unity' / 'Assets' / 'Resources' / f'run{n}.csv'
        with open(path, 'w', newline='') as f:
            w = csv.writer(f, lineterminator='\n')
            w.writerow(COLUMNS)
            w.writerows(record(case))
        print(path.name, 'written')
