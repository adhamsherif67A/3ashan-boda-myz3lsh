"""Container tooling checks; never installs Docker or creates real devices."""
import hashlib
import json
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('beluga_usb_devices',ROOT/'docker/usb_devices.py')
usb=importlib.util.module_from_spec(spec);spec.loader.exec_module(usb)


class DockerToolingTests(unittest.TestCase):
    def test_original_cad_bytes_match_manifest(self):
        metadata=json.loads((ROOT/'assets/model.json').read_text())
        self.assertEqual(hashlib.sha256((ROOT/'assets/beluga_original.urdf').read_bytes()).hexdigest(),metadata['original_urdf_sha256'])
        for name,expected in metadata['source_sha256'].items():
            self.assertEqual(hashlib.sha256((ROOT/'assets/meshes'/name).read_bytes()).hexdigest(),expected)

    def test_only_usb_serial_classes_are_discovered(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            for name,device in [('ttyUSB0','188:0'),('ttyACM2','166:2'),('ttyS0','4:64'),('ttyUSB8','8:0'),('ttyACM9','not a device')]:
                (root/name).mkdir();(root/name/'dev').write_text(device)
            self.assertEqual(usb.discover(root),{'ttyUSB0':(188,0),'ttyACM2':(166,2)})

    def test_device_helper_never_uses_host_dev_mount(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(usb.os,'mknod') as create,patch.object(usb.os,'chown'),patch.object(usb.os,'chmod'):
                usb.sync({'ttyACM0':(166,0)},1000,1000,Path(folder))
                self.assertEqual(create.call_args.args[0],Path(folder)/'ttyACM0')
                self.assertEqual(create.call_args.args[2],os.makedev(166,0))

    def test_headless_dry_run_and_minimal_usb_permissions(self):
        result=subprocess.run(['bash',str(ROOT/'docker/run.sh'),'--headless','--dry-run','--port=8779'],capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertIn('--device-cgroup-rule',result.stdout)
        self.assertIn('BELUGA_USB_HITL=1',result.stdout)
        self.assertNotIn('--privileged',result.stdout)
        self.assertNotIn('src=/dev,',result.stdout)
        self.assertNotIn('docker.sock',result.stdout)

    def test_no_usb_run_does_not_need_root_or_mknod(self):
        result=subprocess.run(['bash',str(ROOT/'docker/run.sh'),'--headless','--no-usb','--dry-run'],capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertNotIn('--user 0',result.stdout)
        self.assertNotIn('--cap-add',result.stdout)
        self.assertNotIn('BELUGA_USB_HITL',result.stdout)

    def test_invalid_port_fails_before_start(self):
        result=subprocess.run(['bash',str(ROOT/'docker/run.sh'),'--headless','--dry-run','--port=99999'],capture_output=True,text=True)
        self.assertNotEqual(result.returncode,0)
        self.assertIn('65535',result.stderr)

    def test_setup_dry_run_has_correct_build_context(self):
        result=subprocess.run(['bash',str(ROOT/'docker/setup.sh'),'--dry-run'],capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertIn('BELUGA_SOURCE=.',result.stdout)
        self.assertIn('beluga-float:harmonic',result.stdout)


if __name__=='__main__':unittest.main()
