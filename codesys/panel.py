# -*- coding: utf-8 -*-
# The native operator panel (Application > OperatorPanel), drawn by build.py
# through the CODESYS visualization scripting API. Edit LAYOUT, then run
# Build.cmd. Runs in the CODESYS script runtime (IronPython 2.7).
#
# Look: ISA-101 style as in Codex/HMI-Style.md. Grey background, colour only
# for a fault (red, with a white square) and a warning (yellow, with a black
# circle).
# Every state is also a word. The display texts come from src/PanelText.st.
import System, clr
clr.AddReference('System.Drawing')
from System.Drawing import Color, Font, FontStyle

BG = 0xDCDCDC       # screen background
FIELD = 0xF0F0F0    # value fields, text TEXT: 15.3:1
TEXT = 0x1A1A1A
HEAD = 0x3C3C3C     # header, text white: 11.0:1
WHITE = 0xFFFFFF
BUTTON = 0xC8C8C8   # buttons, text TEXT: 11.1:1
FRAME = 0x8C8C8C
RED = 0xC00000      # fault, text white: 6.5:1
YELLOW = 0xFFD200   # warning, text TEXT: 12.0:1

def box(x, y, w, h, text='', var=None, fill=FIELD, fg=TEXT, frame=FRAME, size=14, bold=False, align='LEFT', hide=None, edit=None, kind='Rectangle'):
    """A rectangle with a text. var fills the %s/%d/%f in text. hide: BOOL, TRUE hides it.
    edit: (dialog, min, max, title) makes a click open an input dialog for var."""
    return dict(kind=kind, x=x, y=y, w=w, h=h, text=text, var=var, fill=fill, fg=fg, frame=frame,
                size=size, bold=bold, align=align, hide=hide, edit=edit)

def label(x, y, w, h, text, size=14, bold=False, fg=TEXT):
    return box(x, y, w, h, text, fill=BG, frame=BG, size=size, bold=bold, fg=fg)

def mark(x, y, size, fill, kind, hide):
    """Alarm symbol, drawn as a shape: a STRING literal cannot hold symbol characters."""
    return box(x, y, size, size, fill=fill, frame=fill, hide=hide, kind=kind)

def toggle(x, y, w, h, text, var, state):
    """Two-state switch: each click flips var. The text shows the state word from state.
    Drawn as a framed rectangle: a toggled Button takes the pressed look of the visu
    style (turquoise text on grey), which cannot be set per element."""
    d = box(x, y, w, h, text, state, fill=BUTTON, frame=TEXT, align='HCENTER')
    d['toggle'] = var
    return d

def push(x, y, w, h, text, var):
    """Momentary push button: var is TRUE while the button is pressed."""
    return dict(kind='Button', x=x, y=y, w=w, h=h, text=text, tap=var, size=14, bold=True)

P = 'PLC_PRG.'
T = 'PanelText.'
LAYOUT = [
    box(0, 0, 1000, 640, fill=BG, frame=BG),
    box(0, 0, 520, 50, ' Lichttest S7   Operator panel, simulation', fill=HEAD, frame=HEAD, fg=WHITE, size=16, bold=True),
    box(520, 0, 480, 50, '%s ', T + 'stepText', fill=HEAD, frame=HEAD, fg=WHITE, size=16, bold=True, align='RIGHT'),

    label(10, 60, 90, 36, 'Fault', bold=True),
    box(100, 60, 890, 36, ' %s', T + 'faultText'),
    box(100, 60, 890, 36, '         FAULT  %s', T + 'faultText', fill=RED, frame=RED, fg=WHITE, bold=True, hide=T + 'hideFault'),
    mark(112, 70, 16, WHITE, 'Rectangle', T + 'hideFault'),
    label(10, 100, 90, 36, 'Warning', bold=True),
    box(100, 100, 890, 36, ' %s', T + 'warnText'),
    box(100, 100, 890, 36, '         WARNING  %s', T + 'warnText', fill=YELLOW, frame=TEXT, bold=True, hide=T + 'hideWarn'),
    mark(112, 110, 16, TEXT, 'Ellipse', T + 'hideWarn'),
    label(10, 140, 90, 40, 'Next step', bold=True),
    box(100, 140, 890, 40, ' %s', T + 'nextText', fill=WHITE, frame=HEAD, size=16, bold=True),

    label(10, 192, 480, 28, 'Live values (0 while the test power is off)', bold=True),
    label(10, 225, 150, 30, 'Voltage now'),
    box(160, 225, 150, 30, '%.2f V ', P + 'Hmi.uNow', align='RIGHT'),
    label(10, 260, 150, 30, 'Current now'),
    box(160, 260, 150, 30, '%.3f A ', P + 'Hmi.iNow', align='RIGHT'),
    label(10, 295, 150, 30, 'Light now'),
    box(160, 295, 150, 30, '%.0f lx ', P + 'Hmi.luxNow', align='RIGHT'),
    label(10, 335, 150, 30, 'Shift counters'),
    box(160, 335, 150, 30, ' OK  %d', P + 'Hmi.okCount'),
    box(320, 335, 170, 30, ' NOK  %d', P + 'Hmi.nokCount'),

    label(510, 192, 480, 28, 'Last result (kept until the next test)', bold=True),
    label(510, 225, 150, 30, 'Serial'),
    box(660, 225, 330, 30, ' %s', P + 'Hmi.last.serial'),
    label(510, 260, 150, 30, 'Verdict'),
    box(660, 260, 330, 30, ' %s', T + 'verdictText', bold=True),
    label(510, 295, 150, 30, 'Voltage'),
    box(660, 295, 150, 30, '%.2f V ', P + 'Hmi.last.u', align='RIGHT'),
    label(510, 330, 150, 30, 'Current'),
    box(660, 330, 150, 30, '%.3f A ', P + 'Hmi.last.i', align='RIGHT'),
    label(510, 365, 150, 30, 'Light'),
    box(660, 365, 150, 30, '%.0f lx ', P + 'Hmi.last.lux', align='RIGHT'),
    box(660, 295, 150, 100, 'not measured', hide=T + 'hideValues', align='HCENTER'),

    label(10, 405, 480, 28, 'Station (click a switch to change it)', bold=True),
    toggle(10, 438, 235, 44, 'Module in fixture: %s', P + 'SimCtrl.partIn', T + 'partText'),
    toggle(255, 438, 235, 44, 'Guard: %s', P + 'SimCtrl.guardOpen', T + 'guardText'),
    toggle(10, 490, 235, 44, 'E-stop: %s', P + 'SimCtrl.estop', T + 'estopText'),
    push(10, 542, 110, 44, 'Start', P + 'SimCtrl.start'),
    push(130, 542, 110, 44, 'Reset', P + 'SimCtrl.reset'),
    push(250, 542, 240, 44, 'Put module in reject box', P + 'SimCtrl.putInReject'),
    label(10, 594, 170, 40, 'Serial (click to type)'),
    box(180, 594, 310, 40, ' %s', P + 'Hmi.serial', frame=HEAD, edit=('Default', '', '', "'Serial number of the module'")),

    label(510, 405, 480, 28, 'Fault simulation', bold=True),
    toggle(510, 438, 235, 44, 'LED dim (NOK test): %s', P + 'SimCtrl.fLedDim', T + 'dimText'),
    toggle(755, 438, 235, 44, 'Clamp stuck (F03): %s', P + 'SimCtrl.fClampStuck', T + 'clampText'),
]

# ---- drawing -----------------------------------------------------------------

def _color(v):
    return Color.FromArgb(255, (v >> 16) & 255, (v >> 8) & 255, v & 255)

def _font(size, bold, fg):
    cfv = None
    for a in System.AppDomain.CurrentDomain.GetAssemblies():
        cfv = cfv or a.GetType('_3S.CoDeSys.PropertyView.ColorFontView')
    f = System.Activator.CreateInstance(cfv, System.Array[System.Object]([_color(fg), Font('Arial', float(size), FontStyle.Bold if bold else FontStyle.Regular)]))
    f.FontName = 'Arial'   # stays empty otherwise, and the visu code generation fails on it
    return f

def _paths(e):
    # The API takes the property path as shown in the IDE, in the IDE language.
    # Map the language neutral member ids to those paths. Tap and Toggle are
    # found by their children, since their own ids are translated.
    m = {}
    def walk(n, parent):
        ids = [n.GetChild(i).Id for i in range(n.ChildCount)]
        key = 'Tap' if 'bTapFalse' in ids else 'Toggle' if 'bToggleOnCapturedUp' in ids else n.Id
        m[parent + '/' + key if parent in ('Tap', 'Toggle') else key] = n.Path
        for i in range(n.ChildCount):
            walk(n.GetChild(i), key)
    walk(e.ReadOnlyElement.GetPropertyRootNode(), '')
    return m

def make(app, layout=LAYOUT, name='OperatorPanel'):
    asm = [a for a in System.AppDomain.CurrentDomain.GetAssemblies() if a.GetName().Name == 'ScriptDriverVisualization.plugin'][0]
    ns = '_3S.CoDeSys.ScriptDriverVisualization.VisualObject.'
    kinds, events = asm.GetType(ns + 'VisualElementType'), asm.GetType(ns + 'InputActionEventType')
    v = app.create_visualobject(name)
    v.begin_modify()
    try:
        for it in layout:
            e = v.visual_element_list.add_element(System.Enum.Parse(kinds, it['kind']))
            m = _paths(e)
            def put(key, value):
                e.set_property(m[key], value)
            put('m_StaticPosition.iX', it['x'])
            put('m_StaticPosition.iY', it['y'])
            put('m_StaticPosition.iWidth', it['w'])
            put('m_StaticPosition.iHeight', it['h'])
            put('m_StaticTexts.pstText', it['text'])
            if it.get('var'):
                put('m_pTextChanges..pVarText', it['var'])
            if it['kind'] != 'Button':
                put('m_StaticColors.NormalColors.dwFillColor', _color(it['fill']))
                put('m_StaticColors.NormalColors.dwFrameColor', _color(it['frame']))
                put('m_pStaticTextProperties..HorizontalAlignment', it['align'])
                put('m_pStaticTextProperties..Font', _font(it['size'], it['bold'], it['fg']))
            else:
                put('m_StaticColors.dwNormalColor', _color(BUTTON))
                put('m_pStaticTextProperties..Font', _font(it['size'], it['bold'], TEXT))
            if it.get('hide'):
                put('m_pStateVariables..State.bInvisible', it['hide'])
            if it.get('tap'):
                put('Tap/pVariable', it['tap'])
            if it.get('toggle'):
                put('Toggle/pVariable', it['toggle'])
                # A switched-on rectangle is drawn in its alarm colours (pink, red frame).
                # Keep the same neutral look: the text names the state.
                if it['kind'] != 'Button':
                    put('m_StaticColors.AlarmColors.dwFillColor', _color(it['fill']))
                    put('m_StaticColors.AlarmColors.dwFrameColor', _color(it['frame']))
            if it.get('edit'):
                dialog, lo, hi, title = it['edit']
                f = v.input_action_factory
                e.add_input_action(f.create_write_variable('', dialog, lo, hi, title, False, True),
                                   System.Enum.Parse(events, 'OnMouseClick'))
    finally:
        v.end_modify()
    return len(layout)
