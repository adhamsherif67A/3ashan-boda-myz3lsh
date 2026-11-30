"""Integration check against a dedicated running Beluga Gazebo instance.
Run: python3 tests/check_gazebo.py http://127.0.0.1:8766
This resets that instance. No real hardware is controlled.
"""
import json
import sys
import time
import urllib.request
from urllib.error import HTTPError

BASE=sys.argv[1] if len(sys.argv)>1 else 'http://127.0.0.1:8766'
def get(path):return json.load(urllib.request.urlopen(BASE+path,timeout=5))
def post(path,body):
    return json.load(urllib.request.urlopen(urllib.request.Request(BASE+path,
        data=json.dumps(body).encode(),headers={'Content-Type':'application/json'}),timeout=40))
def act(action,value=None):return post('/api/action',dict(action=action,value=value))
def wait(predicate,seconds):
    deadline=time.monotonic()+seconds
    while time.monotonic()<deadline:
        value=get('/api/state')
        if predicate(value):return value
        time.sleep(.1)
    raise AssertionError(value)

assert get('/api/info')['physics_backend']=='gazebo'
act('reset');wait(lambda s:s['time_s']==0 and s['depth_top_m']<0,3)
act('control','reference');act('speed',10);act('start')
s=wait(lambda s:s['phase']=='COMPLETE',60)
assert s['score']['telemetry_points']==55 and len(s['receiver'])==35,s['score']
assert not any(p['bottom_penalty'] for p in s['score']['profiles'])
print('PASS: Gazebo two profiles, 55/55 telemetry, 35 surface packets, no bottom contact',round(s['time_s'],2))
act('reset');wait(lambda s:s['time_s']==0 and s['fill']==0 and s['depth_top_m']<0,3)
x=post('/api/sketch/run',{'source':'void setup(){ broken syntax } void loop(){}'})
assert x['status']=='compile error' and x['diagnostics']
source=r'''#include <Beluga.h>
void setup(){Serial.begin(115200);Serial.println("STARTED");}
void loop(){
 Beluga.motor(1);
 if(Serial.available())Serial.println(Serial.readStringUntil('\n'));
 Serial.println(Beluga.depth(),3);delay(100);
}
'''
x=post('/api/sketch/run',{'source':source});assert x['status']=='running',x
act('speed',5);act('start');post('/api/sketch/serial',{'text':'hello-beluga'})
s=wait(lambda s:s['fill']>.9 and s['depth_top_m']>.2,10)
x=get('/api/sketch');assert 'hello-beluga' in x['serial'] and 'STARTED' in x['serial'],x
post('/api/sketch/stop',{});wait(lambda s:abs(s['motor'])<1e-9,3)
# Full intake eventually collides with the pool floor in Gazebo.
act('control','manual');act('motor',1)
s=wait(lambda s:s['depth_top_m']>4.68 and abs(s['velocity_m_s'])<.01,15)
assert s['depth_top_m']<4.71,s
act('motor',-1)
wait(lambda s:s['depth_top_m']<4.0 and s['velocity_m_s']<0,12)
act('reset');act('speed',1)
wait(lambda s:s['time_s']==0 and s['fill']==0 and s['depth_top_m']<0,3)
# Foreign-origin compile requests must not execute.
request=urllib.request.Request(BASE+'/api/sketch/run',data=b'{"source":""}',
    headers={'Content-Type':'application/json','Origin':'http://untrusted.example'})
try:urllib.request.urlopen(request)
except HTTPError as error:assert error.code==403
else:raise AssertionError('Foreign-origin compilation accepted')
print('PASS: reset, compile diagnostics, Arduino motor/sensors, serial input/output, stop, floor collision, expulsion ascent, local-origin protection')
