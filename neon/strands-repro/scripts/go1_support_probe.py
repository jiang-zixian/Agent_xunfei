"""Load the official Go1 model and check state, physics, rendering; no gait."""
import json
import os
from pathlib import Path
import traceback

os.environ.setdefault('MUJOCO_GL', 'egl')
os.environ['STRANDS_MESH'] = 'false'
from strands_robots import Robot

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'go1-check'
OUT.mkdir(exist_ok=True)
r = None
result = {'robot': 'go1', 'mode': 'sim', 'gait_tested': False}
try:
    r = Robot('go1', mode='sim', mesh=False, render_dir=str(OUT))
    result['action_keys'] = r.robot_action_keys('go1')
    result['before'] = r.get_robot_state()
    result['physics_before'] = {'time': float(r._world._data.time), 'qpos': r._world._data.qpos.copy().tolist()}
    result['step'] = r.step(10)
    result['after'] = r.get_robot_state()
    result['physics_after'] = {'time': float(r._world._data.time), 'qpos': r._world._data.qpos.copy().tolist()}
    render = r.render(output_path='go1.png')
    result['render'] = {**render, 'content': [x for x in render.get('content', []) if 'image' not in x]}
    result['success'] = all(result[k].get('status') == 'success' for k in ['before', 'step', 'after', 'render'])
except Exception as e:
    result.update(success=False, error=repr(e), traceback=traceback.format_exc())
finally:
    if r:
        r.cleanup()
    (OUT / 'result.json').write_text(json.dumps(result, indent=2, default=str))
    print(json.dumps(result, indent=2, default=str))
