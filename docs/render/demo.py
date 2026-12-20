"""Renders the demo video frames from docs/render/cycle.json, the trace of the
Python model (make it with docs/render/cycle.py).

    blender -b --factory-startup -P docs/render/demo.py
    blender -b --factory-startup -P docs/render/demo.py -- --start 300 --end 330 --samples 8

Every frame sets the scene from the trace row at that time (station.apply)
and renders it to docs/render/frames/f0000.png, 1920 x 1080, 30 fps. Frames
that exist are skipped, so a stopped render can go on. The caption strip is
part of the scene, fixed in front of the camera.
"""
import argparse
import bisect
import os
import sys
import time

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import station as S  # noqa: E402

FPS, W, H, STRIP_H = 30, 1920, 1080, 150
FRAMES = os.path.join(S.HERE, "frames")
WIDE = (Vector((1.45, -2.5, 2.2)), Vector((0.02, 0.02, 1.15)), 50.0)
CLOSE = (Vector((S.FX + 0.12, -0.17, 1.10)), Vector((S.FX, S.FY, 0.95)), 24.0)
K = 0.004          # strip distance = K * lens, so its size in the picture stays fixed


def smooth(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def camera_at(t, ev):
    """0 = wide, 1 = close-up. In while the door is open for part 1, out when
    it is open for the NOK part, 2.5 s each way."""
    k = smooth((t - ev["cam_in"]) / 2500) - smooth((t - ev["cam_out"]) / 2500)
    loc = WIDE[0].lerp(CLOSE[0], k)
    target = WIDE[1].lerp(CLOSE[1], k)
    return loc, target, WIDE[2] + (CLOSE[2] - WIDE[2]) * k


def strip_mat(col):
    m = S.screen_mat(col).copy()
    m.name = "strip_" + col
    m.cycles.emission_sampling = "NONE"
    return m


def overlay(ob):
    """Seen by the camera only: no light, no shadow, no reflection."""
    for attr in ("visible_diffuse", "visible_glossy", "visible_transmission",
                 "visible_volume_scatter", "visible_shadow"):
        setattr(ob, attr, False)
    return ob


class Strip:
    """Caption strip as on the Sortierband demo: light grey, dark text, a
    status box that turns red only for an abnormal state."""

    def __init__(self, cam):
        self.g = S.group((0, 0, 0), parent=cam)
        self.w = 36 * K                         # strip width in camera space
        self.mats = {c: strip_mat(c) for c in ("DCDCDC", "4A4A4A", "1A1A1A", "C4C4C4",
                                                "B0231B", "F2F2F2")}
        self.rect(0, 0, W, STRIP_H, "DCDCDC", 0)
        self.rect(0, STRIP_H, W, STRIP_H + 3, "4A4A4A", 0)
        self.chip = self.rect(W - 40 - 420, 32, W - 40, STRIP_H - 32, "C4C4C4", 0.0001)
        self.title = self.say(40, 100, 40)
        self.info = self.say(40, 42, 30, "4A4A4A")
        self.chip_text = self.say(W - 40 - 210, STRIP_H / 2, 38, align="CENTER", lift=0.0002)

    def xy(self, xp, yp):
        return ((xp / W - 0.5) * self.w, (yp / H - 0.5) * self.w * H / W)

    def rect(self, x0, y0, x1, y1, col, lift):
        (a, b), (c, d) = self.xy(x0, y0), self.xy(x1, y1)
        ob = S.box((a, b, lift), (c, d, lift + 1e-5), self.mats[col], "strip", parent=self.g)
        return overlay(ob)

    def say(self, xp, yp, px, col="1A1A1A", align="LEFT", lift=0.0001):
        ob = S.text("", (*self.xy(xp, yp), lift + 2e-5), px / W * self.w,
                    self.mats[col], align, parent=self.g)
        return overlay(ob)

    def show(self, lens, t, r, note):
        self.g.location.z = -K * lens
        step = r["step"]
        line = f"Step {step}  {S.STEP_NAMES[step]}"
        self.title.data.body = line + (f"      {note}" if note else "")
        self.info.data.body = (f"t {t / 1000:4.1f} s      U {r['u']:.2f} V    I {r['i']:.3f} A    "
                               f"E {r['lux']:.0f} lx      Python model of the SCL, not the real PLC")
        word, bad = {0: ("HOME", False), 10: ("READY", False), 100: ("OK", False),
                     900: ("FAULT", True)}.get(step, ("RUN", False))
        if step == 110:
            word, bad = "NOK  " + S.REASONS[r["last"][2]], True
        self.chip_text.data.body = word
        self.chip.data.materials[0] = self.mats["B0231B" if bad else "C4C4C4"]
        self.chip_text.data.materials[0] = self.mats["F2F2F2" if bad else "1A1A1A"]


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--end", type=int)
    ap.add_argument("--every", type=int, default=1)
    ap.add_argument("--samples", type=int, default=16)
    args = ap.parse_args(argv)

    S.build()
    trace = S.load_trace()
    rows, notes, ev = trace["rows"], trace["notes"], trace["events"]
    times, note_times = [r["t"] for r in rows], [n[0] for n in notes]
    S.setup_render(args.samples)
    sc = bpy.context.scene
    sc.render.resolution_x, sc.render.resolution_y = W, H
    sc.render.use_persistent_data = True
    cd = bpy.data.cameras.new("cam_video")
    cd.sensor_width = 36
    cd.clip_start = 0.02
    cam = S.link(bpy.data.objects.new("cam_video", cd), None)
    sc.camera = cam
    strip = Strip(cam)

    os.makedirs(FRAMES, exist_ok=True)
    last = ev["end"] * FPS // 1000
    end = last if args.end is None else min(args.end, last)
    t0 = time.time()
    done = 0
    for f in range(args.start, end + 1, args.every):
        path = os.path.join(FRAMES, f"f{f:04d}.png")
        if os.path.exists(path):
            continue
        t = f * 1000 / FPS
        r = rows[bisect.bisect_right(times, t) - 1]
        note = notes[bisect.bisect_right(note_times, t) - 1][1]
        loc, target, lens = camera_at(t, ev)
        cam.location = loc
        cam.rotation_euler = (target - loc).to_track_quat("-Z", "Y").to_euler()
        cd.lens = lens
        S.apply(r)
        strip.show(lens, t, r, note)
        sc.render.filepath = path
        bpy.ops.render.render(write_still=True)
        done += 1
        print(f"frame {f}/{end}  step {r['step']}  {(time.time() - t0) / done:.1f} s/frame")
    print(f"{done} frames in {time.time() - t0:.0f} s")


main()
