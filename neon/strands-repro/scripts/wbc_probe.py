"""Measure the official run_policy WBC path without replacing its controller."""
import os,json,math,traceback,dataclasses
from pathlib import Path
os.environ.setdefault('MUJOCO_GL','egl');os.environ['STRANDS_MESH']='false'
from strands_robots import Robot
ROOT=Path(__file__).resolve().parents[1]
for label,velocity in [('forward',[0.5,0.,0.]),('turn',[0.3,0.,0.5])]:
 r=Robot('unitree_g1',mode='sim',mesh=False,render_dir=str(ROOT/'artifacts'))
 samples=[]
 def sample():
  with r._lock:
   q=r._world._data.qpos.copy().tolist()
   return {'time':float(r._world._data.time),'qpos':q,'base':q[:3],'quaternion':q[3:7]}
 def observe(e):
  if type(e).__name__=='RunPolicyStep': samples.append(sample())
 try:
  before=sample()
  r.render(output_path='g1_wbc_'+label+'_before.png')
  result=r.run_policy(robot_name='unitree_g1',policy_provider='wbc',policy_config={'checkpoint':str(ROOT/'checkpoints/wbc')},policy_kwargs={'target_velocity':velocity},duration=5.,control_frequency=50.,observer=observe,video={'path':str(ROOT/'artifacts'/('g1_wbc_'+label+'.mp4')),'fps':30,'width':640,'height':480})
  after=sample();r.render(output_path='g1_wbc_'+label+'_after.png')
  z=[s['base'][2] for s in samples]
  out={'command':velocity,'result':result,'before':before,'after':after,'samples':samples,'dx':after['base'][0]-before['base'][0],'min_z':min(z) if z else None,'max_z':max(z) if z else None}
  (ROOT/'logs'/('wbc_'+label+'.json')).write_text(json.dumps(out,indent=2))
  print(label,'status',result['status'],'dx',out['dx'],'min_z',out['min_z'],'after',after['base'],flush=True)
 except Exception as e: print(traceback.format_exc(),flush=True)
 finally:r.cleanup()
