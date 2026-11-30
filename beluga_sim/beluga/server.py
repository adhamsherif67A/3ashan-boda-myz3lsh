import argparse
import csv
import io
import json
import math
import mimetypes
from pathlib import Path
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlsplit
import urllib.request

from .physics import FloatPhysics, clamp
from .mission import Task3
from .sketch import SketchRunner
from .hitl import SerialHITL

ROOT = Path(__file__).resolve().parents[1]


class Simulation:
    def __init__(self, config):
        self.config = config
        self.lock = threading.RLock()
        self.stop_event = threading.Event()
        self.model = FloatPhysics(config)
        self.task = Task3(config)
        self.running = False
        self.speed = 1
        self.control = 'reference'
        self.manual_motor = 0
        self.external_motor = 0
        self.last_external = 0
        self.last_sequence = -1
        self.peer = None
        self.latest = self.model.readings()
        self.backend = None
        self.sketch = SketchRunner(config)
        self.hitl = SerialHITL(self)

    def hitl_event(self, kind, detail):
        if kind == 'connected':
            if not self.hitl.snapshot()['connected']:return
            # A verified board takes control while paused; never start a dive
            # merely because a USB cable was inserted.
            self.running=False
            self.sketch.stop()
            if self.backend:
                self.backend.pause(True)
                self.backend.speed(1)
            with self.lock:
                self.speed=1;self.control='hitl'
                self.task.event(self.model.time,'USB ESP32 HITL connected; press Start / Resume: '+detail)
        elif kind == 'lost':
            with self.lock:
                if self.control!='hitl':return
                self.running=False
                self.task.event(self.model.time,detail+'; no software-controller fallback')
            if self.backend:self.backend.command(0);self.backend.pause(True)

    def command(self):
        if not self.running: return 0
        if self.control == 'reference':
            return self.model.motor_for_depth(self.task.target(self.model), self.latest['depth_top_m'])
        if self.control == 'manual': return self.manual_motor
        if self.control == 'sketch': return self.sketch.command()
        if self.control == 'hitl': return self.hitl.command()
        return self.external_motor if time.monotonic()-self.last_external < self.config['controller_timeout_s'] else 0

    def step(self, dt):
        with self.lock:
            if not self.running:
                return
            motor = self.command()
            self.model.step(dt, motor)
            self.task.update(self.model)
            self.latest = self.model.readings()
            if self.task.phase in ('COMPLETE','TIME_EXPIRED'):
                # Park with the syringe emptied (or bladder expanded) so the
                # completed float remains positively buoyant at the surface.
                self.running = False

    def state(self):
        with self.lock:
            m = self.model
            mass, volume = m.mass_volume()
            hold = 0 if self.task.hold_start is None else min(self.config['hold_seconds'],m.time-self.task.hold_start)
            return dict(reading=self.latest, time_s=m.time, depth_top_m=m.depth,
                        velocity_m_s=m.velocity, fill=m.fill, motor=m.motor,
                        slider_m=m.fill*self.config['plunger_travel_m'],
                        shaft_turns=m.fill*self.config['plunger_travel_m']/self.config['screw_lead_m_per_rev'],
                        syringe_ml=m.fill*m.capacity*1e6, capacity_ml=m.capacity*1e6,
                        mass_kg=mass, displaced_l=volume*1000,
                        profile=self.task.profile, phase=self.task.phase, hold_s=hold,
                        running=self.running, speed=self.speed, control=self.control,
                        physics_backend='Gazebo Harmonic' if self.backend else 'Python reference',
                        esp32_connected=time.monotonic()-self.last_external < self.config['controller_timeout_s'],
                        hitl=self.hitl.snapshot(),
                        score=self.task.score(), receiver=self.task.receiver,
                        trace=self.task.trace[-2400:], events=self.task.events[-35:])

    def action(self, request):
        # Services run outside the simulation lock: transport callbacks need it.
        action = request['action']
        if action == 'gazebo':
            if not self.backend: raise ValueError('Gazebo backend is not active')
            self.backend.open_gui(); return
        if action == 'reset':
            self.running=False
            self.sketch.stop()
            self.hitl.reset()
            if self.backend:self.backend.reset()
        if action == 'speed' and request['value'] in (1,5,10) and self.backend:
            if self.control=='hitl' and request['value']!=1:
                raise ValueError('ESP32 HITL requires 1× real-time speed')
            self.backend.speed(request['value'])
        with self.lock:
            action = request['action']
            if action == 'start':
                if self.control=='hitl' and not self.hitl.snapshot()['connected']:
                    raise ValueError('Connect an ESP32 running Beluga HITL firmware before starting')
                if self.task.phase == 'READY':
                    self.task.start(self.model)
                self.running = self.task.phase not in ('COMPLETE','TIME_EXPIRED')
            elif action == 'pause':
                self.running = False
            elif action == 'reset':
                self.model.reset(); self.task.reset()
                self.latest = self.model.readings(); self.running = False
                self.manual_motor = self.external_motor = 0
                self.last_external = 0; self.last_sequence = -1
            elif action == 'speed':
                if self.control=='hitl' and request['value']!=1:
                    raise ValueError('ESP32 HITL requires 1× real-time speed')
                if request['value'] not in (1, 5, 10):
                    raise ValueError('Speed must be 1, 5 or 10')
                self.speed = request['value']
            elif action == 'control':
                if request['value'] not in ('reference','manual','esp32','sketch','hitl'):
                    raise ValueError('Unknown controller')
                if request['value']=='hitl':
                    if not self.hitl.snapshot()['connected']:raise ValueError('ESP32 HITL is not connected')
                    if self.speed!=1:raise ValueError('Set speed to 1× before selecting HITL')
                self.control = request['value']
                self.manual_motor = 0
            elif action == 'motor':
                value = float(request['value'])
                if not math.isfinite(value):
                    raise ValueError('Motor command must be finite')
                self.manual_motor = clamp(value,-1,1)
            else:
                raise ValueError('Unknown action')
        if self.backend and action in ('start','pause','reset'):
            self.backend.pause(not self.running)

    def loop(self):
        previous = time.monotonic()
        remainder = 0
        was_running = False
        last_feed = 0
        while not self.stop_event.wait(.005):
            now = time.monotonic()
            if now-last_feed >= .025:
                self.sketch.feed(self.state()); last_feed=now
            if self.backend:
                with self.lock: motor=self.command();running=self.running
                self.backend.command(motor)
                if was_running and not running:self.backend.pause(True)
                was_running=running
                continue
            remainder += min(now-previous,.1)*self.speed if self.running else 0
            previous = now
            while remainder >= .02:
                self.step(.02); remainder -= .02

    def udp(self, address, port, reserved_socket=None):
        """Bench-only CSV link, not a simulated underwater radio connection.

        ESP32 HELLO registers the reply endpoint. Motor commands are accepted
        only from that endpoint, with monotonic sequence numbers and timeout.
        """
        with (reserved_socket or socket.socket(socket.AF_INET,socket.SOCK_DGRAM)) as sock:
            if sock.getsockname()[1] == 0:
                sock.bind((address,port))
            sock.settimeout(.05)
            last_send = 0
            while not self.stop_event.is_set():
                try:
                    packet, peer = sock.recvfrom(512)
                    fields = packet.decode('ascii').strip().split(',')
                    with self.lock:
                        if fields == ['BELUGA1','HELLO']:
                            if self.peer is None or time.monotonic()-self.last_external > 2:
                                self.peer = peer; self.last_sequence = -1
                        elif len(fields)==4 and fields[:2]==['BELUGA1','CMD'] and peer==self.peer:
                            seq, value = int(fields[2]),float(fields[3])
                            if seq > self.last_sequence and math.isfinite(value) and -1 <= value <= 1:
                                self.external_motor=value; self.last_external=time.monotonic(); self.last_sequence=seq
                except (socket.timeout, ValueError, UnicodeDecodeError):
                    pass
                if self.peer and time.monotonic()-last_send >= .1:
                    with self.lock:
                        r = self.latest
                        message = 'BELUGA1,SENSOR,{:.3f},{:.2f},{:.3f},{:.2f},{:.5f},{},{}\n'.format(
                            self.model.time,r['pressure_pa'],r['temperature_c'],r['light_lux'],
                            self.model.fill*self.config['plunger_travel_m'],int(self.model.fill<=0),int(self.model.fill>=1))
                    try: sock.sendto(message.encode('ascii'),self.peer)
                    except OSError: pass
                    last_send=time.monotonic()


def handler_for(sim):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):
            pass

        def send(self, data, content_type='application/json', status=200):
            if isinstance(data,(dict,list)):
                data=json.dumps(data,allow_nan=False).encode()
            self.send_response(status)
            self.send_header('Content-Type',content_type)
            self.send_header('Content-Length',str(len(data)))
            self.send_header('Cache-Control','no-store')
            self.end_headers(); self.wfile.write(data)

        def do_GET(self):
            path = unquote(urlsplit(self.path).path)
            if path == '/api/info':
                return self.send(dict(application='beluga',version=3,hitl_usb=True,
                                      physics_backend='gazebo' if sim.backend else 'reference',
                                      network=getattr(sim,'network',{})))
            if path == '/api/state':
                return self.send(sim.state())
            if path == '/api/config':
                return self.send(sim.config)
            if path == '/api/sketch':
                return self.send(sim.sketch.snapshot())
            if path == '/api/hitl':
                return self.send(dict(**sim.hitl.snapshot(),ports=sim.hitl.ports()))
            if path == '/api/hitl/firmware.zip':
                return self.send(hitl_bundle(),'application/zip')
            if path in ('/api/receiver.csv','/api/onboard.csv'):
                with sim.lock:
                    rows=list(sim.task.receiver if 'receiver' in path else sim.task.trace)
                keys=sorted({key for row in rows for key in row})
                stream=io.StringIO(); writer=csv.DictWriter(stream,fieldnames=keys)
                writer.writeheader(); writer.writerows(rows)
                return self.send(stream.getvalue().encode(),'text/csv')
            base = ROOT/'assets' if path.startswith('/assets/') else ROOT/'web'
            relative=path[len('/assets/'):] if path.startswith('/assets/') else path.lstrip('/') or 'index.html'
            target=(base/relative).resolve()
            if not target.is_relative_to(base.resolve()) or not target.is_file():
                return self.send({'error':'Not found'},status=404)
            self.send(target.read_bytes(),mimetypes.guess_type(target.name)[0] or 'application/octet-stream')

        def do_POST(self):
            path=urlsplit(self.path).path
            if path not in ('/api/action','/api/sketch/run','/api/sketch/stop','/api/sketch/serial',
                            '/api/hitl/connect','/api/hitl/disconnect','/api/hitl/auto','/api/hitl/serial','/api/hitl/export'):
                return self.send({'error':'Not found'},status=404)
            try:
                # Native sketches run as this user; only local same-origin UI
                # requests may compile or control this process.
                origin=self.headers.get('Origin')
                if (self.client_address[0] not in ('127.0.0.1','::1')
                    or self.headers.get_content_type()!='application/json'
                    or urlsplit('//'+self.headers.get('Host','')).hostname not in ('127.0.0.1','localhost','::1')
                    or (origin and urlsplit(origin).netloc!=self.headers.get('Host'))):
                    return self.send({'error':'Local same-origin JSON requests required'},status=403)
                size=int(self.headers.get('Content-Length','0'))
                if not 0 < size <= 100000:
                    raise ValueError('Invalid request length')
                request=json.loads(self.rfile.read(size))
                if path == '/api/hitl/export':
                    source=request['source']
                    if not isinstance(source,str) or len(source.encode())>65536:raise ValueError('Maximum sketch size is 64 KiB')
                    return self.send(hitl_bundle(source),'application/zip')
                if path == '/api/hitl/connect':
                    sim.hitl.open(request['port']);return self.send({'ok':True})
                if path == '/api/hitl/disconnect':
                    sim.hitl.close();return self.send({'ok':True})
                if path == '/api/hitl/auto':
                    sim.hitl.auto=bool(request['enabled'])
                    if not sim.hitl.auto:sim.hitl.requested=''
                    if not sim.hitl.port:sim.hitl.status='Searching for ESP32' if sim.hitl.auto else 'Automatic USB connection disabled'
                    return self.send({'ok':True})
                if path == '/api/hitl/serial':
                    sim.hitl.send_serial(request['text']);return self.send({'ok':True})
                if path == '/api/sketch/run':
                    result=sim.sketch.compile_run(request['source'])
                    if result['status']=='running':sim.action({'action':'control','value':'sketch'})
                    return self.send(result)
                if path == '/api/sketch/stop':sim.sketch.stop()
                elif path == '/api/sketch/serial':sim.sketch.send_serial(request['text'])
                else:sim.action(request)
                self.send({'ok':True})
            except (ValueError,KeyError,TypeError,RuntimeError) as error:
                self.send({'error':str(error)},status=400)
    return Handler


def hitl_bundle(source=None):
    """Arduino IDE project, including the USB virtual-hardware adapter."""
    import zipfile
    data=io.BytesIO()
    folder=ROOT/'firmware/beluga_esp32_hitl'
    with zipfile.ZipFile(data,'w',zipfile.ZIP_DEFLATED) as bundle:
        for path in folder.iterdir():
            if path.is_file():
                text=source if source is not None and path.name=='controller.h' else path.read_text()
                bundle.writestr('beluga_esp32_hitl/'+path.name,text)
    return data.getvalue()


def existing_instance(url):
    """Identify Beluga, including servers launched before /api/info existed."""
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    def get(path):
        with opener.open(url+path,timeout=1) as response:
            return response.read(65536)
    try:
        info=json.loads(get('/api/info'))
        if info.get('application')=='beluga':
            return True
    except (OSError,ValueError,AttributeError):
        pass
    try:
        # Compatibility with the first Beluga server already running locally.
        page=get('/')
        config=json.loads(get('/api/config'))
        return (b'<title>Beluga ' in page and isinstance(config,dict)
                and 'syringe_inner_diameter_m' in config
                and config.get('engine_type') in ('water_intake','external_bladder'))
    except (OSError,ValueError,TypeError):
        return False


def main():
    parser=argparse.ArgumentParser(description='Beluga standalone ESP32 buoyancy-engine simulator')
    parser.add_argument('--host',default='127.0.0.1')
    parser.add_argument('--port',type=int,default=8765)
    parser.add_argument('--udp-host',default='127.0.0.1',help='Use 0.0.0.0 for a physical ESP32 on the LAN')
    parser.add_argument('--udp-port',type=int,default=9898)
    parser.add_argument('--config',type=Path,default=ROOT/'config.json')
    parser.add_argument('--open',action='store_true',help='Open the dashboard in the default browser')
    parser.add_argument('--backend',choices=('gazebo','reference'),default='gazebo')
    parser.add_argument('--headless',action='store_true',help='Run Gazebo server without its GUI')
    parser.add_argument('--demo',action='store_true',help='Run both profiles immediately and export results, without opening ports')
    parser.add_argument('--output',type=Path,default=ROOT/'output')
    args=parser.parse_args()
    browser_host='127.0.0.1' if args.host in ('0.0.0.0','') else args.host
    url=f'http://{browser_host}:{args.port}'
    if not args.demo and existing_instance(url):
        try:
            with urllib.request.urlopen(url+'/api/info',timeout=1) as response:info=json.load(response)
        except (OSError,ValueError):info={}
        if info.get('physics_backend')!=args.backend:
            parser.exit(2,f'An older/different Beluga backend is running at {url}.\nStop its original terminal with Ctrl+C, then run this command again to use {args.backend}.\n')
        if info.get('version')!=3:
            parser.exit(2,f'An older Beluga server is running at {url}.\nStop its original terminal with Ctrl+C, then relaunch to load USB HITL.\n')
        print(f'Beluga is already running: {url}\nReusing the existing simulation and its settings.',flush=True)
        if args.open:
            import webbrowser
            webbrowser.open(url)
        return
    config=json.loads(args.config.read_text())
    if not 0 < config['hold_depth_m'] < config['turn_depth_m'] < config['pool_depth_m']:
        parser.error('Require 0 < hold depth < turn depth < pool depth')
    if abs(config['hold_seconds']-30)>1e-9:
        parser.error('Task 3 requires a 30-second hold')
    sim=Simulation(config)
    if args.demo:
        sim.action({'action':'start'})
        for _ in range(int(config.get('mission_time_limit_s',900)/.02)+1):
            sim.step(.02)
            if sim.task.phase in ('COMPLETE','TIME_EXPIRED'):break
        args.output.mkdir(parents=True,exist_ok=True)
        for name,rows in [('receiver',sim.task.receiver),('onboard',sim.task.trace)]:
            keys=sorted({key for row in rows for key in row})
            with (args.output/(name+'.csv')).open('w',newline='') as out:
                writer=csv.DictWriter(out,fieldnames=keys);writer.writeheader();writer.writerows(rows)
        report=dict(phase=sim.task.phase,time_s=sim.model.time,score=sim.task.score(),events=sim.task.events)
        (args.output/'report.json').write_text(json.dumps(report,indent=2)+'\n')
        print(json.dumps(report,indent=2));return
    # Keep the socket reserved through worker startup: no probe/bind race.
    udp_socket=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
    try:
        udp_socket.bind((args.udp_host,args.udp_port))
    except OSError as error:
        udp_socket.close()
        parser.exit(2,f'Beluga cannot bind UDP {args.udp_host}:{args.udp_port}: {error.strerror}.\n'
                    'Stop the program using that port or choose --udp-port 9899.\n')
    try:
        server=ThreadingHTTPServer((args.host,args.port),handler_for(sim))
    except OSError as error:
        udp_socket.close()
        parser.exit(2,f'Beluga cannot bind HTTP {args.host}:{args.port}: {error.strerror}.\n'
                    'Stop the program using that port or choose --port 8766.\n')
    sim.network=dict(http_host=args.host,http_port=args.port,udp_host=args.udp_host,udp_port=args.udp_port)
    if args.backend=='gazebo':
        try:
            from .gazebo_backend import GazeboBackend
            sim.backend=GazeboBackend(sim,gui=not args.headless)
        except Exception as error:
            server.server_close();udp_socket.close()
            parser.exit(2,f'Beluga Gazebo startup failed: {error}\nSee output/gazebo-build.log and output/gazebo.log.\n')
    for target,params in [(sim.loop,()),(sim.udp,(args.udp_host,args.udp_port,udp_socket)),(sim.hitl.loop,())]:
        threading.Thread(target=target,args=params,daemon=True).start()
    print(f'Beluga ready: http://{args.host}:{args.port} | ESP32 UDP {args.udp_host}:{args.udp_port}',flush=True)
    if args.open:
        import webbrowser
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        sim.stop_event.set(); server.server_close();sim.sketch.stop();sim.hitl.close()
        if sim.backend:sim.backend.close()


if __name__ == '__main__':
    main()
