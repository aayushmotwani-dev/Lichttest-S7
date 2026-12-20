"""Runs the Python model of the PLC code (sim/lichttest_model.py) through two
parts and writes docs/render/cycle.json for the demo video.

    python docs/render/cycle.py

Part 1 (SN-0001) is a good LM-12 module: verdict OK. Part 2 (SN-0002) is dim
(SimCtrl.fLedDim): verdict NOK LUX_LOW, then it goes into the reject box.
Steps, outputs, inputs and values come from the model, one scan every 10 ms.
The operator moves (door, part, reject flap) and the camera are choreography
written here; the model only sees their effect on the inputs.

A row is written whenever a model value changes from the scan before; the
operator moves are written every 30 ms while they change.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sim"))
from lichttest_model import Station  # noqa: E402

SCAN = 10
st = Station(SCAN)
seq, io, hmi, sim, plant = st.TestSequence_DB, st.io, st.Hmi, st.SimCtrl, st.PlantSim_DB
op = dict(door=0.0, flap=0.0, p1=["tray_a", "tray_a", 0.0], p2=["tray_b", "tray_b", 0.0],
          note="")
FIELDS = ("t", "step", "clamp", "pins", "power", "green", "yellow", "red", "startLamp",
          "unlock", "guard", "part", "slot", "u", "i", "lux", "serial", "last",
          "door", "flap", "p1", "p2")
MODEL = FIELDS[1:FIELDS.index("door")]
rows, notes, events = [], [], {}
t0 = 0


def travel(on_timer, off_timer, cmd, pt):
    """0 = open / up, 1 = closed / down, from the PlantSim timers."""
    if cmd:
        return round(min(on_timer.ET / pt, 1.0), 2)
    return round(1.0 - min(off_timer.ET / pt, 1.0), 2)


def scan():
    t = st.now - t0
    st.scan()
    last = hmi.last
    row = dict(
        t=t, step=seq.stepNo,
        clamp=travel(plant.tClampOn, plant.tClampOff, io.DQ_ClampClose, plant.T_CLAMP),
        pins=travel(plant.tPinsOn, plant.tPinsOff, io.DQ_PinsDown, plant.T_PINS),
        power=io.DQ_TestPower, green=io.DQ_LampGreen, yellow=io.DQ_LampYellow,
        red=io.DQ_LampRed, startLamp=io.DQ_StartLamp, unlock=io.DQ_RejectUnlock,
        guard=io.DI_GuardClosed, part=io.DI_PartPresent, slot=io.DI_RejectSlot,
        u=round(hmi.uNow, 2), i=round(hmi.iNow, 3), lux=round(hmi.luxNow),
        serial=seq.serial if 20 <= seq.stepNo <= 110 else hmi.serial,
        last=[last.serial, last.isOk, last.reason] if last.serial else None,
        door=round(op["door"], 2), flap=round(op["flap"], 2),
        p1=list(op["p1"]), p2=list(op["p2"]))
    # model changes are kept scan by scan, operator moves every 30 ms
    if (not rows or any(row[k] != rows[-1][k] for k in MODEL)
            or (t - rows[-1]["t"] >= 30 and any(row[k] != rows[-1][k] for k in FIELDS[1:]))):
        rows.append(row)
    if not notes or notes[-1][1] != op["note"]:
        notes.append([t, op["note"]])


def smooth(x):
    return x * x * (3 - 2 * x)


def wait(ms, note=""):
    op["note"] = note
    for _ in range(ms // SCAN):
        scan()


def door(target, ms, note):
    op["note"] = note
    start = op["door"]
    sim.guardOpen = True
    n = ms // SCAN
    for k in range(1, n + 1):
        op["door"] = start + (target - start) * smooth(k / n)
        scan()
    sim.guardOpen = op["door"] > 0


def move(part, a, b, ms, note, at_start=None, at=()):
    """Operator carries a part from place a to place b. at: (s, action) pairs."""
    op["note"] = note
    if at_start:
        at_start()
    todo = list(at)
    n = ms // SCAN
    for k in range(1, n + 1):
        s = k / n
        op[part] = [a, b, round(smooth(s), 3)]
        while todo and s >= todo[0][0]:
            todo.pop(0)[1]()
        scan()
    op[part] = [b, b, 0.0]


def press(name, note):
    op["note"] = note
    setattr(sim, name, True)
    scan()
    setattr(sim, name, False)
    scan()


def until(cond, note=""):
    op["note"] = note
    while not cond():
        if st.now > 120000:
            raise RuntimeError(f"stuck in step {seq.stepNo}")
        scan()


def flap_to(v):
    def f():
        assert v == 0 or io.DQ_RejectUnlock, "flap is locked"
        op["flap"] = v
    return f


def part_in(serial, dim):
    def f():
        hmi.serial = serial            # stands in for the barcode scanner
        sim.fLedDim = dim
    return f


def lift_out():
    sim.partIn = False


# power on: home, then ready
until(lambda: seq.stepNo == 10)
rows.clear()
notes.clear()
t0 = st.now                             # the video starts at t = 0 in step 10

for part, slot, serial, dim in (("p1", "tray_a", "SN-0001", False),
                                ("p2", "tray_b", "SN-0002", True)):
    if part == "p1":
        wait(800, "Ready")
        door(1.0, 900, "Operator opens the guard door")
        events["cam_in"] = st.now - t0
        wait(300, "Operator opens the guard door")
    move(part, slot, "fixture", 1400, f"Operator puts module {serial} into the fixture",
         at_start=part_in(serial, dim), at=[(1.0, lambda: setattr(sim, "partIn", True))])
    wait(900 if part == "p1" else 200)
    door(0.0, 900, "Operator closes the door")
    wait(300)
    press("start", "Start")
    until(lambda: seq.stepNo in (100, 110))
    events[f"verdict_{part}"] = st.now - t0
    wait(1500)
    door(1.0, 900, "Operator opens the door")
    if part == "p1":
        move(part, "fixture", slot, 1400, "Operator takes the OK module out", at_start=lift_out)
        until(lambda: seq.stepNo == 10)

events["cam_out"] = st.now - t0
wait(1000, "Operator takes the NOK module out")
move("p2", "fixture", "box", 2000, "Operator drops the NOK module into the reject box",
     at_start=lift_out,
     at=[(0.55, flap_to(1.0)), (0.85, lambda: setattr(sim, "putInReject", True)),
         (0.95, flap_to(0.0))])
sim.putInReject = False
until(lambda: seq.stepNo == 10, "Slot sensor saw the part: ready")
door(0.0, 900, "Operator closes the door")
wait(1200, "Ready for the next module")
events["end"] = st.now - t0

# the run must show what the spec says, or the video would be wrong
verdicts = [r["last"] for r in rows if r["step"] in (100, 110)]
assert verdicts[0][:3] == ["SN-0001", True, 0], verdicts[0]
assert verdicts[-1][:3] == ["SN-0002", False, 6], verdicts[-1]
assert rows[-1]["step"] == 10 and hmi.fault == 0 and hmi.warning == 0
assert hmi.okCount == 1 and hmi.nokCount == 1

out = dict(fields=FIELDS, rows=[[r[k] for k in FIELDS] for r in rows], notes=notes,
           events=events,
           scan_ms=SCAN, T_CLAMP=plant.T_CLAMP, T_PINS=plant.T_PINS)
with open(os.path.join(HERE, "cycle.json"), "w") as f:
    json.dump(out, f, separators=(",", ":"))
print(f"{len(rows)} rows, {events['end'] / 1000:.1f} s, events {events}")
