using System.Linq;
using UnityEngine;

// Operator panel in the style of HMI-Style.md and the Sortierband twin
// (CellTwin.cs): grey, dark text, colour only for abnormal states and always
// with a word or symbol. All text and background pairs pass WCAG AA (4.5:1);
// the lowest is dim text #4A4A4A on #C8C8C8, 6.5:1.
public partial class Station
{
    public const float PanelWidth = 350f;   // 340 px panel and its 10 px margin, as in CellTwin

    static readonly Color Ink = Hex(0x1A1A1A), Dim = Hex(0x4A4A4A), PanelGrey = Hex(0xDCDCDC),
        Group = Hex(0xC8C8C8), ButtonGrey = Hex(0xB4B4B4), Hover = Hex(0xE8E8E8),
        Selected = Hex(0x505050), Alarm = Hex(0xB00020), Warning = Hex(0xF2C200);

    [System.NonSerialized] GUIStyle sPanel, sGroup, sTitle, sHead, sText, sDim, sButton, sSelected, sAlarm, sWarning, sMono, sMonoWarn;
    Vector2 scroll;

    static Color Hex(int rgb) => new Color(((rgb >> 16) & 255) / 255f, ((rgb >> 8) & 255) / 255f, (rgb & 255) / 255f);

    static Texture2D Fill(Color c)
    {
        var t = new Texture2D(1, 1) { hideFlags = HideFlags.HideAndDontSave };
        t.SetPixel(0, 0, c);
        t.Apply();
        return t;
    }

    static GUIStyle Label(Color bg, Color fg, int size = 13, FontStyle font = FontStyle.Normal)
    {
        var s = new GUIStyle(GUI.skin.label) { fontSize = size, fontStyle = font, wordWrap = true, padding = new RectOffset(6, 6, 3, 3) };
        s.normal.background = Fill(bg);
        s.normal.textColor = fg;
        return s;
    }

    void MakeStyles()
    {
        if (sPanel != null) return;
        sPanel = new GUIStyle { normal = { background = Fill(PanelGrey) }, padding = new RectOffset(8, 8, 8, 8) };
        sGroup = new GUIStyle { normal = { background = Fill(Group) }, padding = new RectOffset(6, 6, 4, 6), margin = new RectOffset(0, 0, 4, 4) };
        sTitle = Label(PanelGrey, Ink, 15, FontStyle.Bold);
        sHead = Label(Group, Ink, 12, FontStyle.Bold);
        sText = Label(Group, Ink);
        sDim = Label(Group, Dim, 12);
        sAlarm = Label(Alarm, Color.white, 13, FontStyle.Bold);
        sWarning = Label(Warning, Ink, 13, FontStyle.Bold);
        sMono = Label(Group, Ink, 12);
        sMono.font = Font.CreateDynamicFontFromOSFont("Consolas", 12);
        sMono.padding = new RectOffset(6, 6, 1, 1);
        sMono.wordWrap = false;
        sMonoWarn = new GUIStyle(sMono) { fontStyle = FontStyle.Bold };
        sMonoWarn.normal.background = Fill(Warning);
        sButton = new GUIStyle(GUI.skin.button) { fontSize = 12, wordWrap = true };
        sButton.normal.background = Fill(ButtonGrey);
        sButton.hover.background = sButton.focused.background = Fill(Hover);
        sButton.active.background = sButton.onNormal.background = sButton.onHover.background = Fill(Selected);
        sButton.normal.textColor = sButton.hover.textColor = sButton.focused.textColor = Ink;
        sButton.active.textColor = sButton.onNormal.textColor = sButton.onHover.textColor = Color.white;
        sSelected = new GUIStyle(sButton) { fontStyle = FontStyle.Bold };
        sSelected.normal.background = sSelected.hover.background = Fill(Selected);
        sSelected.normal.textColor = sSelected.hover.textColor = Color.white;
    }

    bool Pick(bool selected, string text) => GUILayout.Button(text, selected ? sSelected : sButton);

    static string Bit(float v, string name) => float.IsNaN(v) ? "-    " + name + "  (not read)" : (v > 0 ? "\u25A0 1  " : "\u25A1 0  ") + name;

    void OnGUI()
    {
        if (run == null) return;
        MakeStyles();
        var f = live ? current : Row;
        GUILayout.BeginArea(new Rect(10, 10, PanelWidth - 10, Screen.height - 20), sPanel);
        GUILayout.Label("LICHTTEST TWIN", sTitle);
        ModeGroup();
        scroll = GUILayout.BeginScrollView(scroll, false, false, GUIStyle.none, GUI.skin.verticalScrollbar);
        GUILayout.BeginVertical(GUILayout.Width(PanelWidth - 40));
        FaultGroup(f);
        GUILayout.BeginVertical(sGroup);
        GUILayout.Label("SEQUENCE", sHead);
        GUILayout.Label(StepText(f.step), sText);
        GUILayout.EndVertical();
        MeasureGroup(f);
        if (live && !verify) ControlsGroup();
        IoGroup(f);
        GUILayout.EndVertical();
        GUILayout.EndScrollView();
        GUILayout.EndArea();
        if (Screen.width >= 810) view = GUI.Toolbar(new Rect(PanelWidth + 15, 14, 360, 32), view, views, sButton);
        if (!live) Timeline();
    }

    void ModeGroup()
    {
        GUILayout.BeginVertical(sGroup);
        if (live)
        {
            if (linkLost) GUILayout.Label("\u25CB LINK LOST  no answer for " + (Time.realtimeSinceStartup - last).ToString("0") + " s", sWarning);
            else GUILayout.Label("\u25CF LIVE  CODESYS integrated simulation", sText);
            GUILayout.Label($"Desktop simulation, not a Siemens PLC. Snapshot {cycles}, {plcStepMs:0} ms PLC time after the last one.", sDim);
        }
        else
        {
            GUILayout.Label("\u25CF REPLAY  Python model trace", sText);
            GUILayout.Label("Recorded from sim/lichttest_model.py, 50 ms rows. Not a PLC.", sDim);
            GUILayout.BeginHorizontal();
            for (int j = 0; j < Scenarios.Length; j++) if (Pick(j == scenario, Scenarios[j])) LoadScenario(j);
            GUILayout.EndHorizontal();
        }
        GUILayout.EndVertical();
    }

    void FaultGroup(Frame f)
    {
        GUILayout.BeginVertical(sGroup);
        GUILayout.Label("FAULTS", sHead);
        int shown = 0;
        if (f.fault > 0) { GUILayout.Label("\u25B2 " + Fault(f.fault), sAlarm); shown++; }
        if (f.warning > 0) { GUILayout.Label("\u25C6 " + Fault(f.warning), sWarning); shown++; }
        if (f.step == 110) { GUILayout.Label("\u25C6 NOK: put the module in the reject box", sWarning); shown++; }
        if (f.horn > 0) { GUILayout.Label("\u25C6 Horn on", sWarning); shown++; }
        if (shown == 0) GUILayout.Label(f.step == 100 ? "\u25CB No abnormal state. Result OK, remove the module" : "\u25CB No abnormal state", sText);
        GUILayout.EndVertical();
    }

    void MeasureGroup(Frame f)
    {
        GUILayout.BeginVertical(sGroup);
        GUILayout.Label("MEASURED  (recipe LM-12)", sHead);
        float[] values = { f.volt, f.amp, f.lux };
        for (int i = 0; i < 3; i++)
        {
            var b = look.bars[i];
            bool low = values[i] < b.ok0, high = values[i] > b.ok1;
            bool bad = f.power > 0 && (low || high);   // judged only while the module is powered
            string band = b.ok1 < b.hi ? Format(b.fmt, b.ok0).Split(' ')[0] + "-" + Format(b.fmt, b.ok1) : "min " + Format(b.fmt, b.ok0);
            GUILayout.Label($"{(bad ? "\u25C6" : " ")} {b.name} {Format(b.fmt, values[i]),8}  OK {band}{(bad ? (low ? " LOW" : " HIGH") : "")}",
                bad ? sMonoWarn : sMono);
        }
        GUILayout.Label(f.power > 0 ? "Test power on, values live" : "Test power off, last reading", sDim);
        GUILayout.EndVertical();
    }

    void IoGroup(Frame f)
    {
        GUILayout.BeginVertical(sGroup);
        GUILayout.Label(live ? "OUTPUTS (from the PLC)" : "OUTPUTS (model)", sHead);
        foreach (var (v, n) in new[] { (f.clampCmd, "DQ_ClampClose"), (f.pinsCmd, "DQ_PinsDown"), (f.power, "DQ_TestPower"),
                 (f.green, "DQ_LampGreen"), (f.yellow, "DQ_LampYellow"), (f.red, "DQ_LampRed"),
                 (f.startLamp, "DQ_StartLamp"), (f.unlock, "DQ_RejectUnlock"), (f.horn, "DQ_Horn") })
            GUILayout.Label(Bit(v, n), sMono);
        GUILayout.Label(live ? "INPUTS (twin to PLC)" : "INPUTS (model)", sHead);
        foreach (var (v, n) in new[] { (f.estopOk, "DI_EStopOk"), (f.guardClosed, "DI_GuardClosed"), (f.part, "DI_PartPresent"),
                 (f.clampClosed, "DI_ClampClosed"), (f.clampOpen, "DI_ClampOpen"), (f.pinsDown, "DI_PinsDown"),
                 (f.pinsUp, "DI_PinsUp"), (f.slot, "DI_RejectSlot") })
            GUILayout.Label(Bit(v, n), sMono);
        GUILayout.EndVertical();
    }

    void Timeline()
    {
        float x = PanelWidth + 5, w = Screen.width - x - 10;
        GUILayout.BeginArea(new Rect(x, Screen.height - 52, w, 42), sPanel);
        GUILayout.BeginHorizontal();
        if (GUILayout.Button(paused ? "Play" : "Pause", sButton, GUILayout.Width(70))) paused = !paused;
        if (GUILayout.Button("Restart", sButton, GUILayout.Width(70))) LoadScenario(scenario);
        if (GUILayout.Button(speed == 1 ? "1x" : speed == 0.5f ? "0.5x" : "0.25x", sButton, GUILayout.Width(50)))
            speed = speed == 1 ? 0.5f : speed == 0.5f ? 0.25f : 1;
        GUILayout.Space(8);
        float next = GUILayout.HorizontalSlider(cursor, 0, run.Length - 1, GUILayout.ExpandWidth(true));
        if (Mathf.Abs(next - cursor) > 0.01f) { cursor = next; paused = true; }
        GUILayout.Label($"t {cursor * RowSeconds:0.00} s", sMono, GUILayout.Width(80));
        GUILayout.EndHorizontal();
        GUILayout.EndArea();
    }
}
