using System.IO;
using System.Linq;
using NUnit.Framework;
using UnityEditor;
using UnityEngine;

// The replay must show what the model says. Expected values are rows of
// sim/lichttest_model.py, printed with:
//   python -B -c "import sys; sys.path.insert(0,'unity'); import export as e; print(e.record('dim')[75])"
public class StationTests
{
    Station station;

    [SetUp]
    public void MakeStation()
    {
        var model = (GameObject)Object.Instantiate(AssetDatabase.LoadAssetAtPath<GameObject>("Assets/Station/Lichttest.fbx"));
        station = new GameObject("Station under test").AddComponent<Station>();
        station.look = JsonUtility.FromJson<Station.Look>(File.ReadAllText("Assets/Station/Lichttest.materials.json"));
        station.model = model.transform;
    }

    [TearDown]
    public void Drop()
    {
        Object.DestroyImmediate(station.model.gameObject);
        Object.DestroyImmediate(station.gameObject);
    }

    [Test]
    public void ColumnsAreTheFrameFields()
    {
        var fields = typeof(Station.Frame).GetFields().Select(f => f.Name).OrderBy(n => n);
        for (int s = 0; s < 3; s++)
        {
            var head = Resources.Load<TextAsset>("run" + s).text.Split('\n')[0].Trim().Split(',');
            CollectionAssert.AreEqual(fields, head.OrderBy(n => n), "run" + s);
            Assert.AreEqual(121, Station.LoadRun(s).Length);
        }
    }

    [Test]
    public void UnknownOrMissingColumnIsRejected()
    {
        Assert.Throws<System.FormatException>(() => Station.Load("step,lamp\n1,0\n"));
        Assert.Throws<System.FormatException>(() => Station.Load("step\n1\n"));
    }

    [Test]
    public void RowsMatchThePythonModel()
    {
        var pass = Station.LoadRun(0)[40];   // step 40, powered, good LED
        Assert.AreEqual((40f, 1f, 12f, 0.35f, 1000f), (pass.step, pass.power, pass.volt, pass.amp, pass.lux));
        Assert.AreEqual((0f, 1f, 0f), (pass.green, pass.yellow, pass.red));
        Assert.AreEqual((1f, 1f, 1f, 1f), (pass.clampCmd, pass.pinsCmd, pass.guardClosed, pass.part));

        var nok = Station.LoadRun(1)[75];    // step 110, red on, reject flap unlocked
        Assert.AreEqual((110f, 0f, 1f, 1f, 1f), (nok.step, nok.green, nok.yellow, nok.red, nok.unlock));
        var into = Station.LoadRun(1)[99];   // module put in the reject box
        Assert.AreEqual((10f, 0f, 1f, 1f, 0f), (into.step, into.part, into.slot, into.startLamp, into.guardClosed));

        var stop = Station.LoadRun(2)[60];   // E-stop: F01, step 900, test power off
        Assert.AreEqual((900f, 1f, 0f, 0f, 0f), (stop.step, stop.fault, stop.estopOk, stop.power, stop.clampCmd));
    }

    [Test]
    public void SceneShowsEveryRow([Values(0, 1, 2)] int s)
    {
        var rows = Station.LoadRun(s);
        var poses = Station.Poses(rows);
        for (int i = 0; i < rows.Length; i++)
        {
            station.Apply(rows[i], poses[i]);
            var bad = station.Mismatches(rows[i], poses[i]);
            Assert.IsEmpty(bad, $"run{s} row {i}: {string.Join(", ", bad)}");
        }
    }

    [Test]
    public void LampsFollowTheirOwnSignal()
    {
        var f = Station.LoadRun(1)[75];
        var p = Station.Poses(Station.LoadRun(1))[75];
        station.Apply(f, p);
        var swapped = f.Copy();
        swapped.green = f.red;
        swapped.red = f.green;
        CollectionAssert.Contains(station.Mismatches(swapped, p), "red lamp");
    }

    [Test]
    public void ModuleGoesToTheBoxOnlyAfterNok()
    {
        var dim = Station.Poses(Station.LoadRun(1));
        Assert.Less(dim[98].toBox, 0f);
        Assert.AreEqual(0f, dim[99].toBox);
        Assert.Greater(dim[104].toBox, 0f);
        Assert.Less(dim[104].toTray, 0f);
        var pass = Station.Poses(Station.LoadRun(0));
        Assert.AreEqual(0f, pass[99].toTray);
        Assert.Less(pass[110].toBox, 0f);
    }

    [Test]
    public void ClampIsDrawnClosedWhenTheSensorSaysClosed()
    {
        var rows = Station.LoadRun(0);
        var poses = Station.Poses(rows);
        int first = System.Array.FindIndex(rows, r => r.clampClosed > 0);
        Assert.AreEqual(1f, poses[first].clamp);
        Assert.Less(poses[first - 1].clamp, 1f);   // 0.4 s stroke, not a jump
        Assert.Greater(poses[first - 1].clamp, 0f);
    }

    [Test]
    public void SnapshotLineMustBeComplete()
    {
        int n = Station.SnapshotFields;
        Assert.IsFalse(Station.TryParse("10 0 0 1", n, out _));
        Assert.IsFalse(Station.TryParse(string.Join(" ", Enumerable.Repeat("1", n - 1)) + " x", n, out _));
        Assert.IsTrue(Station.TryParse(string.Join(" ", Enumerable.Range(0, n)), n, out var v));
        Assert.AreEqual(n - 1f, v[n - 1]);
    }

    [Test]
    public void SnapshotFillsEverySignal()
    {
        // step 50, clamp and pins down, powered, 12 V 0.35 A 1000 lx, OK 3 NOK 1, start lamp off, E-stop ok
        Assert.IsTrue(Station.TryParse("50 1 1 1 1 1 12.0 0.35 1000.0 0 1 0 0 3 1 0 0 1 0 1 0 0 0 0 1 775810809",
                                       Station.SnapshotFields, out var r));
        var f = new Station.Frame();
        var (ok, nok) = Station.Receive(f, r);
        Assert.AreEqual((3, 1), (ok, nok));
        Assert.AreEqual((50f, 1f, 12f, 1000f), (f.step, f.power, f.volt, f.lux));
        Assert.AreEqual((1f, 0f, 1f, 0f), (f.clampClosed, f.clampOpen, f.pinsDown, f.pinsUp));
        Assert.AreEqual((0f, 0f, 0f, 1f), (f.startLamp, f.unlock, f.horn, f.estopOk));
    }

    [Test]
    public void LastReadingIsHeldWithItsVerdictUntilTheNextTest()
    {
        var pass = Station.LoadRun(0);
        int lastPowered = System.Array.FindLastIndex(pass, r => r.power > 0);
        var h = Station.HeldAt(pass, pass.Length - 1);
        Assert.IsTrue(h.has);
        Assert.AreEqual((pass[lastPowered].volt, pass[lastPowered].amp, pass[lastPowered].lux), (h.volt, h.amp, h.lux));
        Assert.AreEqual(100, h.verdict);
        Assert.AreEqual(0f, pass[pass.Length - 1].lux, "the PLC value itself is 0 after the test");

        var dim = Station.HeldAt(Station.LoadRun(1), 120);
        Assert.AreEqual((480f, 110), (dim.lux, dim.verdict));
        Assert.AreEqual(0, Station.HeldAt(Station.LoadRun(2), 120).verdict, "E-stop: no verdict");

        var next = Station.Hold(h, new Station.Frame { step = 20 });
        Assert.IsFalse(next.has, "a new test clears the last reading");
    }

    [Test]
    public void ValueLineShowsValueLimitAndVerdict()
    {
        var look = JsonUtility.FromJson<Station.Look>(File.ReadAllText("Assets/Station/Lichttest.materials.json"));
        string lux = Station.ValueLine(look.bars[2], 480, true, out bool bad);
        Assert.IsTrue(bad);
        StringAssert.Contains("480 lx", lux);
        StringAssert.Contains("min 800 lx", lux);
        Assert.IsTrue(lux.TrimEnd().EndsWith("LOW"), lux);
        Assert.Less(lux.IndexOf("480"), lux.IndexOf("min 800"), "value first, then the limit");
        string u = Station.ValueLine(look.bars[0], 12f, true, out bad);
        Assert.IsFalse(bad);
        StringAssert.Contains("11.40-12.60 V", u);
        Assert.IsTrue(u.TrimEnd().EndsWith("OK"), u);
        Assert.IsTrue(Station.ValueLine(look.bars[1], 0.5f, true, out _).TrimEnd().EndsWith("HIGH"));
        string none = Station.ValueLine(look.bars[2], 0, false, out bad);
        Assert.IsFalse(bad);
        StringAssert.Contains("-- lx", none);
        Assert.IsFalse(none.Contains("OK") || none.Contains("LOW"), none);
    }

    [Test]
    public void ModuleMovesOnlyWithTheGuardOpen()
    {
        Assert.IsFalse(Station.CanRemove(100, true, false), "guard closed");
        Assert.IsTrue(Station.CanRemove(100, true, true));
        Assert.IsFalse(Station.CanRemove(50, true, true), "test running");
        Assert.IsFalse(Station.CanLoad(10, false, false), "guard closed");
        Assert.IsTrue(Station.CanLoad(10, false, true));
        Assert.IsFalse(Station.CanLoad(10, true, true), "already loaded");
        Assert.IsFalse(Station.CanReject(110, false), "guard closed");
        Assert.IsTrue(Station.CanReject(110, true));
        Assert.IsFalse(Station.CanReject(100, true), "OK part");
    }

    [Test]
    public void NextActionFollowsTheOperatorPath()
    {
        Assert.AreEqual(Station.Next.OpenGuard, Station.Suggest(10, false, false, false));
        Assert.AreEqual(Station.Next.Load, Station.Suggest(10, false, true, false));
        Assert.AreEqual(Station.Next.CloseGuard, Station.Suggest(10, true, true, false));
        Assert.AreEqual(Station.Next.Start, Station.Suggest(10, true, false, false));
        Assert.AreEqual(Station.Next.Wait, Station.Suggest(50, true, false, false));
        Assert.AreEqual(Station.Next.OpenGuard, Station.Suggest(100, true, false, false));
        Assert.AreEqual(Station.Next.Remove, Station.Suggest(100, true, true, false));
        Assert.AreEqual(Station.Next.Reject, Station.Suggest(110, true, true, false));
        Assert.AreEqual(Station.Next.ReleaseEStop, Station.Suggest(900, true, false, true));
        Assert.AreEqual(Station.Next.Reset, Station.Suggest(900, true, false, false));
    }

    [Test]
    public void AbortedCountsTestsWithoutARecord()
    {
        var t = new Station.Tally();
        void Run(int records, params int[] steps) { foreach (var s in steps) t.Observe(s, records); }
        Run(0, 10, 20, 30, 40, 50, 60, 70, 80, 90);
        Run(1, 100, 10);                      // OK record
        Assert.AreEqual(0, t.Aborted);
        Run(1, 20, 40, 50, 900, 900, 0, 10);  // E-stop while measuring
        Assert.AreEqual(1, t.Aborted);
        Run(1, 20, 30, 900, 0, 10);           // guard opened
        Assert.AreEqual(2, t.Aborted);
        Run(1, 20, 50, 60, 70, 900, 0, 90);   // fault after the verdict: record after Reset
        Run(2, 110, 10);
        Assert.AreEqual(2, t.Aborted);
    }

    [Test]
    public void ModuleIsGoneAfterTheOperatorTookItOut()
    {
        var rows = Station.LoadRun(0);
        var poses = Station.Poses(rows);
        int last = rows.Length - 1;
        Assert.AreEqual((0f, 1f), (rows[last].part, poses[last].toTray), "the OK module has been carried away");
        station.Apply(rows[last], poses[last]);
        var module = station.model.GetComponentsInChildren<Transform>(true).First(t => t.name == "Module");
        Assert.IsFalse(module.gameObject.activeSelf, "DI_PartPresent 0 and not in the operator's hand");
    }

    [Test]
    public void PanelScalesWithTheWindow()
    {
        Assert.AreEqual(1f, Station.UiScale(1280, 720));
        Assert.AreEqual(2f, Station.UiScale(2600, 1520), 0.01f);
        Assert.LessOrEqual(Station.UiScale(1000, 2000) * Station.PanelWidth, 1000 * 0.42f + 0.01f, "panel at most 42 % of the width");
    }
}
