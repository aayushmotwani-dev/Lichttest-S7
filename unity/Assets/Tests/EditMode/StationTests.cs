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
        Assert.IsFalse(Station.TryParse("10 0 0 1", 18, out _));
        Assert.IsFalse(Station.TryParse(string.Join(" ", Enumerable.Repeat("1", 17)) + " x", 18, out _));
        Assert.IsTrue(Station.TryParse(string.Join(" ", Enumerable.Range(0, 18)), 18, out var v));
        Assert.AreEqual(17f, v[17]);
    }
}
