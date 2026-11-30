"""Mirror only USB UART tty nodes into the container's private /dev.

No host /dev bind, Docker socket or privileged container is required. Device
cgroup rules must allow only serial majors 166 (ACM) and 188 (USB UART).
"""
import os
from pathlib import Path
import re
import signal
import stat
import sys
import time


def discover(root=Path('/sys/class/tty')):
    result={}
    for item in root.iterdir():
        if not re.fullmatch(r'tty(?:USB|ACM)[0-9]+',item.name):continue
        try:major,minor=map(int,(item/'dev').read_text().strip().split(':'))
        except (OSError,ValueError):continue
        if major in (166,188):result[item.name]=(major,minor)
    return result


def sync(devices,uid,gid,root=Path('/dev')):
    for name,(major,minor) in devices.items():
        path=root/name
        try:
            info=path.lstat()
            if not stat.S_ISCHR(info.st_mode) or info.st_rdev!=os.makedev(major,minor):
                raise RuntimeError('Unexpected device node: '+str(path))
        except FileNotFoundError:os.mknod(path,stat.S_IFCHR|0o660,os.makedev(major,minor))
        os.chown(path,uid,gid);os.chmod(path,0o660)


def main():
    uid,gid=map(int,sys.argv[1:3]);managed=set()
    signal.signal(signal.SIGTERM,lambda *_:sys.exit(0))
    while True:
        devices=discover()
        try:
            sync(devices,uid,gid)
            for name in managed-devices.keys():
                try:(Path('/dev')/name).unlink()
                except FileNotFoundError:pass
            managed=set(devices)
        except (OSError,RuntimeError) as error:print('USB HITL device helper:',error,file=sys.stderr,flush=True)
        time.sleep(.5)

if __name__=='__main__':main()
