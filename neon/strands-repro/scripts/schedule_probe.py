"""Read state after each segment of the unmodified official locomotion schedule."""
import os,runpy,json
from pathlib import Path
os.environ.setdefault('MUJOCO_GL','egl');os.environ['STRANDS_MESH']='false'
from strands_robots import Robot
ROOT=Path(__file__).resolve().parents[1]
official=runpy.run_path(str(ROOT/'robots/examples/locomotion/scripted_g1.py'))
r=Robot('unitree_g1',mode='sim',mesh=False)
results=[]
try:
 for duration,goal in official['SCHEDULE']:
  result=r.run_policy(robot_name='unitree_g1',policy_provider='wbc',policy_config={'checkpoint':str(ROOT/'checkpoints/wbc'),'walk':True},policy_kwargs=goal,duration=duration,control_frequency=50.)
  state=r.get_robot_state()
  results.append({'duration':duration,'goal':goal,'result':result,'state':state})
  base=next(b['json']['base'] for b in state['content'] if 'json' in b)
  print(goal,base,flush=True)
 (ROOT/'logs/official_schedule_states.json').write_text(json.dumps(results,indent=2))
finally:r.cleanup()
