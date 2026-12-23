using System;
using System.Globalization;
using System.Net.Sockets;
using System.Text;
using UnityEngine;

// Live link to the CODESYS integrated simulation, started by codesys/session.py
// (Start-Live.cmd) with -livePort. Lock-step over a loopback TCP socket: the
// twin sends one line with its inputs, session.py answers with one line, a
// scan-consistent snapshot of 25 PLC values and the PLC time in ms.
public partial class Station
{
    public const int SnapshotFields = 26;   // codesys/session.py "fields" for Lichttest, plus PlcMs
    TcpClient client;
    NetworkStream stream;
    readonly StringBuilder inbox = new StringBuilder();
    readonly byte[] buffer = new byte[4096];
    bool live, verify, waiting, done, linkLost;
    int phase, cycles, port;
    float last, started, exchangeMs, plcMs, plcStepMs;
    Frame current = new Frame { estopOk = 1 };
    Frame drawn;
    Pose pose = new Pose { toTray = -1, toBox = -1 };
    int okCount, nokCount;
    Reading held;            // last test's powered values, see StationPanel.Hold
    readonly Tally tally = new Tally();

    void InitLive()
    {
        var args = Environment.GetCommandLineArgs();
        int i = Array.IndexOf(args, "-livePort");
        if (i < 0 || !int.TryParse(args[i + 1], out port)) return;
        live = true;
        verify = Array.IndexOf(args, "-testLoop") >= 0;
        guided = !verify;   // the test drives the inputs; the panel then shows the next-step hints as by hand
        last = started = Time.realtimeSinceStartup;
    }

    // One snapshot line: exactly count numbers, or false.
    public static bool TryParse(string line, int count, out float[] values)
    {
        values = null;
        var parts = line.Split((char[])null, StringSplitOptions.RemoveEmptyEntries);
        if (parts.Length != count) return false;
        var v = new float[count];
        for (int i = 0; i < count; i++)
            if (!float.TryParse(parts[i], NumberStyles.Float, CultureInfo.InvariantCulture, out v[i])) return false;
        values = v;
        return true;
    }

    // The next complete line from the socket, without blocking the frame.
    string NextLine()
    {
        while (stream.DataAvailable)
        {
            int n = stream.Read(buffer, 0, buffer.Length);
            if (n <= 0) break;
            inbox.Append(Encoding.UTF8.GetString(buffer, 0, n));
        }
        string text = inbox.ToString();
        int end = text.IndexOf('\n');
        if (end < 0) return null;
        inbox.Remove(0, end + 1);
        return text.Substring(0, end).Trim();
    }

    void Pass()
    {
        done = true;
        Debug.Log("CLOSED LOOP PASS");
        Application.Quit(0);
    }

    void LiveUpdate()
    {
        if (done) return;
        float now = Time.realtimeSinceStartup;
        linkLost = now - last > 6;
        if (now - last > 15) { Debug.LogError("PLC timeout"); Application.Quit(3); return; }
        if (verify && now - started > 90) { Debug.LogError("Timeout phase " + phase); Application.Quit(4); return; }
        try
        {
            if (client == null)
            {
                client = new TcpClient { NoDelay = true };
                client.Connect("127.0.0.1", port);
                stream = client.GetStream();
            }
            string line = waiting ? NextLine() : null;
            if (line != null)
            {
                if (!TryParse(line, SnapshotFields, out var r)) { Debug.LogError("Bad snapshot: " + line); Application.Quit(5); return; }
                exchangeMs = (now - last) * 1000;
                last = now;
                waiting = false;
                cycles++;
                Receive(r);
                Walkthrough();
                if (verify) Check();
            }
            if (!waiting)
            {
                var msg = Encoding.UTF8.GetBytes(string.Join(" ", SendValues()) + "\n");
                stream.Write(msg, 0, msg.Length);
                waiting = true;
            }
        }
        catch (SocketException e) { Debug.LogWarning("PLC link: " + e.Message); client = null; }
        catch (System.IO.IOException e) { Debug.LogWarning("PLC link: " + e.Message); client = null; }
        // Travel at the plant's stroke times, in wall-clock time between snapshots.
        pose = Advance(pose, drawn, current, Time.deltaTime);
        drawn = current.Copy();
        Apply(current, pose);
    }

    bool part = true, guard, dim, stop, startPulse, resetPulse, rejectPulse;
    int serialNo;

    int[] SendValues()
    {
        int[] msg = { part ? 1 : 0, guard ? 1 : 0, dim ? 1 : 0, stop ? 1 : 0, startPulse ? 1 : 0,
                      resetPulse ? 1 : 0, rejectPulse ? 1 : 0, serialNo };
        startPulse = resetPulse = rejectPulse = false;
        return msg;
    }

    void Receive(float[] r)
    {
        var (ok, nok) = Receive(current, r);
        okCount = ok; nokCount = nok;
        plcStepMs = plcMs > 0 ? r[25] - plcMs : 0;
        plcMs = r[25];
        held = Hold(held, current);
        tally.Observe((int)current.step, okCount + nokCount);
    }

    // Snapshot fields in the order of codesys/session.py; returns the OK and NOK counts.
    public static (int ok, int nok) Receive(Frame v, float[] r)
    {
        v.step = r[0]; v.clampCmd = r[1]; v.pinsCmd = r[2]; v.guardClosed = r[3]; v.part = r[4];
        v.power = r[5]; v.volt = r[6]; v.amp = r[7]; v.lux = r[8];
        v.green = r[9]; v.yellow = r[10]; v.red = r[11]; v.slot = r[12];
        v.warning = r[15]; v.fault = r[16];
        v.clampClosed = r[17]; v.clampOpen = r[18]; v.pinsDown = r[19]; v.pinsUp = r[20];
        v.startLamp = r[21]; v.unlock = r[22]; v.horn = r[23]; v.estopOk = r[24];
        return ((int)r[13], (int)r[14]);
    }

    // Tests that ended without an OK or NOK record. In the twin that is a fault
    // before the verdict, such as the E-stop or the guard door. A test is open
    // from step 20 on and closed by a new OK or NOK record; reaching step 10
    // while it is still open counts it as aborted.
    // A fault after the verdict (steps 70 to 90) still gets its record after
    // Reset, so it is not counted.
    public class Tally
    {
        public int Aborted { get; private set; }
        bool open;
        int records = -1;

        public void Observe(int step, int recordCount)
        {
            if (recordCount != records) { records = recordCount; open = false; }
            if (step >= 20 && step <= 90) open = true;
            else if (step == 10 && open) { Aborted++; open = false; }
        }
    }

    void Begin() { serialNo++; startPulse = true; }
    void Reject() { part = false; rejectPulse = true; }

    bool CanStart => current.step == 10 && part && !guard && !stop;

    // The operator reaches into the fixture only with the guard door open.
    public static bool CanLoad(int step, bool part, bool guardOpen) => !part && guardOpen && (step == 10 || step == 100);
    public static bool CanRemove(int step, bool part, bool guardOpen) => part && guardOpen && (step == 10 || step == 100);
    public static bool CanReject(int step, bool guardOpen) => step == 110 && guardOpen;

    public enum Next { Wait, OpenGuard, CloseGuard, ReleaseEStop, Reset, Load, Remove, Reject, Start }

    static readonly string[] NextText = { "wait, the station is working", "open the guard door", "close the guard door",
        "release the E-stop", "press Reset", "load a module", "remove the OK module", "put the module in the reject box", "start the test" };

    // What the operator should do next, from the PLC step and the twin's inputs.
    public static Next Suggest(int step, bool part, bool guardOpen, bool estop)
    {
        if (estop) return Next.ReleaseEStop;
        if (step == 900) return Next.Reset;
        if (step == 10) return !part ? (guardOpen ? Next.Load : Next.OpenGuard) : guardOpen ? Next.CloseGuard : Next.Start;
        if (step == 100 || step == 110) return !guardOpen ? Next.OpenGuard : step == 100 ? Next.Remove : Next.Reject;
        return Next.Wait;
    }

    void ControlsGroup()
    {
        int step = (int)current.step;
        var next = guided ? Next.Wait : Suggest(step, part, guard, stop);
        GUILayout.BeginVertical(sGroup);
        GUILayout.Label("OPERATOR", sHead);
        GUILayout.Label($"Started {serialNo}   OK {okCount}   NOK {nokCount}   Aborted {tally.Aborted}", sText, GUILayout.Height(S(28)));
        GUILayout.Label(guided ? "Auto demo: the twin acts as the operator." : "Next: " + NextText[(int)next], sText, GUILayout.Height(S(28)));
        int mode = Choice("Control", guided ? 0 : 1, -1, "Auto demo", "By hand");
        if ((mode == 0) != guided) { guided = mode == 0; nextChange = Time.time + 0.75f; stage = 0; }
        GUI.enabled = !guided;
        int door = Choice("Guard door", guard ? 1 : 0, next == Next.OpenGuard ? 1 : next == Next.CloseGuard ? 0 : -1, "Closed", "Open");
        guard = door == 1;
        GUI.enabled = !guided && step == 10;
        dim = Choice("LED under test", dim ? 1 : 0, -1, "Good", "Dim (480 lx)") == 1;
        GUI.enabled = !guided;
        stop = Choice("E-stop", stop ? 1 : 0, next == Next.ReleaseEStop ? 0 : -1, "Released", "Pressed") == 1;
        GUILayout.BeginHorizontal();
        GUI.enabled = !guided && (part ? CanRemove(step, part, guard) : CanLoad(step, part, guard));
        if (Act(part ? "Remove module" : "Load module", next == Next.Load || next == Next.Remove)) part = !part;
        GUI.enabled = !guided && CanReject(step, guard);
        if (Act("Put in reject box", next == Next.Reject)) Reject();
        GUILayout.EndHorizontal();
        GUILayout.BeginHorizontal();
        GUI.enabled = !guided && CanStart;
        if (Act("Start test", next == Next.Start)) Begin();
        GUI.enabled = !guided && !stop;
        if (Act("Reset", next == Next.Reset)) resetPulse = true;
        GUILayout.EndHorizontal();
        GUI.enabled = true;
        GUILayout.Label("The module can be loaded or taken out only with the guard door open.", sDimWrap, GUILayout.Height(S(40)));
        GUILayout.EndVertical();
    }

    // Closed-loop test (Start-Live.cmd test): pass, reject, E-stop with supply off, reset.
    void Check()
    {
        var c = current;
        switch (phase)
        {
            case 0: if (c.step == 10) { Begin(); phase++; } break;
            case 1: if (c.step == 100 && okCount == 1) { part = false; phase++; } break;
            case 2: if (c.step == 10) { part = true; dim = true; phase++; } break;
            case 3: if (c.part == 1) { Begin(); phase++; } break;
            case 4: if (c.step == 110 && nokCount == 1) { Reject(); phase++; } break;
            case 5: if (c.step == 10) { part = true; dim = false; phase++; } break;
            case 6: if (c.part == 1) { Begin(); phase++; } break;
            case 7: if (c.power == 1) { stop = true; phase++; } break;
            case 8: if (c.step == 900 && c.power == 0) { stop = false; phase++; } break;
            case 9: resetPulse = true; phase++; break;
            case 10: if (c.step == 10) Pass(); break;
        }
    }
}
