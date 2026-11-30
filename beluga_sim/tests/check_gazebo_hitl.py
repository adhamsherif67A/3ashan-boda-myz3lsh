"""Gazebo + actual firmware source through a Linux USB serial shim.
No real ESP32. Requires Gazebo/local socket access. Isolates its own processes.
"""
import json
import os
from pathlib import Path
import pty
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from beluga.server import Simulation
from beluga.gazebo_backend import GazeboBackend
from test_hitl import compile_firmware,wait

ROOT=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory(prefix='beluga-gz-hitl-') as folder:
    binary=Path(folder)/'board'
    compile_firmware(ROOT/'firmware/beluga_esp32_hitl',binary)
    sim=Simulation(json.loads((ROOT/'config.json').read_text()))
    sim.backend=GazeboBackend(sim,gui=False)
    master,slave=pty.openpty();path=os.ttyname(slave)
    sim.hitl.ports=lambda:[dict(device=path,description='Test firmware shim',auto=True)]
    board=subprocess.Popen([str(binary)],stdin=master,stdout=master,stderr=subprocess.PIPE)
    threads=[threading.Thread(target=t,daemon=True) for t in (sim.loop,sim.hitl.loop)]
    for t in threads:t.start()
    try:
        wait(lambda:sim.control=='hitl' and sim.hitl.snapshot()['connected'],8)
        assert not sim.running and sim.speed==1
        sim.action(dict(action='start'));sim.hitl.send_serial('status')
        wait(lambda:sim.model.fill>.15 and sim.model.time>2,8)
        assert 'stage=' in sim.hitl.snapshot()['serial']
        assert sim.model.motor>0
        sim.action(dict(action='reset'))
        wait(lambda:sim.hitl.snapshot()['connected'] and sim.model.time==0,8)
        assert abs(sim.model.depth+.0089428)<.001 and sim.model.fill==0
        sim.action(dict(action='start'))
        wait(lambda:sim.model.fill>.03,5)
        board.terminate();board.wait(timeout=3);os.close(master);master=None
        wait(lambda:not sim.running and not sim.hitl.snapshot()['connected'],5)
        # The control flag changes before the Gazebo service acknowledges pause.
        previous=sim.model.time;stable=time.monotonic();deadline=stable+5
        while time.monotonic()<deadline:
            if sim.model.time!=previous:previous=sim.model.time;stable=time.monotonic()
            if time.monotonic()-stable>.5:break
            time.sleep(.02)
        else:raise AssertionError('Gazebo clock did not pause after USB loss')
        assert sim.control=='hitl' and sim.command()==0
        print('PASS: Gazebo + USB firmware shim: auto handoff, board motor outputs, virtual sensors, actual serial logs, surface reset, disconnect pause, no reference fallback')
    except Exception:
        print('Diagnostic:',sim.model.time,sim.control,sim.running,sim.hitl.snapshot(),flush=True)
        raise
    finally:
        sim.stop_event.set()
        for thread in threads:thread.join(3)
        sim.hitl.close();sim.sketch.stop();sim.backend.close()
        if board.poll() is None:board.terminate();board.wait(timeout=3)
        board.stderr.close()
        if master is not None:os.close(master)
        os.close(slave)
