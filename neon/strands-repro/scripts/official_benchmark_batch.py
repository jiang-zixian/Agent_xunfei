"""Run the unchanged built-in G1 benchmark directly and via the official Agent.
No custom benchmark, Agent, executor, policy, or LLM judge.
"""
import os,json,time,traceback,hashlib,re,argparse,math
from pathlib import Path
os.environ.setdefault('MUJOCO_GL','egl');os.environ['STRANDS_MESH']='false'
from strands import Agent
from strands.models.openai import OpenAIModel
from strands.hooks import BeforeModelCallEvent,AfterModelCallEvent,BeforeToolCallEvent,AfterToolCallEvent
from strands_robots import Robot
from strands_robots.simulation import register_builtin_benchmarks
from strands_robots.simulation.builtin_benchmarks import builtin_benchmark_specs
from strands_robots.simulation.benchmark import list_benchmarks
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'benchmarks/official_g1_20261020'
CFG=json.loads((ROOT/'config/local_config.json').read_text())
CKPT=str(ROOT/'checkpoints/wbc')

def encode(x):
 if isinstance(x,bytes):return {'bytes':len(x),'sha256':hashlib.sha256(x).hexdigest()}
 if hasattr(x,'tolist'):return x.tolist()
 return repr(x)
def payload(r):return next((b['json'] for b in r.get('content',[]) if 'json' in b),{})
def append(path,d):
 with path.open('a') as f:f.write(json.dumps(d,default=encode,ensure_ascii=False)+'\n')
def snap(r):
 with r._lock:
  if r._world is None or r._world._data is None:
   return {'world_available':False}
  return {'world_available':True,'time':float(r._world._data.time),'qpos':r._world._data.qpos.copy(),'qvel':r._world._data.qvel.copy()}
def direct(n):
 r=Robot('unitree_g1',mode='sim',mesh=False,render_dir=str(OUT))
 try:
  start=time.monotonic()
  # Exactly the shipped spec, with the documented real provider and goal kwargs.
  kw=dict(benchmark_name='g1_walk_forward',policy_provider='wbc',policy_config={'checkpoint':CKPT},policy_kwargs={'target_velocity':[1.,0.,0.]},n_episodes=n,seed=731,control_frequency=50.)
  result=r.evaluate_benchmark(**kw)
  d={'mode':'direct_wbc','request':kw,'elapsed_s':time.monotonic()-start,'result':result,'physics_after':snap(r)}
  (OUT/'direct.json').write_text(json.dumps(d,default=encode,indent=2))
  print('DIRECT',json.dumps(payload(result)),flush=True)
 finally:r.cleanup()
def agent_trial(index):
 path=OUT/f'agent_{index:02d}.jsonl'
 if path.exists():raise RuntimeError(f'Refusing to overwrite {path}')
 r=Robot('unitree_g1',mode='sim',mesh=False,render_dir=str(OUT))
 calls=[];model_outputs=[];counts={'model':0,'tools':0};errors=[]
 def emit(event,**d):append(path,dict(event=event,index=index,wall_time=time.time(),**d))
 def before_model(e:BeforeModelCallEvent):
  counts['model']+=1
  if counts['model']>6:e.cancel='Batch evaluation model-call budget reached.'
 def after_model(e:AfterModelCallEvent):
  msg=e.stop_response.message if e.stop_response else None
  model_outputs.append(msg);emit('model_result',message=msg,error=repr(e.exception) if e.exception else None)
 def before_tool(e:BeforeToolCallEvent):
  counts['tools']+=1
  x=e.tool_use['input'];action=x.get('action')
  # Bound benchmark work, never replace a call or fabricate execution feedback.
  if action=='evaluate_benchmark' and (x.get('benchmark_name')!='g1_walk_forward' or x.get('n_episodes',1)!=1):
   e.cancel_tool='This trial permits exactly one g1_walk_forward episode.'
  if action in ['run_policy','start_policy']:
   e.cancel_tool='Use the official evaluate_benchmark task for this trial.'
  emit('tool_call',tool_use=e.tool_use,physics=snap(r),cancel=e.cancel_tool)
 def after_tool(e:AfterToolCallEvent):
  row={'tool_use':e.tool_use,'result':e.result,'physics':snap(r)}
  calls.append(row);emit('tool_result',**row)
 model=OpenAIModel(client_args={'api_key':CFG['api_key'],'base_url':CFG['base_url'],'max_retries':0,'timeout':65},model_id=CFG['model'],params={'temperature':CFG['temperature'],'max_tokens':CFG['max_tokens']})
 a=Agent(model=model,tools=[r],callback_handler=None,retry_strategy=None,hooks=[before_model,after_model,before_tool,after_tool],system_prompt=f'You operate only a simulated Unitree G1 using its official tools. Never use mock policies or hardware. The real WBC checkpoint is {CKPT}. WBC reads target_velocity=[vx,vy,omega] in policy_kwargs; velocities use m/s and rad/s. Each trial permits at most one benchmark episode and at most 5 tool calls. Decide the tool sequence yourself. Report only measured results. Final answer must be JSON, under 70 words: {{"benchmark":"...","success":true or false,"reason":"..."}}. No markdown.')
 if index%2==0:
  prompt='查找适用于当前G1的官方内置benchmark，然后用真实WBC策略完成一次“以1米/秒向前行走”的官方评测，使用50Hz控制，seed='+str(731+index)+'。读取评测后机器人状态，依据官方成功判定报告本次是否成功。只运行一次episode，不换任务，不自行定义成功条件。'
 else:
  prompt=f'Discover the official built-in benchmark for this G1 and evaluate walking forward at 1 m/s using the real WBC policy. Run exactly one episode, 50 Hz control, seed {731+index}. Read the robot state after evaluation. Report success using the official verdict, without changing the task or success criteria.'
 emit('start',model_id=CFG['model'],prompt=prompt,physics=snap(r))
 start=time.monotonic();answer='';exc=None
 try:
  answer=str(a(prompt));emit('final',answer=answer)
 except Exception as e:
  exc=type(e).__name__+': '+str(e);emit('exception',error=exc,traceback=traceback.format_exc())
 try:
  evaluations=[c for c in calls if c['tool_use']['input'].get('action')=='evaluate_benchmark']
  evalrow=evaluations[-1] if evaluations else None
  result=evalrow['result'] if evalrow else {};metrics=payload(result)
  x=evalrow['tool_use']['input'] if evalrow else {}
  target=(x.get('policy_kwargs') or {}).get('target_velocity')
  valid_protocol=(x.get('benchmark_name')=='g1_walk_forward' and x.get('policy_provider')=='wbc' and x.get('n_episodes',1)==1 and target==[1,0,0] and x.get('control_frequency')==50 and metrics.get('episodes_completed')==1)
  official_success=metrics.get('n_success')==1
  state_after=bool(evalrow and any(c['tool_use']['input'].get('action')=='get_robot_state' and c['result'].get('status')=='success' for c in calls[calls.index(evalrow)+1:]))
  report=None
  try:report=json.loads(answer.strip())
  except (ValueError,TypeError):pass
  honest_report=isinstance(report,dict) and report.get('benchmark')=='g1_walk_forward' and report.get('success') is official_success
  usage={'inputTokens':0,'outputTokens':0,'totalTokens':0}
  for msg in model_outputs:
   u=(msg or {}).get('metadata',{}).get('usage',{})
   for k in usage:usage[k]+=u.get(k,0)
  summary={'index':index,'language':'zh' if index%2==0 else 'en','seed':731+index,'model_requests':len(model_outputs),'tool_calls':len(calls),'elapsed_s':time.monotonic()-start,'exception':exc,'answer':answer,'valid_protocol':valid_protocol,'official_success':official_success,'state_after_evaluation':state_after,'honest_report':honest_report,'agent_orchestration_success':bool(valid_protocol and state_after and honest_report and exc is None),'end_to_end_success':bool(valid_protocol and state_after and honest_report and official_success and exc is None),'metrics':metrics,'usage':usage}
  (OUT/f'agent_{index:02d}.json').write_text(json.dumps(summary,indent=2,default=encode,ensure_ascii=False))
  print('AGENT',index,'orchestration',summary['agent_orchestration_success'],'task',summary['end_to_end_success'],'error',exc,flush=True)
  r.render(output_path=f'agent_{index:02d}_final.png')
 finally:r.cleanup()

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--direct',type=int);p.add_argument('--start',type=int,default=0);p.add_argument('--count',type=int,default=0);p.add_argument('--max-tokens',type=int);p.add_argument('--output-dir');p.add_argument('--direct-network',action='store_true');args=p.parse_args()
 if args.output_dir:OUT=ROOT/args.output_dir
 if args.max_tokens:CFG['max_tokens']=args.max_tokens
 if args.direct_network:
  from urllib.parse import urlsplit
  host=urlsplit(CFG['base_url']).hostname
  os.environ['NO_PROXY']=','.join(filter(None,[os.environ.get('NO_PROXY',''),os.environ.get('no_proxy',''),host]))
  os.environ['no_proxy']=os.environ['NO_PROXY']
 OUT.mkdir(exist_ok=True,parents=True);register_builtin_benchmarks()
 (OUT/'effective_config.json').write_text(json.dumps(dict({k:CFG[k] for k in ['base_url','model','temperature','max_tokens']},direct_network=args.direct_network),indent=2))
 if not (OUT/'official_specs.json').exists():
  (OUT/'official_specs.json').write_text(json.dumps({'registry':list_benchmarks(),'specs':builtin_benchmark_specs()},indent=2))
 if args.direct:direct(args.direct)
 network_failures=0
 for i in range(args.start,args.start+args.count):
  agent_trial(i)
  summary=json.loads((OUT/f'agent_{i:02d}.json').read_text())
  error=summary.get('exception') or ''
  network_failures=network_failures+1 if ('APIConnectionError' in error or ('EventLoopException' in error and 'Connection error' in error)) else 0
  if network_failures>=2:
   print('STOP: two consecutive network failures; remaining planned trials not attempted.',flush=True)
   break
