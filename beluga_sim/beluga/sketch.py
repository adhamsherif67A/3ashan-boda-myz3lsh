"""Local native Arduino sketch compiler/runner. Not an ESP32 CPU emulator."""
import math
import os
from pathlib import Path
import signal
import subprocess
import threading
import time

ROOT=Path(__file__).resolve().parents[1]


class SketchRunner:
    def __init__(self, config):
        self.config=config
        self.lock=threading.RLock()
        self.operation=threading.Lock()
        self.process=None
        self.motor=0
        self.received=0
        self.serial=''
        self.diagnostics=''
        self.status='stopped'
        self.source=(ROOT/'arduino/examples/depth_hold.ino').read_text()

    def snapshot(self):
        with self.lock:
            if self.process and self.process.poll() is not None and self.status=='running':
                self.status='exited';self.motor=0
            return dict(status=self.status,serial=self.serial,diagnostics=self.diagnostics,source=self.source)

    def stop(self):
        with self.operation:
            self._stop()

    def _stop(self):
        process=self.process
        if process and process.poll() is None:
            os.killpg(process.pid,signal.SIGTERM)
            try:process.wait(timeout=2)
            except subprocess.TimeoutExpired:os.killpg(process.pid,signal.SIGKILL);process.wait()
        if process:
            for pipe in (process.stdin,process.stdout,process.stderr):
                if pipe:pipe.close()
        with self.lock:
            self.process=None;self.motor=0;self.received=0;self.status='stopped'

    def compile_run(self,source):
        if not isinstance(source,str) or len(source.encode())>65536:
            raise ValueError('Sketch must be text, at most 64 KiB')
        with self.operation:
            self._stop()
            folder=ROOT/'output/sketch';folder.mkdir(parents=True,exist_ok=True)
            path=folder/'sketch.cpp';path.write_text('#include <Arduino.h>\n'+source)
            with self.lock:
                self.source=source;self.status='compiling';self.serial='';self.diagnostics=''
            try:
                result=subprocess.run(['g++','-std=c++17','-O2','-pthread','-I',str(ROOT/'arduino/include'),
                    str(ROOT/'arduino/runtime.cpp'),str(path),'-o',str(folder/'sketch')],
                    env=dict(os.environ,CCACHE_DISABLE='1'),capture_output=True,text=True,timeout=30)
            except (OSError,subprocess.TimeoutExpired) as error:
                self.status='compile error';self.diagnostics=str(error);return self.snapshot()
            self.diagnostics=(result.stdout+result.stderr)[-32000:]
            if result.returncode:
                self.status='compile error';return self.snapshot()
            process=subprocess.Popen([str(folder/'sketch')],cwd=folder,stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True,bufsize=0)
            self.process=process;self.status='running'
            c=self.config
            self.write(f'C {c["water_density_kg_m3"]} {c["gravity_m_s2"]} {c["pressure_sensor_offset_m"]}\n')
            for pipe,kind in ((process.stdout,'serial'),(process.stderr,'motor')):
                threading.Thread(target=self.read,args=(process,pipe,kind),daemon=True).start()
            return self.snapshot()

    def read(self,process,pipe,kind):
        try:
            if kind=='serial':
                while chunk:=pipe.read(1024):
                    with self.lock:
                        if process is self.process:self.serial=(self.serial+chunk.decode(errors='replace'))[-32000:]
            else:
                while line:=pipe.readline(1024):
                    text=line.decode(errors='replace')
                    with self.lock:
                        if process is not self.process:continue
                        if text.startswith('@BELUGA_MOTOR '):
                            try:
                                value=float(text.split()[1])
                                if math.isfinite(value):self.motor=max(-1,min(1,value));self.received=time.monotonic()
                            except (ValueError,IndexError):pass
                        else:self.diagnostics=(self.diagnostics+text)[-32000:]
        except (OSError,ValueError):pass

    def write(self,text):
        with self.lock:
            if not self.process or self.process.poll() is not None:return
            try:self.process.stdin.write(text.encode())
            except (BrokenPipeError,OSError):self.motor=0;self.status='exited'

    def feed(self,state):
        r=state['reading']
        self.write('S {} {} {} {} {} {} {}\n'.format(state['time_s'],r['pressure_pa'],
            r['temperature_c'],r['light_lux'],state['slider_m'],int(state['fill']<=0),int(state['fill']>=1)))

    def send_serial(self,text):
        if not isinstance(text,str) or len(text)>512:raise ValueError('Serial input must be at most 512 characters')
        self.write('I '+text.replace('\n','').replace('\r','')+'\n')

    def command(self):
        with self.lock:
            return self.motor if self.process and self.process.poll() is None and time.monotonic()-self.received<1 else 0
