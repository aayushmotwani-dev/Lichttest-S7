# Runs Lichttest.project in the CODESYS integrated simulation (PLCWinNT) and
# checks the key scenarios of sim/test_lichttest.py. Expected values are the
# ones the Python model gives for the same inputs. Start with Test-PLC.cmd.
import scriptengine as se
import os,sys,re,shutil,tempfile,traceback,codecs
here=os.path.dirname(os.path.abspath(sys.argv[0] if sys.argv and sys.argv[0] else __file__))
log=codecs.open(os.path.join(here,'last-test.log'),'w','utf8')
checks=[0]
def note(s):
    log.write(unicode(s)+'\n')
    log.flush()
def test(plc):
    def read(k):
        return str(plc.read_value('PLC_PRG.'+k)).strip().upper().split('#')[-1]
    def write(k,v):
        plc.set_prepared_value('PLC_PRG.'+k,str(v))
        plc.write_prepared_values()
        se.system.delay(400)   # read_value lags by about 200 ms
    def pulse(k):
        write(k,'TRUE')
        write(k,'FALSE')
    def ms(k):
        return sum(int(n)*{'H':3600000,'M':60000,'S':1000,'MS':1}[u] for n,u in re.findall(r'(\d+)(MS|H|M|S)',read(k)))
    def done(k,actual,ok,want):
        checks[0]+=1
        note('%s=%s expected %s'%(k,actual,want))
        assert ok,k
    def check(k,v,polls=50):
        for i in range(polls):
            if read(k)==v:break
            se.system.delay(110)
        actual=read(k)
        done(k,actual,actual==v,v)
    def near(k,v,tol):
        actual=float(read(k))
        done(k,actual,abs(actual-v)<=tol,'%s +-%s'%(v,tol))
    def stays(k,v,t=1200):
        # the value must not change for t ms
        for i in range(t//100):
            assert read(k)==v,k+' changed to '+read(k)
            se.system.delay(100)
        done(k,read(k),read(k)==v,v+' for %d ms'%t)
    def fresh():
        plc.stop()
        plc.reset(se.ResetOption.Cold)
        plc.start()
        check('Hmi.stepNo','10')
    def begin(serial):
        write('Hmi.serial',"'%s'"%serial)
        write('SimCtrl.partIn','TRUE')
        pulse('SimCtrl.start')
    def reset_to_ready():
        pulse('SimCtrl.reset')
        check('Hmi.stepNo','10')

    note('-- A2 A3 A5 A6: OK cycle, part out, no serial, retest')
    fresh()
    begin('DEMO-001')
    check('Hmi.stepNo','100')
    check('Hmi.last.isOk','TRUE')
    check('Hmi.last.reason','0')
    check('Hmi.last.variantName',"'LM-12'")
    near('Hmi.last.u',12.0,0.01)
    near('Hmi.last.i',0.35,0.001)
    near('Hmi.last.lux',1000.0,1.0)
    t=ms('Hmi.last.cycleTime')
    done('Hmi.last.cycleTime',t,2600<=t<=2900,'2600..2900 ms')
    write('SimCtrl.partIn','FALSE')
    check('Hmi.stepNo','10')
    check('Hmi.serial',"''")
    write('SimCtrl.partIn','TRUE')
    pulse('SimCtrl.start')
    check('Hmi.warning','8')
    stays('Hmi.stepNo','10')
    begin('DEMO-001')
    check('Hmi.stepNo','100')
    check('Hmi.last.retest','TRUE')
    check('Hmi.total','2')
    check('Hmi.firstTested','1')
    write('SimCtrl.partIn','FALSE')
    check('Hmi.stepNo','10')

    note('-- Start needs Stop not pressed')
    write('SimCtrl.stop','TRUE')
    begin('S-2')
    stays('Hmi.stepNo','10')
    check('DQ_ClampClose','FALSE')
    write('SimCtrl.stop','FALSE')

    note('-- B6 B9: dim LED, reject counted only after the part passed the slot')
    write('SimCtrl.fLedDim','TRUE')
    begin('S-3')
    check('Hmi.stepNo','110')
    check('Hmi.last.reason','6')
    check('Hmi.nokCount','1')
    check('DQ_RejectUnlock','TRUE')
    write('SimCtrl.fLedDim','FALSE')
    write('SimCtrl.fRejectMissed','TRUE')
    pulse('SimCtrl.putInReject')
    check('DI_PartPresent','FALSE')
    stays('Hmi.stepNo','110')
    write('SimCtrl.fRejectMissed','FALSE')
    write('SimCtrl.partIn','TRUE')
    pulse('SimCtrl.putInReject')
    check('Hmi.stepNo','10')

    note('-- B10: hard short above RAW_MAX gives a SHORT verdict')
    write('SimCtrl.fLedHardShort','TRUE')
    begin('S-4')
    check('Hmi.stepNo','110')
    check('Hmi.warning','6')
    check('Hmi.fault','0')
    check('Hmi.last.reason','1')
    check('Hmi.last.isOk','FALSE')
    write('SimCtrl.fLedHardShort','FALSE')
    pulse('SimCtrl.putInReject')
    check('Hmi.stepNo','10')

    note('-- C16: 32767 while powered is a SHORT, still high after power off is F07')
    fresh()
    begin('S-5')
    check('DQ_TestPower','TRUE')
    write('SimCtrl.fCurrentWire','TRUE')
    check('Hmi.stepNo','900')
    check('Hmi.fault','7')
    check('Hmi.warning','6')
    check('Hmi.total','0')
    pulse('SimCtrl.reset')
    check('Hmi.stepNo','110')
    check('Hmi.last.reason','1')
    check('Hmi.total','1')
    write('SimCtrl.fCurrentWire','FALSE')
    pulse('SimCtrl.putInReject')
    check('Hmi.stepNo','10')

    note('-- C7: broken light wire before power, F07 and no record')
    write('SimCtrl.fLightWire','TRUE')
    begin('S-6')
    check('Hmi.stepNo','900')
    check('Hmi.fault','7')
    check('Results.stored','1')
    write('SimCtrl.fLightWire','FALSE')
    reset_to_ready()

    note('-- C15: clamp and pins end positions lost while powered')
    begin('S-7')
    check('DQ_TestPower','TRUE')
    write('SimCtrl.fClampStuck','TRUE')
    check('Hmi.fault','3')
    check('DQ_TestPower','FALSE')
    write('SimCtrl.fClampStuck','FALSE')
    reset_to_ready()
    begin('S-8')
    check('DQ_TestPower','TRUE')
    write('SimCtrl.fPinsStuck','TRUE')
    check('Hmi.fault','4')
    write('SimCtrl.fPinsStuck','FALSE')
    reset_to_ready()

    note('-- C4 C9 C1: guard open, part removed, E-stop')
    begin('S-9')
    check('DQ_TestPower','TRUE')
    write('SimCtrl.guardOpen','TRUE')
    check('Hmi.fault','2')
    write('SimCtrl.guardOpen','FALSE')
    reset_to_ready()
    begin('S-10')
    check('DQ_TestPower','TRUE')
    write('SimCtrl.partIn','FALSE')
    check('Hmi.fault','10')
    write('SimCtrl.partIn','TRUE')
    reset_to_ready()
    begin('S-11')
    check('DQ_TestPower','TRUE')
    write('SimCtrl.estop','TRUE')
    check('Hmi.stepNo','900')
    check('Hmi.fault','1')
    check('DQ_TestPower','FALSE')
    write('SimCtrl.estop','FALSE')
    reset_to_ready()
    check('Results.stored','1')

    note('-- D1 E5: Stop gives an ABORTED record, the retest search skips it')
    begin('AB-1')
    check('DQ_TestPower','TRUE')
    write('SimCtrl.stop','TRUE')
    check('Hmi.warning','11')
    check('Hmi.stepNo','10')
    check('Hmi.last.aborted','TRUE')
    check('Hmi.last.measured','FALSE')
    near('Hmi.last.u',0.0,0.0)
    check('Hmi.abortedCount','1')
    check('Hmi.total','1')
    write('SimCtrl.stop','FALSE')
    begin('AB-1')
    check('Hmi.stepNo','100')
    check('Hmi.last.retest','FALSE')
    check('Hmi.firstTested','2')
    write('SimCtrl.partIn','FALSE')
    check('Hmi.stepNo','10')

    note('-- Key switch to Manual during a test: ABORTED record, then Manual')
    begin('AB-2')
    check('DQ_TestPower','TRUE')
    write('SimCtrl.manual','TRUE')
    check('Hmi.stepNo','200')
    check('Hmi.abortedCount','2')
    check('Hmi.last.serial',"'AB-2'")

    note('-- D4 D5 D6 D9: clamp interlock in Manual')
    write('Hmi.manPins','TRUE')
    check('Hmi.manPins','FALSE')
    check('DQ_PinsDown','FALSE')
    write('Hmi.manClamp','TRUE')
    check('DI_ClampClosed','TRUE')
    write('Hmi.manPins','TRUE')
    check('DI_PinsDown','TRUE')
    write('Hmi.manPower','TRUE')
    check('DQ_TestPower','TRUE')
    write('SimCtrl.guardOpen','TRUE')
    check('Hmi.manPower','FALSE')
    check('DQ_TestPower','FALSE')
    write('SimCtrl.guardOpen','FALSE')
    write('SimCtrl.manual','FALSE')
    check('Hmi.stepNo','10')
    check('Hmi.abortedCount','2')
    note('Lichttest SIMULATION PASS, %d checks'%checks[0])

n='Lichttest'
tmp=tempfile.mkdtemp()
path=os.path.join(tmp,n+'.project')
shutil.copy(os.path.join(here,n+'.project'),path)
p=se.projects.open(path,update_flags=se.VersionUpdateFlags.NoUpdates|se.VersionUpdateFlags.SilentMode)
try:
    dev=p.find('Device',False)[0]
    dev.set_simulation_mode(True)
    if not dev.get_simulation_mode():raise RuntimeError('No simulation')
    app=p.active_application
    app.build()
    with se.online.create_online_application(app) as plc:
        plc.timeout=15000
        plc.login(se.OnlineChangeOption.Never,False)
        assert plc.is_logged_in
        try:
            plc.start()
            test(plc)
        finally:
            plc.stop()
            plc.logout()
except:
    note(traceback.format_exc())
    raise
finally:
    p.close()
    log.close()
    shutil.rmtree(tmp,ignore_errors=True)
