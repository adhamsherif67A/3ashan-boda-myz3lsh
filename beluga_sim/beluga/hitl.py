"""USB ESP32 hardware-in-the-loop link, independent of ROS and autopilots."""
import math
import json
from pathlib import Path
import secrets
import queue
import threading
import time

try:
    import serial
    from serial.tools import list_ports
except ImportError:
    serial=None


class SerialHITL:
    def __init__(self,sim):
        self.sim=sim
        self.lock=threading.RLock()
        self.operation=threading.Lock()
        self.port=None
        self.path=''
        self.session=secrets.token_hex(8)
        self.sequence=0
        self.ack=-1
        self.pending={}
        self.motor=0
        self.last_command=0
        self.last_ping=0
        self.last_sensor=0
        self.started=0
        self.verified=False
        self.auto=True
        self.requested=''
        self.status='Searching for ESP32' if serial else 'Install python3-serial for USB HITL'
        self.console=''
        self.buffer=b''
        self.retry={}
        self.events=queue.Queue()
        self.saved=Path(__file__).resolve().parents[1]/'output/hitl-device.json'
        try:self.known=json.loads(self.saved.read_text())
        except (OSError,ValueError):self.known={}

    def remembered(self,p):
        return bool(p.serial_number and self.known.get('serial_number')==p.serial_number
                    and self.known.get('vid')==p.vid and self.known.get('pid')==p.pid)

    def ports(self):
        if serial is None:return []
        return [dict(device=p.device,description=p.description,vid=p.vid,pid=p.pid,
                     auto=p.vid==0x303a or self.remembered(p) or 'esp32' in ((p.description or '')+' '+(p.manufacturer or '')).lower())
                for p in list_ports.comports()
                if p.vid is not None or p.device.startswith(('/dev/ttyUSB','/dev/ttyACM'))]

    def snapshot(self):
        with self.lock:
            return dict(status=self.status,connected=self.verified,
                device=self.path,auto=self.auto,serial=self.console,
                command_age_s=round(time.monotonic()-self.last_command,3) if self.last_command else None,
                available=serial is not None)

    def open(self,path):
        if serial is None:raise ValueError('Install python3-serial first')
        # Accept only actual enumerated serial devices, not arbitrary paths.
        ports=self.ports()
        if path not in {p['device'] for p in ports}:raise ValueError('Select a listed serial port')
        with self.operation:
            self.close('Connecting',disable=False)
            try:
                link=serial.Serial(port=None,baudrate=115200,timeout=0,write_timeout=.1,exclusive=True)
                # Native Espressif CDC needs its host control lines asserted;
                # UART bridges keep them deasserted to avoid boot/reset pins.
                native=any(p['device']==path and p.get('vid')==0x303a for p in ports)
                link.dtr=native;link.rts=native;link.port=path;link.open()
            except (OSError,serial.SerialException) as error:
                self.status=str(error);raise ValueError(str(error)) from error
            with self.lock:
                self.port=link;self.path=path;self.requested=path;self.started=time.monotonic()
                self.session=secrets.token_hex(8);self.sequence=0;self.ack=-1;self.pending={}
                self.motor=0;self.last_command=0;self.last_ping=0;self.verified=False;self.buffer=b''
                self.status='Waiting for Beluga HITL firmware handshake'

    def close(self,reason='Disconnected',disable=True):
        with self.lock:
            active=self.verified
            port=self.port
            self.port=None;self.verified=False;self.motor=0;self.last_command=0;self.pending={}
            self.status=reason
            if disable:self.auto=False;self.requested=''
            if port:
                try:port.close()
                except OSError:pass
        if active:self.events.put(('lost',reason))

    def reset(self):
        with self.lock:
            self.session=secrets.token_hex(8);self.sequence=0;self.ack=-1;self.pending={}
            self.motor=0;self.last_command=0;self.verified=False;self.last_ping=0;self.started=time.monotonic()
            if self.port:self.status='Resetting ESP32 controller session'

    def write(self,text):
        with self.lock:
            if not self.port:return
            data=text.encode()
            if self.port.write(data)!=len(data):raise OSError('Serial write incomplete')

    def send_serial(self,text):
        if not isinstance(text,str) or len(text)>512:raise ValueError('Serial input limit is 512 characters')
        with self.lock:
            if not self.verified:raise ValueError('ESP32 HITL is not connected')
            self.write(f'BELUGA2,USER,{self.session},'+text.replace('\n','').replace('\r','')+'\n')

    def command(self):
        with self.lock:
            if not self.verified or time.monotonic()-self.last_command>1:return 0
            return self.motor

    def receive(self,line,now):
        with self.lock:
            fields=line.strip().split(',')
            if fields==['BELUGA2','READY',self.session,'ESP32','2']:
                if not self.verified:
                    self.verified=True;self.last_command=now
                    self.status='ESP32 HITL connected';self.events.put(('connected',self.path))
                    # Remember only a board which proved its firmware identity,
                    # and only when its USB serial number identifies it uniquely.
                    for p in list_ports.comports() if serial else []:
                        if p.device==self.path and p.serial_number:
                            self.known=dict(serial_number=p.serial_number,vid=p.vid,pid=p.pid)
                            try:
                                self.saved.parent.mkdir(exist_ok=True)
                                self.saved.write_text(json.dumps(self.known))
                            except OSError:pass
                return
            if len(fields)==5 and fields[:3]==['BELUGA2','CMD',self.session] and self.verified:
                try:
                    seq=int(fields[3]);value=float(fields[4]);packet=self.pending.get(seq)
                    if not packet or seq<=self.ack or now-packet[0]>self.sim.config['controller_timeout_s']:return
                    if not math.isfinite(value) or not -1<=value<=1:return
                    self.ack=seq;self.last_command=now;self.motor=value if packet[1] else 0
                    self.pending={k:v for k,v in self.pending.items() if k>seq}
                except ValueError:pass
                return
            # Board logs are displayed as text; protocol frames stay out of logs.
            if line and not line.startswith('BELUGA2,'):self.console=(self.console+line+'\n')[-32000:]

    def tick(self,state):
        now=time.monotonic()
        with self.lock:
            if not self.port:return
            try:
                waiting=self.port.in_waiting
                if waiting:self.buffer=(self.buffer+self.port.read(min(waiting,8192)))[-65536:]
                lines=self.buffer.split(b'\n');self.buffer=lines.pop()
                for line in lines:self.receive(line.decode(errors='replace').strip(),now)
                if now-self.last_ping>=1:
                    self.write(f'BELUGA2,PING,{self.session}\n');self.last_ping=now
                if not self.verified:
                    if now-self.started>8:self.close('No compatible Beluga HITL firmware response',disable=False)
                    return
                if now-self.last_command>self.sim.config['controller_timeout_s']:
                    self.close('ESP32 command timeout — simulation paused',disable=False);return
                if now-self.last_sensor>=.05:
                    r=state['reading'];self.sequence+=1
                    enabled=state['running'] and state['control']=='hitl'
                    self.pending[self.sequence]=(now,enabled)
                    self.pending={k:v for k,v in self.pending.items() if now-v[0]<1}
                    c=self.sim.config
                    self.write(f'BELUGA2,CONFIG,{self.session},{c["water_density_kg_m3"]},{c["gravity_m_s2"]},{c["pressure_sensor_offset_m"]}\n')
                    self.write('BELUGA2,SENSOR,{},{},{:.3f},{:.2f},{:.3f},{:.2f},{:.6f},{},{},{}\n'.format(
                        self.session,self.sequence,state['time_s'],r['pressure_pa'],r['temperature_c'],r['light_lux'],
                        state['slider_m'],int(state['fill']<=0),int(state['fill']>=1),int(enabled)))
                    self.last_sensor=now
            except (OSError,serial.SerialException) as error:self.close('USB disconnected: '+str(error),disable=False)

    def loop(self):
        last_scan=0
        # Gazebo services can take seconds. Keep serial reads / watchdog
        # heartbeats independent of those calls, including during reset.
        worker=threading.Thread(target=self.event_loop,daemon=True)
        worker.start()
        try:
            while not self.sim.stop_event.wait(.01):
                now=time.monotonic()
                if not self.port and now-last_scan>1 and serial:
                    last_scan=now
                    candidates=self.ports()
                    present={p['device'] for p in candidates}
                    paths=([self.requested] if self.requested in present else
                           [p['device'] for p in candidates if p['auto']] if self.auto else [])
                    for path in paths:
                        if path not in {p['device'] for p in candidates} or now-self.retry.get(path,0)<10:continue
                        self.retry[path]=now
                        try:self.open(path)
                        except ValueError:pass
                        break
                self.tick(self.sim.state())
        finally:
            self.close('Simulator closed',disable=True)
            worker.join(3)

    def event_loop(self):
        while not self.sim.stop_event.is_set():
            try:kind,detail=self.events.get(timeout=.1)
            except queue.Empty:continue
            try:self.sim.hitl_event(kind,detail)
            except RuntimeError as error:
                self.sim.running=False
                with self.lock:self.status='Gazebo HITL control failed: '+str(error)
