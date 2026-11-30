"""Optional USB node helper, then drop privileges before any user sketch runs."""
import os
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]

def main():
    args=sys.argv[1:]
    if os.geteuid()==0:
        uid=int(os.environ.get('BELUGA_RUN_UID','1000'))
        gid=int(os.environ.get('BELUGA_RUN_GID','1000'))
        if uid<=0 or gid<=0:raise SystemExit('Run Beluga with a non-root host UID/GID')
        if os.environ.get('BELUGA_USB_HITL')=='1':
            subprocess.Popen([sys.executable,str(ROOT/'docker/usb_devices.py'),str(uid),str(gid)])
        groups=[int(g) for g in os.environ.get('BELUGA_EXTRA_GIDS','').split(',') if g]
        os.setgroups(sorted(set([gid]+groups)));os.setgid(gid);os.setuid(uid)
    os.chdir(ROOT)
    if args and args[0]=='test':
        subprocess.run([sys.executable,'-m','unittest','discover','-s','tests','-v'],check=True)
        os.execv(sys.executable,[sys.executable,'tests/check_gazebo_hitl.py'])
    if args and args[0]=='shell':os.execvp('bash',['bash']+args[1:])
    os.execv(sys.executable,[sys.executable,'run.py']+args)

if __name__=='__main__':main()
