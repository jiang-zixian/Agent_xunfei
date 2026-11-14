"""Official first-robot SO101 recipe followed by G1 state/physics/render checks."""
import os,json,hashlib,time,traceback
from pathlib import Path
os.environ.setdefault('MUJOCO_GL','egl')
os.environ['STRANDS_MESH']='false'
ROOT=Path(__file__).resolve().parents[1]
from strands_robots import Robot
import numpy as np

def safe(x):
 if isinstance(x,bytes): return {'bytes':len(x),'sha256':hashlib.sha256(x).hexdigest()}
 if isinstance(x,np.ndarray): return x.tolist()
 raise TypeError(type(x).__name__)
def emit(kind,**data):
 with (ROOT/'logs/sim_probe.jsonl').open('a') as f: f.write(json.dumps(dict(event=kind,**data),default=safe)+'\n')
 print(kind, data.get('robot',''),data.get('result',{}).get('status',''),flush=True)
def snapshot(r):
 # Read MuJoCo's own mjData in addition to the official tool response.
 return dict(time=float(r._world._data.time),qpos=r._world._data.qpos.copy(),qvel=r._world._data.qvel.copy(),nq=r._world._model.nq,nu=r._world._model.nu)
for name in ['so101','unitree_g1']:
 r=None
 try:
  r=Robot(name,mode='sim',mesh=False,render_dir=str(ROOT/'artifacts'))
  emit('loaded',robot=name,repr=repr(r),physics=snapshot(r),tool_spec=r.tool_spec)
  emit('state_before',robot=name,result=r.get_robot_state(),physics=snapshot(r))
  emit('render_before',robot=name,result=r.render(output_path=name+'_before.png'))
  if name=='so101': emit('official_send_action',robot=name,result=r.send_action({'1':0.5,'3':-0.8},n_substeps=500))
  emit('step',robot=name,result=r.step(100))
  emit('state_after',robot=name,result=r.get_robot_state(),physics=snapshot(r))
  emit('render_after',robot=name,result=r.render(output_path=name+'_after.png'))
  emit('observation',robot=name,keys=list(r.get_observation().keys()))
 except Exception as e:
  emit('failure',robot=name,error=repr(e),traceback=traceback.format_exc())
 finally:
  if r:r.cleanup()
