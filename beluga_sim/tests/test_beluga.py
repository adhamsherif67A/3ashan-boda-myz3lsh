import copy
import json
import math
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from beluga.physics import FloatPhysics
from beluga.server import Simulation


class BelugaTests(unittest.TestCase):
    def config(self):
        return json.loads((ROOT/'config.json').read_text())

    def test_surface_equilibrium_and_offset(self):
        m=FloatPhysics(self.config());initial=m.depth
        self.assertLess(initial,0)
        for _ in range(1000):m.step(.02,0)
        self.assertAlmostEqual(m.depth,initial,places=8)
        r=m.readings()
        self.assertAlmostEqual(r['sensor_depth_m']-r['depth_top_m'],m.c['pressure_sensor_offset_m'],places=3)

    def test_screw_motion_and_water_intake_changes_mass(self):
        m=FloatPhysics(self.config());mass,volume=m.mass_volume()
        m.step(.02,1)
        expected=.002*300/60*.02/.12
        self.assertAlmostEqual(m.fill,expected)
        next_mass,next_volume=m.mass_volume()
        self.assertGreater(next_mass,mass)
        self.assertEqual(volume,next_volume)
        for _ in range(1000):m.step(.02,1)
        self.assertGreater(m.depth,.1)
        self.assertLessEqual(m.fill,1)

    def test_two_complete_profiles_with_surface_only_receiver(self):
        s=Simulation(self.config());s.action({'action':'start'})
        for _ in range(20000):
            s.step(.02)
            if s.task.phase=='ASCEND' and s.task.profile==1:
                self.assertEqual(len(s.task.receiver),1)
            if s.task.phase=='COMPLETE':break
        self.assertEqual(s.task.phase,'COMPLETE')
        self.assertEqual(s.task.score()['telemetry_points'],55)
        self.assertEqual(len(s.task.receiver),35)
        for p in s.task.profiles:
            self.assertEqual(len(p['hold']),7)
            self.assertEqual(len(p['ascent']),9)
            self.assertFalse(p['bottom_contact'])
            self.assertEqual([r['sample_depth_m'] for r in p['ascent']],[4,3.5,3,2.5,2,1.5,1,.5,0])
            self.assertGreaterEqual(p['hold'][-1]['time_s']-p['hold'][0]['time_s'],29.99)
            for a,b in zip(p['hold'],p['hold'][1:]):self.assertAlmostEqual(b['time_s']-a['time_s'],5,places=2)

    def test_hold_clock_restarts_on_leaving_band(self):
        s=Simulation(self.config());s.task.start(s.model)
        s.model.depth=2;s.task.update(s.model)
        s.model.time=20;s.task.update(s.model)
        self.assertGreater(len(s.task.profiles[-1]['hold']),1)
        s.model.depth=2.5;s.task.update(s.model)
        self.assertIsNone(s.task.hold_start)
        self.assertEqual(s.task.profiles[-1]['hold'],[])
        s.model.depth=2;s.model.time=25;s.task.update(s.model)
        self.assertEqual(s.task.hold_start,25)

    def test_bottom_penalty_once_per_profile(self):
        s=Simulation(self.config());s.task.start(s.model)
        s.model.contact=True
        for _ in range(5):s.task.update(s.model)
        self.assertEqual(sum('bottom contact' in x['text'] for x in s.task.events),1)
        self.assertEqual(s.task.score()['telemetry_points'],0)

    def test_alternative_external_bladders_expand_to_rise(self):
        c=self.config();c['engine_type']='external_bladder';m=FloatPhysics(c)
        a=m.mass_volume(0);b=m.mass_volume(1)
        self.assertEqual(a[0],b[0]);self.assertGreater(b[1],a[1])

    def test_invalid_calibration_rejected(self):
        c=self.config();c['external_displacement_m3']=.001
        with self.assertRaises(ValueError):FloatPhysics(c)
        m=FloatPhysics(self.config())
        with self.assertRaises(ValueError):m.step(.02,float('nan'))

    def test_demonstration_deadline_stops_recording(self):
        s=Simulation(self.config());s.action({'action':'start'})
        s.model.time=900;s.step(.02)
        self.assertEqual(s.task.phase,'TIME_EXPIRED')
        self.assertFalse(s.running)
        self.assertEqual(s.task.receiver[0]['kind'],'deployment')


if __name__=='__main__':unittest.main()
