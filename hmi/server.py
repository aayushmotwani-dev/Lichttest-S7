"""Loopback-only training panel for Lichttest S7. No PLC or network I/O."""
import csv
import io
import json
import math
import os
import re
import secrets
import sys
import threading
import time
import webbrowser
from collections import deque
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'sim'))
from lichttest_model import Station

FILES = {'/': 'index.html', '/ui.js': 'ui.js', '/style.css': 'style.css',
         '/station.png': '../docs/station.png', '/detail.png': '../docs/station-detail.png'}
TYPES = {'.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.png': 'image/png'}
REASON = ['OK', 'SHORT', 'U_LOW', 'U_HIGH', 'I_LOW', 'I_HIGH', 'LUX_LOW']
CASES = ['', 'fLedDim', 'fLedOpen', 'fLedShort', 'fLedHardShort', 'fCurrentHigh',
         'fVoltLow', 'fVoltHigh', 'fLightWire', 'fCurrentWire', 'fClampStuck',
         'fPinsStuck', 'fSupplyOff', 'fRejectMissed']
SERVICE = {'manual','manClamp','manPins','manPower','cal','shift','inject'}


def require(condition):
    if not condition:
        raise ValueError('Invalid command or state')


def stamp():
    return datetime.now().isoformat(timespec='seconds')


class Panel:
    def __init__(self):
        self.st = Station()
        self.st.SimCtrl.partIn = True
        self.records = deque(maxlen=100)
        self.alarms = deque(maxlen=200)
        self.active = {}
        self.number = 1
        self.seq = 0
        self.lock = threading.Lock()
        self.st.Hmi.serial = 'SN-000001'
        self.pin = os.getenv('LICHTTEST_PIN') or '1200'
        self.key = secrets.token_urlsafe(24)
        self.trace = deque(maxlen=40)

    def scan(self):
        st = self.st
        h = st.Hmi
        before = st.Results.nextIdx
        old_step = h.stepNo
        st.scan()
        if old_step != h.stepNo:
            self.trace.appendleft([st.now-10, h.stepNo, int(st.io.DQ_TestPower)])
        if before != st.Results.nextIdx:
            self.seq += 1
            r = h.last
            self.records.appendleft(dict(vars(r), date=stamp(), id=self.seq,
                verdict='ABORTED' if r.aborted else 'OK' if r.isOk else 'NOK',
                code='ABORTED' if r.aborted else REASON[r.reason]))
        codes = {h.fault, h.warning} - {0}
        for code in self.active.keys() - codes:
            self.active.pop(code)['end'] = stamp()
        for code in codes - self.active.keys():
            event = dict(code=code, start=stamp(), end='', ack=False)
            self.active[code] = event
            self.alarms.appendleft(event)

    def state(self):
        st = self.st
        fb = st.TestSequence_DB
        return dict(h=vars(st.Hmi), io=vars(st.io), sim=vars(st.SimCtrl),
                    recipes=[vars(r) for r in st.Recipe.v.values()],
                    records=list(self.records), active=list(self.active.values())[::-1],
                    history=[a for a in self.alarms if a['end']], stepMs=fb.tStep.ET,
                    samples=fb.nSamples if fb.stepNo==50 else 0, trace=list(self.trace),
                    demo=self.pin=='1200', now=st.now, cycle=fb.tCycle.ET)

    def command(self, data, key=''):
        require(isinstance(data,dict))
        cmd, value = data.get('cmd'), data.get('value')
        require(isinstance(cmd,str))
        if cmd == 'login':
            if not (isinstance(value, str) and value.isascii() and secrets.compare_digest(value, self.pin)):
                raise PermissionError()
            return {'key':self.key}
        if cmd in SERVICE and not secrets.compare_digest(key,self.key):
            raise PermissionError()
        st = self.st
        h, sim, step = st.Hmi, st.SimCtrl, st.Hmi.stepNo
        if cmd == 'start':
            require(step==10 and sim.partIn and not sim.guardOpen and not sim.estop)
            serial = data.get('serial')
            require(isinstance(serial,str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._/-]{0,19}',serial))
            require(value in (1,2) and type(value) is int)
            h.variantNo, h.serial = value, serial
        elif cmd == 'variant':
            require(step==10 and type(value) is int and value in (1,2))
            h.variantNo = value
        elif cmd == 'load':
            require(step in (10,200,900) and not sim.partIn)
            if not h.serial:
                self.number += 1
                h.serial = f'SN-{self.number:06d}'
            sim.partIn = True
        elif cmd == 'remove':
            require(step in (10,100,200) and not st.io.DQ_TestPower and st.io.DI_ClampOpen)
            sim.partIn = False
        elif cmd == 'putInReject':
            require(step==110 and not st.io.DI_RejectSlot)
        elif cmd == 'case':
            require(step in (10,200) and value in CASES)
            for name in CASES[1:]:
                setattr(sim,name,name==value)
        elif cmd == 'clear':
            for name in CASES[1:]:
                setattr(sim,name,False)
        elif cmd == 'inject':
            require(value in CASES[1:])
            setattr(sim,value,not getattr(sim,value))
        elif cmd in ('guardOpen','estop','manual'):
            require(type(value) is bool)
            if cmd=='manual':
                require(step in (10,200))
            setattr(sim,cmd,value)
        elif cmd in ('manPower','manPins','manClamp'):
            require(step==200 and type(value) is bool)
            if value:
                require(not sim.guardOpen and sim.partIn)
                if cmd!='manClamp':
                    require(st.io.DI_ClampClosed and h.manClamp)
                if cmd=='manPower':
                    require(st.io.DI_PinsDown and h.manPins and st.io.DI_SupplyReady)
            elif cmd=='manClamp':
                h.manPins = h.manPower = False
            elif cmd=='manPins':
                h.manPower = False
            setattr(h,cmd,value)
        elif cmd=='cal':
            require(step==200 and not st.io.DQ_TestPower and isinstance(value,list) and len(value)==6)
            for x,lo,hi in zip(value,[.5,.5,.5,-3,-.2,-200],[1.5,1.5,1.5,3,.2,200]):
                require(type(x) in (float,int) and math.isfinite(x) and lo<=x<=hi)
            h.calGain,h.calOffset = value[:3],value[3:]
        elif cmd=='shift':
            require(step==10)
            h.newShift = True
        elif cmd=='ack':
            for a in self.active.values():
                a['ack'] = True
        elif cmd=='reset':
            require(not sim.estop and not sim.guardOpen)
        elif cmd=='stop':
            require(20<=step<=80)
        else:
            raise ValueError()
        if cmd in ('start','stop','reset','putInReject'):
            setattr(sim,cmd,True)
            self.scan()
            setattr(sim,cmd,False)
        self.scan()
        return {'ok':True}

    def clock(self):
        due=time.monotonic()
        while True:
            time.sleep(max(0,due-time.monotonic()))
            with self.lock:
                self.scan()
            due=max(due+.010,time.monotonic()-.05)

    def export(self):
        buf=io.StringIO()
        out=csv.writer(buf)
        out.writerow(['id','local_time','serial','variant','verdict','reason','volts','amps','lux','cycle_ms','retest'])
        for r in self.records:
            values=[round(r[k],n) for k,n in zip(('u','i','lux'),(2,3,0))] if r['measured'] else ['']*3
            out.writerow([r['id'],r['date'],r['serial'],r['variantName'],r['verdict'],r['code'],*values,r['cycleTime'],r['retest']])
        return buf.getvalue().encode()


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def send(self,body,mime='application/json',status=200):
        if not isinstance(body,bytes):
            body=json.dumps(body,default=vars,allow_nan=False).encode()
        self.send_response(status)
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Security-Policy',"default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError,ConnectionResetError):
            pass

    def do_GET(self):
        if self.headers.get('Host')!=self.server.host:
            return self.send({},status=403)
        if self.path in FILES:
            file=HERE/FILES[self.path]
            return self.send(file.read_bytes(),TYPES[file.suffix])
        with self.server.panel.lock:
            if self.path=='/state':
                payload=json.dumps(self.server.panel.state(),default=vars,allow_nan=False).encode()
            elif self.path=='/results.csv':
                payload=self.server.panel.export()
            else:
                return self.send({},status=404)
        self.send(payload,'text/csv' if self.path.endswith('csv') else 'application/json')

    def do_POST(self):
        if (self.path!='/cmd' or self.headers.get('Host')!=self.server.host
                or self.headers.get('Origin')!='http://'+self.server.host
                or self.headers.get('Content-Type')!='application/json'):
            return self.send({},status=403)
        try:
            count=int(self.headers.get('Content-Length','0'))
            require(0<count<=2048)
            data=json.loads(self.rfile.read(count))
            with self.server.panel.lock:
                result=self.server.panel.command(data,self.headers.get('X-Service',''))
        except PermissionError:
            return self.send({},status=403)
        except (ValueError,TypeError,OverflowError,RecursionError):
            return self.send({},status=400)
        self.send(result)


if __name__=='__main__':
    server=ThreadingHTTPServer(('127.0.0.1',int(os.getenv('LICHTTEST_PORT','8765'))),Handler)
    server.host='127.0.0.1:'+str(server.server_port)
    server.panel=Panel()
    threading.Thread(target=server.panel.clock,daemon=True).start()
    url='http://'+server.host+'/'
    print('Lichttest S7 | Simulation | '+url+' | Ctrl+C to stop',flush=True)
    if '--open' in sys.argv:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()
