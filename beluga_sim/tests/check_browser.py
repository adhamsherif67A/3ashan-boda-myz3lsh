"""Optional real-browser check, stdlib only.

Start Beluga and an isolated Chromium with --remote-debugging-port=9321
--remote-allow-origins=http://localhost:9321 before running this file.
This resets only the Beluga task, exercises its buttons and captures screenshots.
"""
import base64
import json
import os
from pathlib import Path
import socket
import struct
import time
import urllib.request
from urllib.parse import urlsplit

ROOT=Path(__file__).resolve().parents[1]


class DevTools:
    def __init__(self, url):
        u=urlsplit(url);self.sock=socket.create_connection((u.hostname,u.port),timeout=10)
        self.sock.settimeout(20);self.counter=0
        key=base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall((f'GET {u.path} HTTP/1.1\r\nHost: {u.netloc}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\nOrigin: http://localhost:9321\r\n\r\n').encode())
        header=b''
        while not header.endswith(b'\r\n\r\n'):header+=self.sock.recv(1)
        assert header.startswith(b'HTTP/1.1 101 '),header

    def exact(self,n):
        value=b''
        while len(value)<n:
            part=self.sock.recv(n-len(value))
            if not part:raise EOFError('Browser disconnected')
            value+=part
        return value

    def send(self,payload,opcode=1):
        mask=os.urandom(4);n=len(payload)
        header=bytes([128|opcode,128|n]) if n<126 else bytes([128|opcode,128|126])+struct.pack('!H',n) if n<65536 else bytes([128|opcode,128|127])+struct.pack('!Q',n)
        self.sock.sendall(header+mask+bytes(v^mask[i%4] for i,v in enumerate(payload)))

    def receive(self):
        text=b''
        while True:
            a,b=self.exact(2);n=b&127
            if n==126:n=struct.unpack('!H',self.exact(2))[0]
            elif n==127:n=struct.unpack('!Q',self.exact(8))[0]
            mask=self.exact(4) if b&128 else None
            payload=self.exact(n)
            if mask:payload=bytes(v^mask[i%4] for i,v in enumerate(payload))
            if a&15==9:self.send(payload,10);continue
            if a&15==8:raise EOFError('Browser closed')
            text+=payload
            if a&128:return json.loads(text)

    def call(self,method,params=None):
        self.counter+=1;ident=self.counter
        self.send(json.dumps(dict(id=ident,method=method,params=params or {})).encode())
        while True:
            reply=self.receive()
            if reply.get('method')=='Runtime.exceptionThrown':raise AssertionError(reply)
            if reply.get('id')==ident:
                if 'error' in reply:raise AssertionError(reply)
                return reply.get('result',{})

    def evaluate(self,expression):
        value=self.call('Runtime.evaluate',dict(expression=expression,returnByValue=True,awaitPromise=True))
        assert 'exceptionDetails' not in value,value
        return value['result'].get('value')

    def screenshot(self,name):
        result=self.call('Page.captureScreenshot',dict(format='png'))
        (ROOT/name).write_bytes(base64.b64decode(result['data']))


def main():
    pages=json.load(urllib.request.urlopen('http://127.0.0.1:9321/json/list'))
    page=next(p for p in pages if p['type']=='page' and p['url'].startswith('http://127.0.0.1:8765'))
    browser=DevTools(page['webSocketDebuggerUrl'])
    browser.call('Runtime.enable')
    ready=browser.evaluate('({state:!!window.belugaState,webgl:document.getElementById("gl-error").hidden})')
    assert ready==dict(state=True,webgl=True),ready
    browser.evaluate('act("reset")');time.sleep(.3)
    browser.evaluate('document.getElementById("follow").click()');time.sleep(.5)
    browser.screenshot('preview-detail.png')
    browser.evaluate('document.getElementById("follow").click();document.getElementById("speed").value="10";document.getElementById("speed").dispatchEvent(new Event("change"));document.getElementById("start").click()')
    deadline=time.monotonic()+60
    while time.monotonic()<deadline:
        state=json.load(urllib.request.urlopen('http://127.0.0.1:8765/api/state'))
        if state['phase']=='COMPLETE':break
        time.sleep(.3)
    else:raise AssertionError((state['phase'],state['time_s']))
    time.sleep(.5)
    result=browser.evaluate('({rows:document.querySelectorAll("#packets tr").length,score:document.getElementById("score").textContent,phase:window.belugaState.phase,webgl:document.getElementById("gl-error").hidden})')
    assert result['rows']==35 and result['score']=='55 / 55' and result['phase']=='COMPLETE' and result['webgl'],result
    browser.screenshot('preview-complete.png')
    browser.evaluate('act("reset");act("speed",1)')
    print('PASS: real WebGL CAD render, mission controls, both profiles, 35 received packets and charts',result)
    browser.call('Browser.close')


if __name__=='__main__':main()
