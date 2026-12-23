# Live link between the CODESYS integrated simulation and the Unity player.
# Runs in the CODESYS script runtime (IronPython 2.7), started by
# ../Start-Live.cmd. The protocol is in README.md, section "Live link".
import scriptengine as se
import os, sys, shutil, tempfile, traceback, time
from System.Diagnostics import Process, ProcessStartInfo
from System.Net import IPAddress
from System.Net.Sockets import TcpListener
from System.IO import StreamReader, StreamWriter
from System.Text import UTF8Encoding

here = os.path.dirname(os.path.abspath(sys.argv[0] if sys.argv and sys.argv[0] else __file__))
root = os.path.dirname(here)
testing = os.environ.get('TWIN_TEST', '') == '1'
log = open(os.path.join(here, 'closed-loop-test.log' if testing else 'live.log'), 'w')

# What the player sends, and what it gets back, in this order.
INPUTS = 'partIn guardOpen fLedDim estop start reset putInReject'.split()
FIELDS = '''
    Hmi.stepNo DQ_ClampClose DQ_PinsDown DI_GuardClosed DI_PartPresent DQ_TestPower
    Hmi.uNow Hmi.iNow Hmi.luxNow DQ_LampGreen DQ_LampYellow DQ_LampRed DI_RejectSlot
    Hmi.okCount Hmi.nokCount Hmi.warning Hmi.fault
    DI_ClampClosed DI_ClampOpen DI_PinsDown DI_PinsUp
    DQ_StartLamp DQ_RejectUnlock DQ_Horn DI_EStopOk PlcMs'''.split()


def note(text):
    log.write(str(text) + '\n')
    log.flush()


def add_snapshot(project):
    """Let the PLC build the whole reply in one scan. Single online reads
    would mix values from several scans."""
    pou = [o for o in project.find('PLC_PRG', True) if hasattr(o, 'textual_implementation')][0]
    pou.textual_declaration.replace(
        pou.textual_declaration.text + '\r\nVAR UnityState, UnityBuf : STRING(255); END_VAR\r\n')
    # Built in UnityBuf and copied once at the end, so an online read never
    # sees a half-built string.
    lines = ["UnityBuf := '';"]
    for name in FIELDS:
        if name == 'PlcMs':
            value = 'TO_STRING(TIME_TO_UDINT(TIME()))'
        elif name.startswith(('DI_', 'DQ_')):
            value = "SEL(" + name + ", '0', '1')"
        else:
            value = 'TO_STRING(' + name + ')'
        lines.append('UnityBuf := CONCAT(UnityBuf, ' + value + ');')
        if name != FIELDS[-1]:
            lines.append("UnityBuf := CONCAT(UnityBuf, ' ');")
    lines.append('UnityState := UnityBuf;')
    pou.textual_implementation.replace(
        pou.textual_implementation.text + '\r\n' + '\r\n'.join(lines))


def start_player(port):
    # LIVE_PLAYER replaces the Unity player, to test the link without Unity.
    exe = os.environ.get('LIVE_PLAYER') or os.path.join(root, 'LocalDemo', 'Lichttest.exe')
    args = '-livePort %d -screen-fullscreen 0 -logFile "%s"' % (port, os.path.join(here, 'live-player.log'))
    if testing:
        args += ' -testLoop'
    info = ProcessStartInfo(exe, args)
    info.UseShellExecute = False
    # The player would inherit a compatibility layer of the IDE (such as DPI
    # scaling). Windows then stretches its window and the text is blurred.
    if os.environ.get('__COMPAT_LAYER'):
        info.EnvironmentVariables.Remove('__COMPAT_LAYER')
    return Process.Start(info)


def read_state(plc):
    # The online read is not tied to the scan, so a torn string can still come
    # back now and then: read again before giving up.
    for attempt in range(5):
        state = str(plc.read_value('PLC_PRG.UnityState')).strip().strip("'").replace(',', '.')
        if len(state.split()) == len(FIELDS):
            return state
        se.system.delay(10)
    raise ValueError('Snapshot ' + state)


def loop(plc):
    written = {}

    def put(name, value):
        if written.get(name) != value:
            written[name] = value
            plc.set_prepared_value('PLC_PRG.' + name, value)

    def write():
        try:
            plc.write_prepared_values()
        except ValueError as e:
            # CODESYS sometimes drops an old reference in its prepared list
            # after a few minutes online. Prepare all values and write again.
            note('Write retried after: %s' % str(e).splitlines()[0])
            for name, value in written.items():
                plc.set_prepared_value('PLC_PRG.' + name, value)
            plc.write_prepared_values()

    listener = TcpListener(IPAddress.Loopback, 0)
    listener.Start()
    player = start_player(listener.LocalEndpoint.Port)
    note('Player PID %d, port %d' % (player.Id, listener.LocalEndpoint.Port))
    started = last = time.time()
    count = longest = 0
    client = previous = None
    try:
        while not player.HasExited:
            if time.time() - last > 35:
                raise RuntimeError('No player heartbeat')
            if client is None:
                if not listener.Pending():
                    se.system.delay(15)
                    continue
                client = listener.AcceptTcpClient()
                client.NoDelay = True
                stream = client.GetStream()
                reader = StreamReader(stream, UTF8Encoding(False))
                writer = StreamWriter(stream, UTF8Encoding(False))
                writer.NewLine = '\n'
                writer.AutoFlush = True
                last = time.time()
                continue
            if not stream.DataAvailable:
                se.system.delay(2)
                continue
            line = reader.ReadLine()
            if line is None:
                break
            values = map(int, line.split())
            for name, value in zip(INPUTS, values):
                put('SimCtrl.' + name, 'TRUE' if value else 'FALSE')
            if values[INPUTS.index('start')]:
                put('Hmi.serial', "'U%08d'" % values[7])
            if values != previous:
                write()
            previous = values
            se.system.delay(20)   # at least one 10 ms scan with the new inputs
            state = read_state(plc)
            writer.WriteLine(state)
            longest = max(longest, len(state))
            if testing or count % 30 == 0:
                note('%d %s' % (count, state))
            count += 1
            last = time.time()
    finally:
        if client:
            client.Close()
        listener.Stop()
    note('Exchanges %d in %.1f s, player exit %d, longest reply %d of 255 characters'
         % (count, time.time() - started, player.ExitCode, longest))
    if testing:
        assert count > 5 and player.ExitCode == 0 and longest < 255
        note('CLOSED LOOP PASS')


tmp = tempfile.mkdtemp(prefix='UnityPLC')
project = None
try:
    # Work on a copy, so the project in this folder stays as Build.cmd made it.
    path = os.path.join(tmp, 'Lichttest.project')
    shutil.copy(os.path.join(here, 'Lichttest.project'), path)
    project = se.projects.open(path, update_flags=se.VersionUpdateFlags.NoUpdates | se.VersionUpdateFlags.SilentMode)
    device = project.find('Device', False)[0]
    device.set_simulation_mode(True)
    if not device.get_simulation_mode():
        raise RuntimeError('Simulation required')
    app = project.active_application
    add_snapshot(project)
    app.build()
    for category in se.system.get_message_categories():
        for message in se.system.get_messages(category):
            if 'error' in str(message).lower():
                note(str(message)[:180])
    with se.online.create_online_application(app) as plc:
        plc.timeout = 15000
        plc.login(se.OnlineChangeOption.Never, False)
        try:
            plc.start()
            se.system.delay(900)
            loop(plc)
        finally:
            plc.stop()
            plc.logout()
except:
    note(traceback.format_exc())
    raise
finally:
    if project:
        project.close()
    log.close()
    shutil.rmtree(tmp, ignore_errors=True)
