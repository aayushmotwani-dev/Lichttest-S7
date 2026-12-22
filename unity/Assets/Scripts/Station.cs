using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Text.RegularExpressions;
using UnityEngine;

// Lichttest twin. The station is the Blender model of docs/render/station.py
// (Assets/Station/Lichttest.fbx, made by unity/station_fbx.py). It is moved by
// one row of the Python model trace (replay) or by one CODESYS snapshot
// (Live.cs). The 3D view never invents a PLC state: lamps, power, step and
// faults are the signals as they are. Only the travel of clamp, pins and door
// and the operator's path with the module are animated in between.
public partial class Station : MonoBehaviour
{
    // One 50 ms row. The names are the column names of Resources/run*.csv
    // (unity/export.py), so Load() fails on a missing or unknown column.
    [Serializable]
    public class Frame
    {
        public float step, fault, warning, volt, amp, lux;
        public float clampCmd, pinsCmd, clampClosed, clampOpen, pinsDown, pinsUp, power;
        public float green, yellow, red, startLamp, unlock, horn, guardClosed, part, slot, estopOk;

        public Frame Copy() => (Frame)MemberwiseClone();
    }

    // What the twin draws besides the signals: travel 0..1 of clamp, pins and
    // guard door, and the module on its way to the tray (OK) or the box (NOK).
    public struct Pose
    {
        public float clamp, pins, door, toTray, toBox;   // toTray, toBox: route progress, -1 = not on it
    }

    // Values of the Blender scene, read from Assets/Station/Lichttest.materials.json by BuildTwin.
    [Serializable] public class Rig { public float doorOpenDeg, flapOpenDeg, clampTravel, pinTravel, barU0, barU1; }
    [Serializable] public class Bar { public string name, fmt; public float lo, hi, ok0, ok1; }
    [Serializable] public class StepName { public int step; public string name; }
    [Serializable] public class Lamp { public string name; public float[] on, off; public float emit; }
    [Serializable] public class Finish { public string name; public float[] color, unlit, emit; public float metal, rough, coat, glass; }
    [Serializable] public class Look { public Finish[] materials; public Lamp[] lamps; public Rig rig; public Bar[] bars; public StepName[] steps; }

    // Stroke times of the plant simulation (sim/lichttest_model.py PlantSim, codesys PLC_PRG).
    public const float ClampTime = 0.4f, PinsTime = 0.3f;
    // Display only: the model's guard switch is instant, the door needs some time on screen.
    public const float DoorTime = 0.4f, RouteTime = 1.0f;
    public const float RowSeconds = 0.05f;
    public const float LuxFull = 1000f;   // brightness of a good LM-12 module in the model

    public Look look;
    public Transform model;
    public Material glowMaterial;   // soft additive halo for lit LEDs, made by BuildTwin
    Transform[] halos;

    Transform door, flap, jaw, pins, module, glowAnchor;
    Vector3 jawRest, pinsRest;
    Quaternion doorRest, flapRest;
    Vector3[] toTray, toBox;
    Renderer[] ledRenderers, startCaps, slotLeds;
    readonly Dictionary<string, Renderer[]> lamps = new Dictionary<string, Renderer[]>();
    Light glow;
    MaterialPropertyBlock block;
    TextMesh hmiStep, hmiSerial, hmiAlarm, hmiVerdict, hmiLast;
    TextMesh[] hmiValues;
    Transform[] hmiMarkers;
    Renderer hmiVerdictBox;
    Camera lens;

    // Replay state
    Frame[] run;
    Pose[] poses;
    int scenario, view;
    float cursor, speed = 1;
    bool paused, qa;
    public readonly string[] Scenarios = { "Pass", "Dim LED", "E-stop" };
    readonly string[] views = { "Station", "Probe head", "Reject box" };

    // ---------------------------------------------------------------- data

    public static Frame[] Load(string csv)
    {
        var lines = csv.Split('\n').Select(l => l.Trim()).Where(l => l.Length > 0).ToArray();
        var head = lines[0].Split(',');
        var all = typeof(Frame).GetFields();
        var fields = head.Select(h => all.FirstOrDefault(f => f.Name == h)
                                      ?? throw new FormatException("Unknown column " + h)).ToArray();
        var missing = all.Select(f => f.Name).Except(head).ToArray();
        if (missing.Length > 0) throw new FormatException("Missing columns " + string.Join(", ", missing));
        var frames = new Frame[lines.Length - 1];
        for (int i = 1; i < lines.Length; i++)
        {
            var cells = lines[i].Split(',');
            if (cells.Length != head.Length) throw new FormatException("Row " + i + " has " + cells.Length + " cells");
            var f = new Frame();
            for (int c = 0; c < cells.Length; c++)
                fields[c].SetValue(f, float.Parse(cells[c], CultureInfo.InvariantCulture));
            frames[i - 1] = f;
        }
        return frames;
    }

    public static Frame[] LoadRun(int s) => Load(Resources.Load<TextAsset>("run" + s).text);

    static float Travel(float x, bool on, float seconds, float dt) =>
        Mathf.Clamp01(x + (on ? dt : -dt) / seconds);

    // Moves the display state on by dt seconds. The same code runs for the
    // replay (dt = one row) and for the live link (dt = one rendered frame).
    public static Pose Advance(Pose p, Frame before, Frame now, float dt)
    {
        p.clamp = Travel(p.clamp, now.clampCmd > 0, ClampTime, dt);
        p.pins = Travel(p.pins, now.pinsCmd > 0, PinsTime, dt);
        p.door = Travel(p.door, now.guardClosed == 0, DoorTime, dt);
        if (now.part > 0) p.toTray = p.toBox = -1;
        else if (before != null && before.part > 0)
        {
            // The operator took the module out: a NOK part goes into the reject box.
            if (before.step == 110 || now.slot > 0) p.toBox = 0; else p.toTray = 0;
        }
        else
        {
            if (p.toTray >= 0) p.toTray = Mathf.Min(1, p.toTray + dt / RouteTime);
            if (p.toBox >= 0) p.toBox = Mathf.Min(1, p.toBox + dt / RouteTime);
        }
        return p;
    }

    public static Pose[] Poses(Frame[] rows)
    {
        var poses = new Pose[rows.Length];
        var p = new Pose { door = 1 - rows[0].guardClosed, toTray = -1, toBox = -1 };
        Frame before = null;
        for (int i = 0; i < rows.Length; i++)
        {
            p = Advance(p, before, rows[i], i == 0 ? 0 : RowSeconds);
            poses[i] = p;
            before = rows[i];
        }
        return poses;
    }

    static float Ease(float t) => t * t * (3 - 2 * t);

    static Pose Lerp(Pose a, Pose b, float t) => new Pose
    {
        clamp = Mathf.Lerp(a.clamp, b.clamp, t), pins = Mathf.Lerp(a.pins, b.pins, t),
        door = Mathf.Lerp(a.door, b.door, t),
        toTray = a.toTray < 0 || b.toTray < 0 ? b.toTray : Mathf.Lerp(a.toTray, b.toTray, t),
        toBox = a.toBox < 0 || b.toBox < 0 ? b.toBox : Mathf.Lerp(a.toBox, b.toBox, t),
    };

    public string StepText(float step)
    {
        var s = look.steps.FirstOrDefault(x => x.step == (int)step);
        return "Step " + (int)step + "  " + (s != null ? s.name : "?");
    }

    // ---------------------------------------------------------------- scene

    static Transform Find(Transform root, string name) =>
        root.GetComponentsInChildren<Transform>(true).FirstOrDefault(t => t.name == name)
        ?? throw new MissingReferenceException("Station model has no " + name);

    static Renderer[] WithMaterial(Transform root, string material) =>
        root.GetComponentsInChildren<Renderer>(true).Where(r => r.sharedMaterial && r.sharedMaterial.name == material).ToArray();

    public void Bind()
    {
        if (door) return;
        block = new MaterialPropertyBlock();
        door = Find(model, "Door"); flap = Find(model, "Flap");
        jaw = Find(model, "Jaw"); pins = Find(model, "Pins"); module = Find(model, "Module");
        doorRest = door.localRotation; flapRest = flap.localRotation;
        jawRest = jaw.localPosition; pinsRest = pins.localPosition;
        toBox = Enumerable.Range(0, 7).Select(i => Find(model, "RouteBox" + i).localPosition).ToArray();
        toTray = Enumerable.Range(0, 5).Select(i => Find(model, "RouteTray" + i).localPosition).ToArray();
        ledRenderers = WithMaterial(module, "led_p1");
        startCaps = WithMaterial(model, "start_cap");
        slotLeds = WithMaterial(model, "slot_led");
        foreach (var l in look.lamps.Where(l => l.name.StartsWith("lamp_"))) lamps[l.name] = WithMaterial(model, l.name);

        var g = new GameObject("LED glow");
        g.transform.SetParent(module, false);
        g.transform.localPosition = new Vector3(0, 0.012f, 0);
        glow = g.AddComponent<Light>();
        glow.type = LightType.Point;
        glow.range = 0.18f;
        glow.color = new Color(1f, 0.95f, 0.86f);
        glow.shadows = LightShadows.None;

        // A halo over each LED stands in for the bloom of the renders.
        halos = ledRenderers.Select(r =>
        {
            var q = GameObject.CreatePrimitive(PrimitiveType.Quad);
            DestroyImmediate(q.GetComponent<Collider>());
            q.name = "LED halo";
            q.transform.SetParent(r.transform, false);
            q.transform.position = r.bounds.center + Vector3.up * 0.002f;
            var qr = q.GetComponent<Renderer>();
            qr.sharedMaterial = glowMaterial;
            qr.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            return q.transform;
        }).ToArray();

        hmiStep = ScreenText("HmiStep", 0.015f, TextAnchor.MiddleLeft);
        hmiSerial = ScreenText("HmiSerial", 0.0085f, TextAnchor.MiddleRight, Color.white);
        hmiAlarm = ScreenText("HmiAlarm", 0.0085f, TextAnchor.MiddleLeft);
        hmiVerdict = ScreenText("HmiVerdict", 0.011f, TextAnchor.MiddleCenter);
        hmiLast = ScreenText("HmiLast", 0.0095f, TextAnchor.MiddleLeft);
        hmiValues = Enumerable.Range(0, 3).Select(i => ScreenText("HmiValue" + i, 0.013f, TextAnchor.MiddleRight)).ToArray();
        hmiMarkers = Enumerable.Range(0, 3).Select(i => Find(model, "HmiMarker" + i)).ToArray();
        hmiVerdictBox = Find(model, "HmiVerdictBox").GetComponent<Renderer>();
    }

    static readonly Color ScreenInk = new Color(0.118f, 0.118f, 0.118f);   // #1E1E1E as on the Blender screen

    // Text on the HMI screen at an anchor exported from Blender. The screen
    // group's local -Y in Blender is the screen normal, +Z in Unity.
    TextMesh ScreenText(string anchor, float size, TextAnchor align, Color? ink = null)
    {
        var a = Find(model, anchor);
        var go = new GameObject(anchor + " text");
        go.transform.SetParent(a, false);
        go.transform.rotation = Quaternion.LookRotation(-a.parent.forward, a.parent.up);
        var t = go.AddComponent<TextMesh>();
        t.font = Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf");
        go.GetComponent<MeshRenderer>().sharedMaterial = t.font.material;
        t.fontSize = 96;
        t.characterSize = size * 10f / 96f;
        t.anchor = align;
        t.alignment = align == TextAnchor.MiddleRight ? TextAlignment.Right : TextAlignment.Left;
        t.color = (ink ?? ScreenInk).linear;
        return t;
    }

    void Emit(Renderer[] rs, Color baseColor, Color emission)
    {
        foreach (var r in rs)
        {
            r.GetPropertyBlock(block);
            block.SetColor("_Color", baseColor);
            block.SetColor("_EmissionColor", emission);
            r.SetPropertyBlock(block);
        }
    }

    static Color Lin(float[] c) => new Color(c[0], c[1], c[2]).gamma;

    static Vector3 Along(Vector3[] pts, float s)
    {
        float total = 0;
        for (int i = 1; i < pts.Length; i++) total += Vector3.Distance(pts[i - 1], pts[i]);
        float d = Ease(s) * total;
        for (int i = 1; i < pts.Length; i++)
        {
            float n = Vector3.Distance(pts[i - 1], pts[i]);
            if (d <= n) return Vector3.Lerp(pts[i - 1], pts[i], n > 0 ? d / n : 0);
            d -= n;
        }
        return pts[pts.Length - 1];
    }

    // Draws one row: the signals as they are, the travel from the pose.
    public void Apply(Frame f, Pose p)
    {
        Bind();
        var rig = look.rig;
        door.localRotation = doorRest * Quaternion.AngleAxis(-rig.doorOpenDeg * Ease(p.door), Vector3.right);
        jaw.localPosition = jawRest + Vector3.right * rig.clampTravel * (1 - Ease(p.clamp));
        pins.localPosition = pinsRest + Vector3.up * rig.pinTravel * (1 - Ease(p.pins));
        // The reject flap is opened by the operator while the box path runs.
        float flapOpen = p.toBox >= 0 ? Mathf.Clamp01(Mathf.Sin(Mathf.PI * p.toBox) * 1.6f) : 0;
        flap.localRotation = flapRest * Quaternion.AngleAxis(-rig.flapOpenDeg * Ease(flapOpen), Vector3.right);

        // Drawn only while it is really there: in the fixture, or in the
        // operator's hand on the way out. At the end of the way it is gone.
        bool inFixture = f.part > 0;
        bool moving = (p.toTray >= 0 && p.toTray < 1) || (p.toBox >= 0 && p.toBox < 1);
        module.gameObject.SetActive(inFixture || moving);
        module.localPosition = inFixture ? toBox[0] : p.toTray >= 0 ? Along(toTray, p.toTray) : Along(toBox, Mathf.Max(0, p.toBox));

        foreach (var l in look.lamps.Where(l => l.name.StartsWith("lamp_")))
        {
            bool on = (l.name == "lamp_green" ? f.green : l.name == "lamp_yellow" ? f.yellow : f.red) > 0;
            Emit(lamps[l.name], Lin(on ? l.on : l.off), on ? Lin(l.on) * (6f * l.emit) : Color.black);
        }
        var slot = look.lamps.First(l => l.name == "slot_led");
        Emit(slotLeds, Lin(f.slot > 0 ? slot.on : slot.off), f.slot > 0 ? Lin(slot.on) * 2.5f : Color.black);
        Emit(startCaps, new Color(0.95f, 0.95f, 0.95f), f.startLamp > 0 ? new Color(1f, 0.97f, 0.9f) * 0.8f : Color.black);
        // LED light only while the test supply is on and the module sits in the fixture.
        float k = f.power > 0 && inFixture ? f.lux / LuxFull : 0;
        Emit(ledRenderers, k > 0 ? new Color(1f, 0.96f, 0.88f) : new Color(0.89f, 0.76f, 0.35f), new Color(1f, 0.96f, 0.88f) * (3.5f * k));
        glow.intensity = 2.5f * k;
        var eye = Camera.main ? Camera.main.transform : null;
        foreach (var h in halos)
        {
            h.gameObject.SetActive(k > 0 && glowMaterial);
            if (eye) h.rotation = Quaternion.LookRotation(h.position - eye.position, eye.up);
            float size = 0.03f * Mathf.Sqrt(k);
            h.localScale = new Vector3(size / h.parent.lossyScale.x, size / h.parent.lossyScale.y, size / h.parent.lossyScale.z);
        }

        DrawScreen(f);
    }

    static string Format(string fmt, float v)
    {
        var m = Regex.Match(fmt, @"\{:\.(\d)f\}(.*)");
        return v.ToString("F" + m.Groups[1].Value, CultureInfo.InvariantCulture) + m.Groups[2].Value;
    }

    void DrawScreen(Frame f)
    {
        hmiStep.text = StepText(f.step);
        hmiSerial.text = "LM-12";
        hmiAlarm.text = f.fault > 0 ? Fault(f.fault) : f.warning > 0 ? Fault(f.warning) : "No alarm";
        hmiAlarm.color = (f.fault > 0 ? new Color(0.69f, 0f, 0.13f) : ScreenInk).linear;
        float[] values = { f.volt, f.amp, f.lux };
        for (int i = 0; i < 3; i++)
        {
            var b = look.bars[i];
            hmiValues[i].text = Format(b.fmt, values[i]);
            hmiMarkers[i].gameObject.SetActive(f.power > 0);   // no marker without a live value
            float u = look.rig.barU0 + (Mathf.Clamp(values[i], b.lo, b.hi) - b.lo) / (b.hi - b.lo) * (look.rig.barU1 - look.rig.barU0);
            var pos = hmiMarkers[i].localPosition;
            hmiMarkers[i].localPosition = new Vector3(-u, pos.y, pos.z);   // Blender +X is Unity -X
        }
        bool ok = f.step == 100, nok = f.step == 110;
        hmiVerdict.text = ok ? "OK" : nok ? "NOK" : "-";
        hmiVerdict.color = (nok ? Color.white : ScreenInk).linear;
        hmiVerdictBox.GetPropertyBlock(block);
        block.SetColor("_Color", nok ? new Color(0.69f, 0.14f, 0.11f) : new Color(0.71f, 0.71f, 0.71f));
        hmiVerdictBox.SetPropertyBlock(block);
        hmiLast.text = "LM-12  " + (f.power > 0 ? "power on" : "power off");
    }

    // Plain texts of the fault codes in docs/05-hmi.md.
    static readonly string[] FaultTexts = { "", "E-stop pressed", "Guard door opened during test",
        "Clamp did not reach position", "Contact pins did not reach position", "Test supply not ready",
        "Short circuit on the part", "Current or light sensor signal broken", "No serial number",
        "NOK part not in the reject box", "Part removed during test", "Part not tested: test again" };

    public static string Fault(float code)
    {
        int c = (int)code;
        return "F" + c.ToString("00") + " " + (c > 0 && c < FaultTexts.Length ? FaultTexts[c] : "");
    }

    // What the scene shows against what the row says. Used by -verifyTwin and the EditMode tests.
    public List<string> Mismatches(Frame f, Pose p)
    {
        var bad = new List<string>();
        void Check(bool cond, string what) { if (!cond) bad.Add(what); }
        bool Lit(Renderer r) { r.GetPropertyBlock(block); return block.GetColor("_EmissionColor").maxColorComponent > 0.01f; }
        Check(module.gameObject.activeSelf == (f.part > 0 || (p.toTray >= 0 && p.toTray < 1) || (p.toBox >= 0 && p.toBox < 1)), "module visible");
        Check(Mathf.Abs(jaw.localPosition.x - jawRest.x - look.rig.clampTravel * (1 - Ease(p.clamp))) < 1e-5f, "clamp travel");
        Check(Mathf.Abs(pins.localPosition.y - pinsRest.y - look.rig.pinTravel * (1 - Ease(p.pins))) < 1e-5f, "pin travel");
        Check(lamps["lamp_green"].All(r => Lit(r) == f.green > 0), "green lamp");
        Check(lamps["lamp_yellow"].All(r => Lit(r) == f.yellow > 0), "yellow lamp");
        Check(lamps["lamp_red"].All(r => Lit(r) == f.red > 0), "red lamp");
        Check(slotLeds.All(r => Lit(r) == f.slot > 0), "slot LED");
        Check(startCaps.All(r => Lit(r) == f.startLamp > 0), "start lamp");
        Check(ledRenderers.All(r => Lit(r) == (f.power > 0 && f.part > 0 && f.lux > 0)), "module LEDs");
        Check(hmiStep.text == StepText(f.step), "HMI step");
        if (f.clampCmd > 0 && f.clampClosed > 0) Check(p.clamp >= 1, "clamp closed but not drawn closed");
        if (f.pinsCmd > 0 && f.pinsDown > 0) Check(p.pins >= 1, "pins down but not drawn down");
        return bad;
    }

    // ---------------------------------------------------------------- run

    void LoadScenario(int s)
    {
        scenario = s;
        run = LoadRun(s);
        poses = Poses(run);
        cursor = 0;
        paused = false;
    }

    public Frame Row => run[Mathf.Clamp((int)cursor, 0, run.Length - 1)];

    Pose RowPose
    {
        get
        {
            int i = Mathf.Clamp((int)cursor, 0, run.Length - 1), j = Mathf.Min(i + 1, run.Length - 1);
            return Lerp(poses[i], poses[j], cursor - i);
        }
    }

    // Camera views: (eye, target, horizontal field of view). Station is the still's camera.
    static readonly (Vector3 eye, Vector3 at, float hfov)[] Views =
    {
        (new Vector3(-1.45f, 2.2f, 2.5f), new Vector3(-0.15f, 1.1f, -0.09f), 34f),
        (new Vector3(-0.05f, 1.10f, 0.17f), new Vector3(0.07f, 0.95f, -0.05f), 73.7f),
        (new Vector3(0.05f, 1.62f, 0.95f), new Vector3(0.45f, 1.06f, 0.15f), 50f),
    };

    void Start()
    {
        Bind();
        lens = Camera.main;
        Application.targetFrameRate = 60;
        Application.runInBackground = true;
        DynamicGI.UpdateEnvironment();
        QualitySettings.shadowDistance = 5;
        QualitySettings.shadowResolution = ShadowResolution.VeryHigh;
        QualitySettings.antiAliasing = 4;
        var args = Environment.GetCommandLineArgs();
        qa = args.Contains("-verifyTwin");
        record = Array.IndexOf(args, "-recordPreview") is int r && r >= 0 && r + 1 < args.Length ? args[r + 1] : null;
        InitLive();
        LoadScenario(0);
        Aim(true);
        StartCoroutine(FitWindow());
        if (qa) StartCoroutine(Verify());
        if (record != null) StartCoroutine(Record());
    }

    void Aim(bool snap)
    {
        float w = Screen.width;
        float panel = PanelPixels;
        lens.rect = w > 2 * panel ? new Rect(panel / w, 0, 1 - panel / w, 1) : new Rect(0, 0, 1, 1);
        var v = Views[view];
        float dt = record != null ? 1 / 30f : Time.unscaledDeltaTime;
        float k = snap ? 1 : 1 - Mathf.Exp(-3.5f * dt);
        lens.transform.position = Vector3.Lerp(lens.transform.position, v.eye, k);
        lens.transform.rotation = Quaternion.Slerp(lens.transform.rotation, Quaternion.LookRotation(v.at - v.eye), k);
        float vfov = 2 * Mathf.Atan(Mathf.Tan(v.hfov * Mathf.Deg2Rad / 2) / lens.aspect) * Mathf.Rad2Deg;
        lens.fieldOfView = Mathf.Lerp(lens.fieldOfView, vfov, k);
    }

    void Update()
    {
        Aim(false);
        if (live) { LiveUpdate(); return; }
        if (!paused && !qa && record == null)
        {
            cursor += Time.deltaTime * speed / RowSeconds;
            if (cursor >= run.Length - 1) cursor = 0;
        }
        Apply(Row, RowPose);
    }

    // Reference rows: the frame and what it must show. -verifyTwin fails on any mismatch.
    public static readonly (int scenario, int row, int view)[] Checks = { (0, 40, 0), (1, 103, 2), (2, 60, 1) };

    System.Collections.IEnumerator Verify()
    {
        int n = 0;
        foreach (var (s, row, v) in Checks)
        {
            LoadScenario(s);
            cursor = row;
            view = v;
            Aim(true);
            Apply(Row, RowPose);
            yield return new WaitForSeconds(0.8f);
            var bad = Mismatches(Row, RowPose);
            if (bad.Count > 0) { Debug.LogError("TWIN FAIL " + Scenarios[s] + " row " + row + ": " + string.Join(", ", bad)); Application.Quit(2); yield break; }
            yield return new WaitForEndOfFrame();
            ScreenCapture.CaptureScreenshot(QaPath("view" + n++ + ".png"));
            Debug.Log("Verified " + Scenarios[s] + " row " + row + ": " + StepText(Row.step));
        }
        yield return null;
        Debug.Log("TWIN PASS");
        Application.Quit(0);
    }

    static string QaPath(string file) =>
        System.IO.Path.GetFullPath(System.IO.Path.Combine(Application.dataPath, "..", "..", "unity", "QA", file));

    string record;

    // -recordPreview <folder>: every scenario at real time, 30 frames per second, as PNG frames.
    System.Collections.IEnumerator Record()
    {
        System.IO.Directory.CreateDirectory(record);
        int frame = 0;
        for (int s = 0; s < Scenarios.Length; s++)
        {
            LoadScenario(s);
            for (float t = 0; t < (run.Length - 1) * RowSeconds; t += 1 / 30f)
            {
                cursor = t / RowSeconds;
                // Pass: close-up while measuring. Dim LED: the reject box. E-stop: the probe head.
                view = s == 0 ? (cursor > 24 && cursor < 70 ? 1 : 0) : s == 1 ? (cursor > 70 ? 2 : 0) : (cursor > 30 ? 1 : 0);
                yield return new WaitForEndOfFrame();
                ScreenCapture.CaptureScreenshot(System.IO.Path.Combine(record, $"f{frame++:0000}.png"));
            }
        }
        Application.Quit(0);
    }
}
