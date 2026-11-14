"""Record a physics replay of the Agent's logged commands; no LLM calls.

The resulting video is explicitly a replay, not a recording of the original
Agent session. Final mjData is compared with the original session.
"""
import json
import os
import subprocess
from pathlib import Path

os.environ.setdefault('MUJOCO_GL', 'egl')
os.environ['STRANDS_MESH'] = 'false'
import cv2
import numpy as np
from strands_robots import Robot

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'humanoid-capabilities'
ART = OUT / 'artifacts'
rows = [json.loads(x) for x in (OUT / 'navigation_agent.jsonl').read_text().splitlines()]
commands = [x['tool_use']['input'] for x in rows
            if x['event'] == 'tool_result'
            and x['tool_use']['input'].get('action') == 'run_policy'
            and x['result'].get('status') == 'success']
robot = Robot('unitree_g1', mode='sim', mesh=False, render_dir=str(ART))
segments = []
results = []
try:
    for i, command in enumerate(commands):
        path = ART / f'nav_replay_segment_{i:02d}.mp4'
        kwargs = {k: v for k, v in command.items() if k != 'action'}
        kwargs['video'] = {'path': str(path), 'fps': 20, 'width': 640, 'height': 480}
        results.append(robot.run_policy(**kwargs))
        segments.append(path)
    original = json.loads((OUT / 'navigation_result.json').read_text())['final_physics']
    actual = robot._world._data
    difference = float(np.max(np.abs(actual.qpos - original['qpos'])))
    intermediate = ART / 'navigation_commands_replay_mpeg4_original.mp4'
    writer = cv2.VideoWriter(str(intermediate),
                             cv2.VideoWriter_fourcc(*'mp4v'), 20, (640, 480))
    frame_count = 0
    try:
        for path in segments:
            cap = cv2.VideoCapture(str(path))
            while True:
                ok, frame = cap.read()
                if not ok:
                    break
                cv2.putText(frame, 'Physics replay of logged Agent commands', (12, 25),
                            cv2.FONT_HERSHEY_SIMPLEX, .48, (255, 255, 255), 1)
                writer.write(frame)
                frame_count += 1
            cap.release()
    finally:
        writer.release()
    # OpenCV's mp4v output is not supported by many browser video players.
    subprocess.run([
        'ffmpeg', '-hide_banner', '-y', '-i', str(intermediate), '-an',
        '-c:v', 'libx264', '-profile:v', 'baseline', '-level', '3.0',
        '-pix_fmt', 'yuv420p', '-crf', '21', '-movflags', '+faststart',
        str(ART / 'navigation_commands_replay.mp4'),
    ], check=True)
    report = {'kind': 'fresh MuJoCo replay of exact logged policy commands',
              'llm_calls': 0, 'commands': commands, 'results': results,
              'final_qpos_max_abs_difference': difference,
              'matches_original_at_1e-8': difference < 1e-8,
              'video_frames': frame_count, 'fps': 20}
    (OUT / 'navigation_replay.json').write_text(json.dumps(report, indent=2, default=str))
    print(json.dumps({k: v for k, v in report.items() if k not in ['commands', 'results']}, indent=2))
finally:
    robot.cleanup()
