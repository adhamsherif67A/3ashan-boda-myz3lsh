"""Loopback HTTP + ESP32 UDP integration test; requires local socket access."""
import json
from pathlib import Path
import socket
import sys
import subprocess
import threading
import time
import urllib.request
from urllib.error import HTTPError
from http.server import ThreadingHTTPServer

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from beluga.server import Simulation, handler_for


def main():
    root=Path(__file__).resolve().parents[1]
    sim=Simulation(json.loads((root/'config.json').read_text()))
    server=ThreadingHTTPServer(('127.0.0.1',0),handler_for(sim))
    http_thread=threading.Thread(target=server.serve_forever,daemon=True);http_thread.start()
    probe=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);probe.bind(('127.0.0.1',0));port=probe.getsockname()[1];probe.close()
    udp_thread=threading.Thread(target=sim.udp,args=('127.0.0.1',port),daemon=True);udp_thread.start()
    base=f'http://127.0.0.1:{server.server_port}'
    try:
        state=json.load(urllib.request.urlopen(base+'/api/state'))
        assert state['phase']=='READY' and state['depth_top_m']<0
        duplicate=subprocess.run([sys.executable,str(root/'run.py'),'--port',str(server.server_port),
            '--udp-port',str(port),'--backend','reference'],capture_output=True,text=True,timeout=5)
        assert duplicate.returncode==0 and 'already running' in duplicate.stdout,duplicate
        conflict=subprocess.run([sys.executable,str(root/'run.py'),'--port','0','--udp-port',str(port)],
            capture_output=True,text=True,timeout=5)
        assert conflict.returncode==2 and 'cannot bind UDP' in conflict.stderr and 'Traceback' not in conflict.stderr,conflict
        assert len(urllib.request.urlopen(base+'/assets/meshes/pressure%20sensor_Link.STL').read())>100
        request=urllib.request.Request(base+'/api/action',data=json.dumps({'action':'control','value':'esp32'}).encode(),headers={'Content-Type':'application/json'})
        assert json.load(urllib.request.urlopen(request))['ok']
        try:urllib.request.urlopen(base+'/assets/%2e%2e/config.json')
        except HTTPError as e:assert e.code==404
        else:raise AssertionError('Static asset traversal was allowed')
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as client:
            client.settimeout(2);time.sleep(.1)
            client.sendto(b'BELUGA1,HELLO',('127.0.0.1',port))
            packet,_=client.recvfrom(1024)
            assert packet.decode().startswith('BELUGA1,SENSOR,'),packet
            assert len(packet.decode().strip().split(','))==9
            client.sendto(b'BELUGA1,CMD,1,0.8',('127.0.0.1',port));time.sleep(.1)
            sim.action({'action':'start'});sim.step(.02)
            assert sim.model.fill>0 and sim.model.motor==.8
            client.sendto(b'BELUGA1,CMD,0,-1',('127.0.0.1',port))
            client.sendto(b'BELUGA1,CMD,2,nan',('127.0.0.1',port));time.sleep(.1)
            assert sim.external_motor==.8 and sim.last_sequence==1
            time.sleep(1.1);sim.step(.02)
            assert sim.model.motor==0,'Stale controller kept driving the screw'
        print('PASS: HTTP controls, original mesh download, path containment, ESP32 sensor/command protocol, stale/replayed/nonfinite command handling')
    finally:
        sim.stop_event.set();server.shutdown();server.server_close()
        http_thread.join(2);udp_thread.join(2)


if __name__=='__main__':main()
