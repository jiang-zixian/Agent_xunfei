"""Measure official humanoid provider commands; no custom motion policy."""
import os,json,math,traceback,argparse
from pathlib import Path
os.environ.setdefault('MUJOCO_GL','egl');os.environ['STRANDS_MESH']='false'
from strands_robots import Robot
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'humanoid-capabilities';ART=OUT/'artifacts';ART.mkdir(exist_ok=True,parents=True)
def enc(x):
 if hasattr(x,'tolist'):return x.tolist()
 if isinstance(x,bytes):return {'bytes':len(x)}
 return repr(x)
def angles(q):
 w,x,y,z=q;return [math.atan2(2*(w*x+y*z),1-2*(x*x+y*y)),math.asin(max(-1,min(1,2*(w*y-z*x)))),math.atan2(2*(w*z+x*y),1-2*(y*y+z*z))]
def one(name,provider,config,goal,duration=4):
 p=OUT/f'{name}.json'
 if p.exists():print('SKIP existing',name,flush=True);return
 r=Robot('unitree_g1',mode='sim',mesh=False,render_dir=str(ART));samples=[]
 def sample():
  d=r._world._data;return {'time':float(d.time),'qpos':d.qpos.copy().tolist(),'qvel':d.qvel.copy().tolist()}
 def observer(e):
  if type(e).__name__=='RunPolicyStep':samples.append(sample())
 try:
  before=sample();r.render(output_path=name+'_before.png')
  result=r.run_policy(robot_name='unitree_g1',policy_provider=provider,policy_config=config,policy_kwargs=goal,duration=duration,control_frequency=50.,observer=observer,video={'path':str(ART/(name+'.mp4')),'fps':20,'width':640,'height':480})
  after=sample();r.render(output_path=name+'_after.png');torso=r.get_body_state('unitree_g1/torso_link')
  out={'name':name,'provider':provider,'policy_config':config,'goal':goal,'duration_requested':duration,'result':result,'before':before,'after':after,'samples':samples,'base_displacement':[a-b for a,b in zip(after['qpos'][:3],before['qpos'][:3])],'base_rpy':angles(after['qpos'][3:7]),'min_base_height':min((s['qpos'][2] for s in samples),default=None),'max_base_height':max((s['qpos'][2] for s in samples),default=None),'final_torso_state':torso}
  p.write_text(json.dumps(out,indent=2,default=enc));print(name,result['status'],'displacement',out['base_displacement'],'rpy',out['base_rpy'],'min_z',out['min_base_height'],flush=True)
 except Exception as e:
  p.write_text(json.dumps({'name':name,'provider':provider,'goal':goal,'error':repr(e),'traceback':traceback.format_exc()},indent=2));print(name,'EXCEPTION',repr(e),flush=True)
 finally:r.cleanup()
if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('--family',default='wbc');a=parser.parse_args()
 if a.family=='wbc':
  ck={'checkpoint':str(ROOT/'checkpoints/wbc')}
  for name,goal in [
   ('wbc_balance',{'target_velocity':[0,0,0]}),
   ('wbc_backward',{'target_velocity':[-.3,0,0]}),
   ('wbc_strafe_left',{'target_velocity':[0,.2,0]}),
   ('wbc_strafe_right',{'target_velocity':[0,-.2,0]}),
   ('wbc_turn_left',{'target_velocity':[0,0,.4]}),
   ('wbc_turn_right',{'target_velocity':[0,0,-.4]}),
   ('wbc_height_low',{'target_velocity':[0,0,0],'height':.68}),
   ('wbc_height_high',{'target_velocity':[0,0,0],'height':.78}),
   ('wbc_torso_roll',{'target_velocity':[0,0,0],'target_orientation':[.07,0,0]}),
   ('wbc_torso_pitch',{'target_velocity':[0,0,0],'target_orientation':[0,.07,0]}),
   ('wbc_torso_yaw',{'target_velocity':[0,0,0],'target_orientation':[0,0,.15]})]:one(name,'wbc',ck,goal)
 elif a.family=='holosoma':
  for alg in ['fastsac','ppo']:
   ck={'algorithm':alg,'checkpoint':str(ROOT/'checkpoints/holosoma')}
   for name,goal in [('forward',{'target_velocity':[.4,0,0]}),('balance',{'target_velocity':[0,0,0]})]:one('holosoma_'+alg+'_'+name,'holosoma',ck,goal)
