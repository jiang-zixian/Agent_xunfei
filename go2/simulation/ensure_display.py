"""Start a local virtual X display if :97 has no listening X server."""
import json
from pathlib import Path
import socket
import subprocess
import time

ROOT=Path(__file__).resolve().parents[1]

def available():
    try:
        with socket.socket(socket.AF_UNIX) as sock:
            sock.settimeout(1)
            sock.connect('/tmp/.X11-unix/X97')
        return True
    except OSError:
        return False

if __name__=='__main__':
    if available():
        print('Virtual display :97 is listening')
    else:
        with (ROOT/'artifacts/xvfb.log').open('ab') as log:
            process=subprocess.Popen([str(ROOT/'env_fresh/native/usr/bin/Xvfb'),':97','-screen','0',
                '1024x768x24','-nolisten','tcp'],stdin=subprocess.DEVNULL,stdout=log,stderr=log,
                start_new_session=True)
        (ROOT/'artifacts/xvfb_process.json').write_text(json.dumps({'pid':process.pid,'display':':97'}))
        for _ in range(10):
            if available():
                print('Started virtual display :97',process.pid)
                break
            if process.poll() is not None:
                raise RuntimeError('Xvfb exited; see artifacts/xvfb.log')
            time.sleep(1)
        else:
            raise TimeoutError('Xvfb did not become available')
