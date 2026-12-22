using System;
using System.Globalization;
using System.Net.Sockets;
using System.Text;
using UnityEngine;

// Live link to the CODESYS integrated simulation, started by codesys/session.py
// (Start-Live.cmd) with -livePort. Lock-step over a loopback TCP socket: the
// twin sends one line with its inputs, session.py answers with one line, a
// scan-consistent snapshot of 17 PLC values and the PLC time in ms.
public partial class Station
{
    const int SnapshotFields = 18;   // codesys/session.py "fields" for Lichttest, plus PlcMs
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

    void InitLive()
    {
        var args = Environment.GetCommandLineArgs();
        int i = Array.IndexOf(args, "-livePort");
        if (i < 0 || !int.TryParse(args[i + 1], out port)) return;
        live = true;
        verify = Array.IndexOf(args, "-testLoop") >= 0;
        last = started = Time.realtimeSinceStartup;
        // Signals the snapshot does not carry are shown as "not read".
        current.clampClosed = current.clampOpen = current.pinsDown = current.pinsUp = float.NaN;
        current.startLamp = current.unlock = current.horn = float.NaN;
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
        var v = current;
        v.step = r[0]; v.clampCmd = r[1]; v.pinsCmd = r[2]; v.guardClosed = r[3]; v.part = r[4];
        v.power = r[5]; v.volt = r[6]; v.amp = r[7]; v.lux = r[8];
        v.green = r[9]; v.yellow = r[10]; v.red = r[11]; v.slot = r[12];
        okCount = (int)r[13]; nokCount = (int)r[14]; v.warning = r[15]; v.fault = r[16];
        plcStepMs = plcMs > 0 ? r[17] - plcMs : 0;
        plcMs = r[17];
        v.estopOk = stop ? 0 : 1;   // the twin's own input to the PLC
    }

    void Begin() { serialNo++; startPulse = true; }
    void Reject() { part = false; rejectPulse = true; }

    bool CanStart => current.step == 10 && part && !guard && !stop;

    void ControlsGroup()
    {
        GUILayout.BeginVertical(sGroup);
        GUILayout.Label("OPERATOR", sHead);
        GUILayout.Label($"Module {serialNo}    OK {okCount}    NOK {nokCount}", sText);
        if (Pick(guided, guided ? "Auto demo running: take over" : "Run the auto demo"))
        { guided = !guided; nextChange = Time.time + 0.75f; stage = 0; }
        GUI.enabled = !guided;
        GUILayout.BeginHorizontal();
        GUI.enabled = !guided && (current.step == 10 || current.step == 100);
        if (Pick(false, part ? "Remove module" : "Load module")) part = !part;
        GUI.enabled = !guided;
        if (Pick(guard, guard ? "Close guard" : "Open guard")) guard = !guard;
        GUILayout.EndHorizontal();
        GUILayout.BeginHorizontal();
        GUI.enabled = !guided && current.step == 10;
        if (Pick(dim, dim ? "Use good LED" : "Use dim LED")) dim = !dim;
        GUI.enabled = !guided && CanStart;
        if (Pick(false, "Start test")) Begin();
        GUILayout.EndHorizontal();
        GUILayout.BeginHorizontal();
        GUI.enabled = !guided && current.step == 110;
        if (Pick(false, "Put in reject box")) Reject();
        GUI.enabled = !guided && !stop;
        if (Pick(false, "Reset")) resetPulse = true;
        GUI.enabled = !guided;
        if (Pick(stop, stop ? "Release E-stop" : "Press E-stop")) stop = !stop;
        GUILayout.EndHorizontal();
        GUI.enabled = true;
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
