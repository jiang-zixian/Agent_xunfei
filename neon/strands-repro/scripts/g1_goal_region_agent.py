"""Known-position goal reaching using the official Agent and WBC tool only.
This is a composed test task, not a bundled navigation planner or Nav2 stack.
"""
import os,json,time,hashlib,traceback,math
from pathlib import Path
os.environ.setdefault('MUJOCO_GL','egl');os.environ['STRANDS_MESH']='false'
from strands import Agent
from strands.models.openai import OpenAIModel
from strands.hooks import BeforeModelCallEvent,AfterModelCallEvent,BeforeToolCallEvent,AfterToolCallEvent
from strands_robots import Robot
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'humanoid-capabilities';OUT.mkdir(exist_ok=True)
ART=OUT/'artifacts';ART.mkdir(exist_ok=True)
CFG=json.loads((ROOT/'config/local_config.json').read_text())
from urllib.parse import urlsplit
os.environ['NO_PROXY']=','.join(filter(None,[os.getenv('NO_PROXY',''),os.getenv('no_proxy',''),urlsplit(CFG['base_url']).hostname]));os.environ['no_proxy']=os.environ['NO_PROXY']
LOG=OUT/'navigation_agent.jsonl'
if LOG.exists():raise RuntimeError('Existing trial; refuse to overwrite')
def encode(x):
 if isinstance(x,bytes):return {'bytes':len(x),'sha256':hashlib.sha256(x).hexdigest()}
 if hasattr(x,'tolist'):return x.tolist()
 return repr(x)
def emit(event,**d):
 with LOG.open('a') as f:f.write(json.dumps(dict(event=event,wall_time=time.time(),**d),default=encode,ensure_ascii=False)+'\n')
 print(event,d.get('tool_use',{}).get('input',{}),flush=True)
r=Robot('unitree_g1',mode='sim',mesh=False,render_dir=str(ART))
def snap():
 with r._lock:
  if r._world is None:return {'world_available':False}
  return {'world_available':True,'time':float(r._world._data.time),'qpos':r._world._data.qpos.copy(),'qvel':r._world._data.qvel.copy()}
counter={'model':0,'tool':0};outputs=[];tool_rows=[]
def bm(e:BeforeModelCallEvent):
 counter['model']+=1
 if counter['model']>16:e.cancel='Navigation test model-call budget reached.'
def am(e:AfterModelCallEvent):
 msg=e.stop_response.message if e.stop_response else None;outputs.append(msg);emit('model_result',message=msg,error=repr(e.exception) if e.exception else None)
def bt(e:BeforeToolCallEvent):
 counter['tool']+=1;x=e.tool_use['input'];a=x.get('action')
 if a=='run_policy':
  v=(x.get('policy_kwargs') or {}).get('target_velocity');duration=x.get('duration',10)
  if x.get('policy_provider')!='wbc' or not isinstance(v,list) or len(v)!=3 or any(abs(float(z))>.6 for z in v) or duration>2 or duration<=0:
   e.cancel_tool='Trial permits real WBC, three velocity components within +/-0.6, duration in (0,2] only.'
 elif a not in ['get_robot_state','get_state','render','list_cameras']:
  e.cancel_tool='Known-position goal task permits state/camera reads and WBC; no teleport, reset or world mutation.'
 if counter['tool']>16:e.cancel_tool='Tool-call budget reached.'
 emit('tool_call',tool_use=e.tool_use,physics=snap(),cancel=e.cancel_tool)
def at(e:AfterToolCallEvent):
 row={'tool_use':e.tool_use,'result':e.result,'physics':snap()};tool_rows.append(row);emit('tool_result',**row)
 if e.tool_use['input'].get('action')=='run_policy' and e.result.get('status')=='success':
  r.render(output_path=f'nav_segment_{len(tool_rows):02d}.png')
model=OpenAIModel(client_args={'api_key':CFG['api_key'],'base_url':CFG['base_url'],'max_retries':0,'timeout':65},model_id=CFG['model'],params={'temperature':0,'max_tokens':2048})
a=Agent(model=model,tools=[r],callback_handler=None,retry_strategy=None,hooks=[bm,am,bt,at],system_prompt=f'You control only a MuJoCo G1. Use the actual returned base position/velocity to decide each next velocity. Locomotion uses run_policy with policy_provider="wbc", policy_config={{"checkpoint":"{ROOT / "checkpoints/wbc"}"}}, policy_kwargs={{"target_velocity":[vx,vy,omega]}}, control_frequency=50. Velocities are body-frame m/s and rad/s. Issue ONE tool call at a time; movement then state query must be sequential. Choose your own short segments, each duration <=2 seconds, velocity components <=0.6 absolute. No move_to (that moves a wrist, not the base), teleport, reset, state loading or custom controllers. Stop with the official zero-velocity WBC policy, not by ending physics time. Return final JSON under 80 words, with success and measured final x,y,height,speed. At most 16 tool calls.')
prompt='Goal: move the G1 base into the circular region centered at world (x=0.8,y=0.35), radius 0.25 m, on this empty flat floor. Keep base height above 0.5 m and finish with horizontal speed below 0.12 m/s. Read current state first, choose short WBC velocity segments using feedback, and verify final state after a zero-velocity balance segment. You have ground-truth pose from MuJoCo, no map-building or obstacle task. Do not claim success without final measured checks.'
emit('start',prompt=prompt,physics=snap(),config={'model':CFG['model'],'max_tokens':2048,'goal':[.8,.35],'radius':.25,'speed_threshold':.12})
answer='';exception=None;t=time.monotonic()
try:
 result=a(prompt);answer=str(result);emit('final',answer=answer)
except Exception as e:exception=type(e).__name__+': '+str(e);emit('exception',error=exception,traceback=traceback.format_exc())
finally:
 s=snap();q=s.get('qpos',[]);v=s.get('qvel',[]);dist=math.hypot(q[0]-.8,q[1]-.35) if len(q)>2 else None;speed=math.hypot(v[0],v[1]) if len(v)>1 else None
 zero=any(t['tool_use']['input'].get('action')=='run_policy' and (t['tool_use']['input'].get('policy_kwargs') or {}).get('target_velocity')==[0,0,0] and t['result'].get('status')=='success' for t in tool_rows)
 measured=bool(dist is not None and dist<=.25 and q[2]>.5 and speed<.12 and zero)
 usage={k:sum((m or {}).get('metadata',{}).get('usage',{}).get(k,0) for m in outputs) for k in ['inputTokens','outputTokens','totalTokens']}
 out={'task_kind':'composed known-pose goal-region reaching; no navigation stack','goal':[.8,.35],'radius':.25,'exception':exception,'answer':answer,'elapsed_s':time.monotonic()-t,'final_physics':s,'distance_to_goal':dist,'horizontal_speed':speed,'zero_velocity_policy_executed':zero,'measured_task_success':measured,'end_to_end_success':measured and exception is None,'model_calls':len(outputs),'tool_calls':len(tool_rows),'usage':usage}
 (OUT/'navigation_result.json').write_text(json.dumps(out,default=encode,indent=2,ensure_ascii=False));r.render(output_path='nav_final.png');r.cleanup();print('RESULT',json.dumps(out,default=encode),flush=True)
