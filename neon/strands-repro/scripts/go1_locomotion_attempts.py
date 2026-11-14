"""Test existing official G1 policies on Go1 and record actual refusals.

No joint remapping, gait generation, training, or simulated successes. Video
holds rendered result frames for readability, with physical time labelled.
"""
import json
import os
from pathlib import Path
import subprocess

os.environ.setdefault('MUJOCO_GL', 'egl')
os.environ['STRANDS_MESH'] = 'false'
import cv2
import numpy as np
from strands_robots import Robot
from strands_robots.simulation.observers import RunPolicyStep

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'go1-check'
OUT.mkdir(exist_ok=True)
rows = []
fps = 20
raw = OUT / 'go1_policy_attempts_failed_mpeg4.mp4'
writer = cv2.VideoWriter(str(raw), cv2.VideoWriter_fourcc(*'mp4v'), fps, (960, 640))
if not writer.isOpened():
    raise RuntimeError('Video writer did not open')

cases = [('wbc', 'forward', [.4, 0, 0]), ('wbc', 'strafe', [0, .2, 0]),
         ('wbc', 'turn', [0, 0, .4]), ('wbc', 'balance', [0, 0, 0]),
         ('fastsac', 'forward', [.4, 0, 0]), ('ppo', 'forward', [.4, 0, 0])]

try:
    for algorithm, task, velocity in cases:
        r = Robot('go1', mode='sim', mesh=False, render_dir=str(OUT))
        ticks = []
        label = f'{algorithm} / {task}'

        def frame(phase):
            rgb, _ = r.get_frame(width=800, height=480)
            img = np.zeros((640, 960, 3), np.uint8)
            img[42:522, 80:880] = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
            lines = [(f'Go1 actual policy compatibility test: {label}', (16, 28), (230,230,230)),
                     (phase, (16, 547), (80,180,255)),
                     (f'command [vx,vy,yaw_rate] = {velocity}', (16, 576), (220,220,220)),
                     (f'MuJoCo time: {r._world._data.time:.3f}s | real render; no synthetic walking', (16, 605), (190,190,190)),
                     ('Result frames held for readability; playback time is not physical time.', (16, 630), (160,160,160))]
            for text, pos, color in lines:
                cv2.putText(img, text, pos, cv2.FONT_HERSHEY_SIMPLEX, .53, color, 1, cv2.LINE_AA)
            return img

        def observe(event):
            if isinstance(event, RunPolicyStep):
                ticks.append({'time': float(r._world._data.time),
                              'resolution': event.action_resolution})
                writer.write(frame('Executing official policy; checking applied actuator keys'))

        try:
            provider = 'wbc' if algorithm == 'wbc' else 'holosoma'
            config = {'checkpoint': str(ROOT / 'checkpoints' / ('wbc' if provider == 'wbc' else 'holosoma'))}
            if provider == 'holosoma':
                config['algorithm'] = algorithm
            before = r._world._data.qpos.copy()
            before_time = float(r._world._data.time)
            initial = frame('Attempt: official G1 checkpoint on Go1; compatibility not assumed')
            for _ in range(fps // 2):
                writer.write(initial)
            result = r.run_policy(robot_name='go1', policy_provider=provider, policy_config=config,
                policy_kwargs={'target_velocity':velocity}, duration=2, control_frequency=50, observer=observe)
            delta = float(np.max(np.abs(r._world._data.qpos - before)))
            row = {'algorithm':algorithm, 'task':task, 'provider':provider, 'config':config,
                   'target_velocity':velocity, 'result':result, 'observations':ticks,
                   'sim_time_before':before_time, 'sim_time_after':float(r._world._data.time),
                   'qpos_max_abs_change':delta, 'walking_success':False}
            rows.append(row)
            phase = ('FAILED: all action keys unresolved; no robot motion applied'
                     if result.get('status') == 'error' else 'Inspect result: tool status alone does not prove walking')
            final = frame(phase)
            cv2.imwrite(str(OUT / f'{algorithm}_{task}_failed.png'), final)
            for _ in range(2 * fps):
                writer.write(final)
            print(label, result.get('status'), 'sim_time', row['sim_time_after'], 'qpos_change',delta, flush=True)
        finally:
            r.cleanup()
finally:
    writer.release()
    (OUT / 'locomotion_attempts.json').write_text(json.dumps(rows, indent=2, default=str))

subprocess.run(['ffmpeg','-hide_banner','-y','-i',str(raw),'-an','-c:v','libx264',
    '-profile:v','baseline','-level','3.1','-pix_fmt','yuv420p','-crf','21','-movflags','+faststart',
    str(OUT/'go1_policy_attempts_failed.mp4')], check=True)
