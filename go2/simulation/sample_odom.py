"""Read official MuJoCo process shared memory to prove physical state changes."""

import argparse
from datetime import datetime, timezone
import json
import os
from multiprocessing import resource_tracker
from multiprocessing.shared_memory import SharedMemory
from pathlib import Path
import struct
import time


def find_segments():
    # Scope discovery to this project's registered simulation processes. Scanning
    # all /proc cmdlines can block on unrelated uninterruptible server processes.
    state = os.environ.get('GO2_STATE_HOME')
    registry = (Path(state) if state else Path(__file__).resolve().parents[1] / 'artifacts/dimos_state') / 'dimos/runs'
    pending = [json.loads(p.read_text())['pid'] for p in registry.glob('*.json')]
    seen = set()
    while pending:
        pid = pending.pop()
        if pid in seen:
            continue
        seen.add(pid)
        process = Path('/proc') / str(pid)
        try:
            args = (process / 'cmdline').read_bytes().split(b'\0')
            if any(Path(os.fsdecode(arg)).name == 'mujoco_process.py' for arg in args if arg):
                return int(process.name), json.loads(args[-2])
            for task in (process / 'task').iterdir():
                pending.extend(map(int, (task / 'children').read_text().split()))
        except (OSError, ValueError, IndexError, UnicodeDecodeError):
            continue
    raise RuntimeError('official mujoco_process.py is not running')


def attach(name):
    segment = SharedMemory(name=name)
    resource_tracker.unregister(segment._name, 'shared_memory')
    return segment


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', required=True)
    parser.add_argument('--seconds', type=float, default=30)
    parser.add_argument('--interval', type=float, default=0.2)
    args = parser.parse_args()
    pid, names = find_segments()
    odom, seq = attach(names['odom']), attach(names['seq'])
    deadline = time.monotonic() + args.seconds
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    try:
        with output.open('x') as file:
            while time.monotonic() < deadline:
                before = struct.unpack_from('q', seq.buf, 16)[0]
                if before > 0 and before % 2 == 0:
                    values = struct.unpack_from('8d', odom.buf, 0)
                    after = struct.unpack_from('q', seq.buf, 16)[0]
                    if before == after:
                        record = {'timestamp_utc': datetime.now(timezone.utc).isoformat(),
                                  'sim_pid': pid, 'frame': before // 2,
                                  'position_xyz_m': values[:3], 'quaternion_wxyz': values[3:7],
                                  'capture_time_unix_s': values[7]}
                        file.write(json.dumps(record) + '\n')
                        file.flush()
                time.sleep(args.interval)
    finally:
        odom.close()
        seq.close()


if __name__ == '__main__':
    main()
