using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;

// Operator panel in the style of HMI-Style.md and the Sortierband twin
// (CellTwin.cs): grey, dark text, colour only for abnormal states and always
// with a word or symbol. All text and background pairs pass WCAG AA (4.5:1);
// the lowest is dim text #4A4A4A on #C8C8C8, 6.5:1.
//
// Buttons: grey is an action. In a row of choices the current one is dark
// with white text. The suggested next action has a dark frame and starts
// with a triangle, and the OPERATOR group names it in words.
// Mode, step and alarms have fixed heights (the alarm list scrolls inside
// its own box), so a button below never moves when an alarm comes or goes.
public partial class Station
{
    public const float PanelWidth = 390f;   // at UI scale 1; the panel and its 10 px margin

    static readonly Color Ink = Hex(0x1A1A1A), Dim = Hex(0x4A4A4A), PanelGrey = Hex(0xDCDCDC),
        Group = Hex(0xC8C8C8), ButtonGrey = Hex(0xB4B4B4), Hover = Hex(0xE8E8E8),
        Selected = Hex(0x505050), Alarm = Hex(0xB00020), Warning = Hex(0xF2C200);

    [NonSerialized] GUIStyle sPanel, sGroup, sTitle, sHead, sText, sDim, sDimWrap, sButton, sSelected, sNext, sAlarm, sWarning, sMono, sMonoWarn;
    [NonSerialized] float styleUi;
    Vector2 scroll, alarmScroll;

    // UI scale: the panel grows with the window height, so the text stays
    // readable on a high-DPI screen, but never takes more than 42 % of the width.
    public static float UiScale(int width, int height) =>
        Mathf.Clamp(Mathf.Min(height / 760f, width * 0.42f / PanelWidth), 1f, 3f);

    float Ui => UiScale(Screen.width, Screen.height);
    float S(float px) => Mathf.Round(px * styleUi);
    float PanelPixels => Mathf.Round(PanelWidth * Ui);

    static Color Hex(int rgb) => new Color(((rgb >> 16) & 255) / 255f, ((rgb >> 8) & 255) / 255f, (rgb & 255) / 255f);

    static readonly Dictionary<Color, Texture2D> fills = new Dictionary<Color, Texture2D>();

    static Texture2D Fill(Color c)
    {
        if (fills.TryGetValue(c, out var t) && t) return t;
        t = new Texture2D(1, 1) { hideFlags = HideFlags.HideAndDontSave };
        t.SetPixel(0, 0, c);
        t.Apply();
        return fills[c] = t;
    }

    // A button face with a dark frame of b pixels, drawn nine-sliced.
    static Texture2D Framed(Color inside, int b)
    {
        int n = 2 * b + 2;
        var t = new Texture2D(n, n) { hideFlags = HideFlags.HideAndDontSave, filterMode = FilterMode.Point };
        for (int x = 0; x < n; x++)
            for (int y = 0; y < n; y++)
                t.SetPixel(x, y, x < b || y < b || x >= n - b || y >= n - b ? Ink : inside);
        t.Apply();
        return t;
    }

    GUIStyle Label(Color bg, Color fg, int size, FontStyle font = FontStyle.Normal, bool wrap = true)
    {
        var s = new GUIStyle(GUI.skin.label) { fontSize = (int)S(size), fontStyle = font, wordWrap = wrap,
                                               padding = new RectOffset((int)S(7), (int)S(7), (int)S(3), (int)S(3)) };
        s.normal.background = Fill(bg);
        s.normal.textColor = fg;
        return s;
    }

    void MakeStyles()
    {
        if (sPanel != null && styleUi == Ui) return;
        styleUi = Ui;
        sPanel = new GUIStyle { normal = { background = Fill(PanelGrey) }, padding = new RectOffset((int)S(8), (int)S(8), (int)S(8), (int)S(8)) };
        sGroup = new GUIStyle { normal = { background = Fill(Group) }, padding = new RectOffset((int)S(6), (int)S(6), (int)S(4), (int)S(6)),
                                margin = new RectOffset(0, 0, (int)S(4), (int)S(4)) };
        sTitle = Label(PanelGrey, Ink, 17, FontStyle.Bold, false);
        sHead = Label(Group, Ink, 13, FontStyle.Bold, false);
        sText = Label(Group, Ink, 15);
        sDim = Label(Group, Dim, 13, FontStyle.Normal, false);
        sDimWrap = Label(Group, Dim, 13);
        sAlarm = Label(Alarm, Color.white, 15, FontStyle.Bold);
        sWarning = Label(Warning, Ink, 15, FontStyle.Bold);
        sMono = Label(Group, Ink, 14, FontStyle.Normal, false);
        sMono.font = Font.CreateDynamicFontFromOSFont("Consolas", (int)S(14));
        sMono.padding = new RectOffset((int)S(7), (int)S(7), (int)S(1), (int)S(1));
        sMonoWarn = new GUIStyle(sMono) { fontStyle = FontStyle.Bold };
        sMonoWarn.normal.background = Fill(Warning);
        sButton = new GUIStyle(GUI.skin.button) { fontSize = (int)S(14), wordWrap = true, fixedHeight = S(34),
                                                  margin = new RectOffset((int)S(2), (int)S(2), (int)S(2), (int)S(2)) };
        sButton.normal.background = Fill(ButtonGrey);
        sButton.hover.background = sButton.focused.background = Fill(Hover);
        // "on" is the selected tab of the view bar: dark, as a selected choice.
        sButton.active.background = sButton.onNormal.background = sButton.onHover.background = sButton.onActive.background = Fill(Selected);
        sButton.normal.textColor = sButton.hover.textColor = sButton.focused.textColor = Ink;
        sButton.active.textColor = sButton.onNormal.textColor = sButton.onHover.textColor = sButton.onActive.textColor = Color.white;
        sSelected = new GUIStyle(sButton) { fontStyle = FontStyle.Bold };
        sSelected.normal.background = sSelected.hover.background = Fill(Selected);
        sSelected.normal.textColor = sSelected.hover.textColor = Color.white;
        int b = Mathf.Max(2, (int)S(3));
        sNext = new GUIStyle(sButton) { fontStyle = FontStyle.Bold, border = new RectOffset(b, b, b, b) };
        sNext.normal.background = Framed(ButtonGrey, b);
        sNext.hover.background = Framed(Hover, b);
        // Scroll bars and the time slider grow with the text.
        var skin = GUI.skin;
        skin.verticalScrollbar.fixedWidth = skin.verticalScrollbarThumb.fixedWidth = S(14);
        skin.horizontalSlider.fixedHeight = S(12);
        skin.horizontalSliderThumb.fixedWidth = skin.horizontalSliderThumb.fixedHeight = S(18);
    }

    // One row of choices: the label, then the options; the current one is dark.
    // suggest: the option to frame as the next action, or -1.
    int Choice(string label, int current, int suggest, params string[] options)
    {
        GUILayout.BeginHorizontal();
        GUILayout.Label(label, sText, GUILayout.Width(S(118)), GUILayout.Height(S(34)));
        for (int i = 0; i < options.Length; i++)
        {
            var style = i == current ? sSelected : i == suggest ? sNext : sButton;
            if (GUILayout.Button((i == suggest && i != current ? "\u25B6 " : "") + options[i], style)) current = i;
        }
        GUILayout.EndHorizontal();
        return current;
    }

    // An action button; the suggested one is framed and starts with a triangle.
    bool Act(string text, bool suggested) => GUILayout.Button((suggested ? "\u25B6 " : "") + text, suggested ? sNext : sButton);

    static string Bit(float v, string name) => (v > 0 ? "\u25A0 1  " : "\u25A1 0  ") + name;

    void OnGUI()
    {
        if (run == null) return;
        MakeStyles();
        var f = live ? current : Row;
        GUILayout.BeginArea(new Rect(S(10), S(10), PanelPixels - S(10), Screen.height - S(20)), sPanel);
        GUILayout.Label("LICHTTEST TWIN", sTitle);
        scroll = GUILayout.BeginScrollView(scroll, false, false, GUIStyle.none, GUI.skin.verticalScrollbar);
        GUILayout.BeginVertical(GUILayout.Width(PanelPixels - S(46)));
        ModeGroup();
        GUILayout.BeginVertical(sGroup);
        GUILayout.Label("SEQUENCE   " + StepText(f.step), sHead);
        GUILayout.EndVertical();
        FaultGroup(f);
        if (live) ControlsGroup();
        MeasureGroup(f, live ? held : HeldAt(run, (int)cursor));
        IoGroup(f);
        GUILayout.EndVertical();
        GUILayout.EndScrollView();
        GUILayout.EndArea();
        float x = PanelPixels + S(5);
        if (Screen.width - x >= S(400)) view = GUI.Toolbar(new Rect(x + S(10), S(14), S(380), S(34)), view, views, sButton);
        if (!live) Timeline();
    }

    void ModeGroup()
    {
        GUILayout.BeginVertical(sGroup);
        if (live)
        {
            if (linkLost) GUILayout.Label("\u25CB LINK LOST  no answer for " + (Time.realtimeSinceStartup - last).ToString("0") + " s", sWarning, GUILayout.Height(S(28)));
            else GUILayout.Label("\u25CF Connected to the CODESYS simulation", sText, GUILayout.Height(S(28)));
            GUILayout.Label("Desktop simulation, not a Siemens PLC.", sDim);
            GUILayout.Label($"Snapshot {cycles}, {plcStepMs:0} ms PLC time after the last", sDim);
        }
        else
        {
            GUILayout.Label("\u25CF REPLAY  Python model trace", sText, GUILayout.Height(S(28)));
            GUILayout.Label("Recorded from sim/lichttest_model.py, 50 ms rows.", sDim);
            GUILayout.BeginHorizontal();
            for (int j = 0; j < Scenarios.Length; j++) if (GUILayout.Button(Scenarios[j], j == scenario ? sSelected : sButton)) LoadScenario(j);
            GUILayout.EndHorizontal();
        }
        GUILayout.EndVertical();
    }

    // Fixed height with its own scroll, so the controls below never move.
    void FaultGroup(Frame f)
    {
        GUILayout.BeginVertical(sGroup);
        GUILayout.Label("ALARMS AND MESSAGES", sHead);
        alarmScroll = GUILayout.BeginScrollView(alarmScroll, false, false, GUIStyle.none, GUI.skin.verticalScrollbar, GUILayout.Height(S(72)));
        int shown = 0;
        if (f.fault > 0) { GUILayout.Label("\u25B2 " + Fault(f.fault), sAlarm); shown++; }
        if (f.warning > 0) { GUILayout.Label("\u25C6 " + Fault(f.warning), sWarning); shown++; }
        if (f.step == 110) { GUILayout.Label("\u25C6 NOK: put the module in the reject box", sWarning); shown++; }
        if (f.horn > 0) { GUILayout.Label("\u25C6 Horn on", sWarning); shown++; }
        if (shown == 0) GUILayout.Label(f.step == 100 ? "\u25CB No abnormal state. Result OK, remove the module" : "\u25CB No abnormal state", sText);
        GUILayout.EndScrollView();
        GUILayout.EndVertical();
    }

    // ---------------------------------------------------------------- measured values

    // The values of the last test while its power was on, and its verdict.
    public struct Reading
    {
        public bool has;
        public float volt, amp, lux;
        public int verdict;   // 0 none yet, 100 OK, 110 NOK: the step the PLC went to
    }

    // Follows the rows: a new test clears the reading, every powered row
    // replaces it, and step 100 or 110 adds the verdict.
    public static Reading Hold(Reading r, Frame f)
    {
        if (f.power > 0) return new Reading { has = true, volt = f.volt, amp = f.amp, lux = f.lux };
        if (f.step >= 20 && f.step <= 30) return default;   // clamp, pins down: a new test before power on
        if (r.has && (f.step == 100 || f.step == 110)) r.verdict = (int)f.step;
        return r;
    }

    public static Reading HeldAt(Frame[] rows, int upTo)
    {
        var r = default(Reading);
        for (int i = 0; i <= upTo && i < rows.Length; i++) r = Hold(r, rows[i]);
        return r;
    }

    // "U  12.00 V  11.40-12.60 V  OK": value, limit, verdict. No verdict without a value.
    public static string ValueLine(Bar b, float value, bool judged, out bool bad)
    {
        bool low = value < b.ok0, high = value > b.ok1;
        bad = judged && (low || high);
        string limit = b.ok1 < b.hi ? Format(b.fmt, b.ok0).Split(' ')[0] + "-" + Format(b.fmt, b.ok1) : "min " + Format(b.fmt, b.ok0);
        string shown = judged ? Format(b.fmt, value) : "-- " + Format(b.fmt, 0).Split(' ')[1];
        string verdict = !judged ? "" : low ? "LOW" : high ? "HIGH" : "OK";
        return $"{(bad ? "\u25C6" : " ")}{b.name} {shown,9}   {limit,-13}  {verdict}";
    }

    void MeasureGroup(Frame f, Reading h)
    {
        GUILayout.BeginVertical(sGroup);
        GUILayout.Label("MEASURED  (recipe LM-12)", sHead);
        bool powered = f.power > 0;
        float[] values = powered ? new[] { f.volt, f.amp, f.lux } : new[] { h.volt, h.amp, h.lux };
        for (int i = 0; i < 3; i++)
            GUILayout.Label(ValueLine(look.bars[i], values[i], powered || h.has, out bool bad), bad ? sMonoWarn : sMono);
        string note = powered ? "Test power on, values now"
            : h.has ? "Last test, values while its power was on. Verdict " + (h.verdict == 100 ? "OK" : h.verdict == 110 ? "NOK" : "not yet")
            : f.step >= 20 && f.step <= 90 ? "Test running, power not on yet" : "No test measured yet";
        GUILayout.Label(note, sDimWrap);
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
        GUILayout.Label(live ? "INPUTS (as the PLC reads them)" : "INPUTS (model)", sHead);
        foreach (var (v, n) in new[] { (f.estopOk, "DI_EStopOk"), (f.guardClosed, "DI_GuardClosed"), (f.part, "DI_PartPresent"),
                 (f.clampClosed, "DI_ClampClosed"), (f.clampOpen, "DI_ClampOpen"), (f.pinsDown, "DI_PinsDown"),
                 (f.pinsUp, "DI_PinsUp"), (f.slot, "DI_RejectSlot") })
            GUILayout.Label(Bit(v, n), sMono);
        GUILayout.EndVertical();
    }

    void Timeline()
    {
        float x = PanelPixels + S(5), w = Screen.width - x - S(10);
        GUILayout.BeginArea(new Rect(x, Screen.height - S(58), w, S(48)), sPanel);
        GUILayout.BeginHorizontal();
        if (GUILayout.Button(paused ? "Play" : "Pause", sButton, GUILayout.Width(S(80)))) paused = !paused;
        if (GUILayout.Button("Restart", sButton, GUILayout.Width(S(80)))) LoadScenario(scenario);
        if (GUILayout.Button(speed == 1 ? "1x" : speed == 0.5f ? "0.5x" : "0.25x", sButton, GUILayout.Width(S(60))))
            speed = speed == 1 ? 0.5f : speed == 0.5f ? 0.25f : 1;
        GUILayout.Space(S(8));
        GUILayout.BeginVertical();
        GUILayout.Space(S(10));
        float next = GUILayout.HorizontalSlider(cursor, 0, run.Length - 1, GUILayout.ExpandWidth(true));
        GUILayout.EndVertical();
        if (Mathf.Abs(next - cursor) > 0.01f) { cursor = next; paused = true; }
        GUILayout.Label($"t {cursor * RowSeconds:0.00} s", sMono, GUILayout.Width(S(90)));
        GUILayout.EndHorizontal();
        GUILayout.EndArea();
    }

    // ---------------------------------------------------------------- window

    // Windowed, centred and sized to the screen's work area, unless the
    // command line gives a size (the checks use fixed sizes).
    static IEnumerator FitWindow()
    {
        if (Application.isEditor || Environment.GetCommandLineArgs().Contains("-screen-width")) yield break;
        var d = Screen.mainWindowDisplayInfo;
        var a = d.workArea;
        if (a.width <= 0 || a.height <= 0) yield break;
        int w = (int)(a.width * 0.9f), h = (int)(a.height * 0.85f);
        Screen.SetResolution(w, h, FullScreenMode.Windowed);
        yield return null;
        yield return Screen.MoveMainWindowTo(d, new Vector2Int(a.x + (a.width - w) / 2, a.y + (a.height - h) / 2));
    }
}
