"""USB HITL tests using a PTY and the real firmware source with a Linux shim.
No physical ESP32 or motor is controlled. Not an ESP32 target build.
"""
import io
import json
import os
from pathlib import Path
import pty
import subprocess
import tempfile
import threading
import time
import unittest
import zipfile

from beluga.server import Simulation,hitl_bundle
from beluga.hitl import serial

ROOT=Path(__file__).resolve().parents[1]


def config():return json.loads((ROOT/'config.json').read_text())

def wait(check,seconds=5):
    deadline=time.monotonic()+seconds
    while time.monotonic()<deadline:
        if check():return
        time.sleep(.02)
    raise AssertionError('Condition did not become true')


def compile_firmware(folder,binary):
    shim=ROOT/'tests/arduino_usb_stub'
    result=subprocess.run(['g++','-std=c++17','-O2','-pthread','-I',str(shim),'-I',str(folder),
        '-x','c++',str(folder/'beluga_esp32_hitl.ino'),str(folder/'Beluga.cpp'),str(shim/'main.cpp'),'-o',str(binary)],
        env=dict(os.environ,CCACHE_DISABLE='1'),capture_output=True,text=True,timeout=30)
    if result.returncode:raise AssertionError(result.stderr)


@unittest.skipIf(serial is None,'python3-serial is not installed')
class HITLTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder=tempfile.TemporaryDirectory(prefix='beluga-hitl-')
        cls.binary=Path(cls.folder.name)/'board'
        compile_firmware(ROOT/'firmware/beluga_esp32_hitl',cls.binary)

    @classmethod
    def tearDownClass(cls):cls.folder.cleanup()

    def test_serial_board_handshake_sensors_motor_reset_and_disconnect(self):
        sim=Simulation(config());h=sim.hitl
        master,slave=pty.openpty();path=os.ttyname(slave)
        h.ports=lambda:[dict(device=path,description='Test ESP32',auto=True)]
        board=subprocess.Popen([str(self.binary)],stdin=master,stdout=master,stderr=subprocess.PIPE)
        threads=[threading.Thread(target=t,daemon=True) for t in (sim.loop,h.loop)]
        for t in threads:t.start()
        try:
            wait(lambda:sim.control=='hitl' and h.snapshot()['connected'])
            self.assertFalse(sim.running)
            self.assertEqual(sim.speed,1)
            with self.assertRaisesRegex(ValueError,'1×'):sim.action(dict(action='speed',value=5))
            sim.action(dict(action='start'))
            h.send_serial('status')
            wait(lambda:sim.model.fill>.1 and 'stage=' in h.snapshot()['serial'],5)
            self.assertGreater(h.command(),0)
            self.assertGreater(sim.model.time,0)
            old=h.session
            sim.action(dict(action='reset'))
            wait(lambda:h.snapshot()['connected'] and h.session!=old)
            self.assertFalse(sim.running)
            self.assertEqual(sim.model.fill,0)
            # A command from the pre-reset session cannot drive the motor.
            os.write(master,f'BELUGA2,CMD,{old},999999,-1\n'.encode())
            time.sleep(.1);self.assertEqual(h.command(),0)
            sim.action(dict(action='start'))
            wait(lambda:sim.model.fill>.03,3)
            board.terminate();board.wait(timeout=3)
            os.close(master);master=None
            wait(lambda:not sim.running and not h.snapshot()['connected'],3)
            self.assertEqual(sim.control,'hitl')
            self.assertEqual(sim.command(),0)
            with self.assertRaisesRegex(ValueError,'Connect an ESP32'):sim.action(dict(action='start'))
        finally:
            sim.stop_event.set()
            for t in threads:t.join(3)
            h.close();sim.sketch.stop()
            if board.poll() is None:board.terminate();board.wait(timeout=3)
            board.stderr.close()
            if master is not None:os.close(master)
            os.close(slave)

    def test_replay_nonfinite_expired_and_disabled_commands(self):
        sim=Simulation(config());h=sim.hitl
        h.verified=True;now=time.monotonic();h.pending={1:(now,True)}
        h.receive(f'BELUGA2,CMD,{h.session},1,nan',now)
        self.assertEqual(h.motor,0)
        h.receive(f'BELUGA2,CMD,{h.session},1,0.6',now)
        self.assertEqual(h.command(),.6)
        h.receive(f'BELUGA2,CMD,{h.session},1,-1',now)
        self.assertEqual(h.motor,.6)
        h.pending[2]=(now-2,True)
        h.receive(f'BELUGA2,CMD,{h.session},2,-1',now)
        self.assertEqual(h.motor,.6)
        h.pending[3]=(now,False)
        h.receive(f'BELUGA2,CMD,{h.session},3,1',now)
        self.assertEqual(h.motor,0)
        h.last_command=now-2
        self.assertEqual(h.command(),0)

    def test_autoconnect_rediscovers_changed_usb_device_path(self):
        sim=Simulation(config());h=sim.hitl
        h.requested='/dev/ttyACM0'
        h.ports=lambda:[dict(device='/dev/ttyACM1',description='ESP32 reconnected',auto=True)]
        opened=[]
        def opened_port(path):
            opened.append(path);sim.stop_event.set()
        h.open=opened_port
        h.loop()
        self.assertEqual(opened,['/dev/ttyACM1'])

    def test_exported_editor_sketch_builds_with_board_adapter(self):
        source=(ROOT/'arduino/examples/depth_hold.ino').read_text()
        with tempfile.TemporaryDirectory(prefix='beluga-export-') as folder:
            zipfile.ZipFile(io.BytesIO(hitl_bundle(source))).extractall(folder)
            project=Path(folder)/'beluga_esp32_hitl'
            self.assertEqual((project/'controller.h').read_text(),source)
            compile_firmware(project,Path(folder)/'example')


if __name__=='__main__':unittest.main()
