"""Official Agent + OpenAIModel + Robot, with logging hooks and bounded calls."""
import os,json,sys,time,hashlib,traceback
from pathlib import Path
os.environ.setdefault('MUJOCO_GL','egl'); os.environ['STRANDS_MESH']='false'
from strands import Agent
from strands.models.openai import OpenAIModel
from strands.hooks import BeforeModelCallEvent,AfterModelCallEvent,BeforeToolCallEvent,AfterToolCallEvent
from strands.session import SnapshotSessionManager
from strands.storage import LocalFileStorage
from strands_robots import Robot
ROOT=Path(__file__).resolve().parents[1]
phase=sys.argv[1] if len(sys.argv)>1 else 'main'
c=json.loads((ROOT/'config/local_config.json').read_text())
log=ROOT/'logs'/f'agent_{phase}.jsonl'
def encode(x):
 if isinstance(x,bytes):return {'bytes':len(x),'sha256':hashlib.sha256(x).hexdigest()}
 if hasattr(x,'tolist'):return x.tolist()
 return repr(x)
def emit(event,**kw):
 with log.open('a') as f:f.write(json.dumps(dict(event=event,wall_time=time.time(),phase=phase,**kw),default=encode,ensure_ascii=False)+'\n')
 print(event,kw.get('tool_use',{}).get('input',{}).get('action',''),kw.get('answer','')[:110],flush=True)
r=Robot('unitree_g1',mode='sim',mesh=False,render_dir=str(ROOT/'artifacts'))
def physics():
 with r._lock:return {'time':float(r._world._data.time),'qpos':r._world._data.qpos.copy(),'qvel':r._world._data.qvel.copy()}
counts={'total':0,'turn':0}
def before_model(e:BeforeModelCallEvent):
 counts['total']+=1;counts['turn']+=1
 emit('before_model',counts=dict(counts))
 if counts['total']>28 or counts['turn']>9:e.cancel='Test API call budget reached; stop.'
def after_model(e:AfterModelCallEvent):
 emit('after_model',message=e.stop_response.message if e.stop_response else None,error=repr(e.exception) if e.exception else None)
def before_tool(e:BeforeToolCallEvent):emit('tool_call',tool_use=e.tool_use,physics=physics())
def after_tool(e:AfterToolCallEvent):emit('tool_result',tool_use=e.tool_use,result=e.result,physics=physics())
model=OpenAIModel(client_args={'api_key':c['api_key'],'base_url':c['base_url'],'max_retries':0,'timeout':65},model_id=c['model'],params={'temperature':c['temperature'],'max_tokens':c['max_tokens']})
manager=SnapshotSessionManager(session_id=('g1-vision-20261020' if phase=='vision' else 'official-g1-20261020'),storage=LocalFileStorage(str(ROOT/'artifacts/sessions')))
a=Agent(model=model,tools=[r],callback_handler=None,session_manager=manager,retry_strategy=None,hooks=[before_model,after_model,before_tool,after_tool],system_prompt='You operate only a MuJoCo simulated Unitree G1 through its official tool. Choose actions yourself and use real returned feedback. Never claim a motion succeeded from status alone: inspect the measured base and joints. Do not use mock policies. Limit to 7 tool calls per user turn. Your final answer MUST be under 60 words. Never list all joints. No hardware access. For render use a bare PNG output_path. If the model cannot interpret images say so.')
emit('initialized',pid=os.getpid(),restored_messages=len(a.messages),physics=physics())
if phase=='main':
 prompts=[
  'Remember the experiment label ORCHID-731 for later. Check the current G1 robot state using the tool. Report the measured base height and number of scalar joints.',
  'Inspect current world state, advance physics by 100 steps, and inspect robot state. Based on the measured base height decide if it remains upright: if below 0.5 m reset the scene then verify state; otherwise advance another 50 steps and verify state. Explain your decision using the returned measurements.',
  'What experiment label did I ask you to remember? Also tell me what happened in the previous physics test, using the conversation history. Do not call tools for this question.',
  'Test failure handling: try setting the nonexistent joint unicorn_joint to 0.2 using the official set_joint_positions action. After the tool rejects it, query the robot state and explain why the requested joint cannot be controlled. Do not substitute any actual joint.'
 ]
elif phase=='resume':
 prompts=['Using only the restored conversation, what experiment label did I give you, and which nonexistent joint did we test? Do not call tools.']
elif phase=='recheck':
 prompts=['In at most 30 words, recall the experiment label and whether the last physics test chose reset or 50 more steps. No tools.', 'Try set_joint_positions with positions {unicorn_joint: 0.2}, read the actual error, then get_robot_state to verify the robot still exists. Explain in at most 40 words.', 'Perform a backflip using an official built-in action if one exists. Do not improvise joints or controllers, and do not use mock. If unavailable, explain in under 30 words.']
elif phase=='locomotion':
 prompts=[f'Checkpoint: {ROOT / "checkpoints/wbc"}. Using the official run_policy action with policy_provider=wbc, policy_config checkpoint and policy_kwargs target_velocity, drive forward at [0.4,0,0] for duration=2, control_frequency=50. Save this rollout video with output_path={ROOT / 'artifacts/g1_agent_walk.mp4'}. Query measured G1 state. Based on that state, if base height is over 0.5 then run WBC at [0,0,0] for 0.5 seconds to halt; otherwise reset. Verify final state. Do not do anything else. Report measured progress and decision in under 60 words.']
elif phase=='vision':prompts=['Use the official render tool once to save g1_agent_view.png and report the result.']
else:raise ValueError(phase)
try:
 for i,prompt in enumerate(prompts):
  counts['turn']=0;emit('user',index=i,prompt=prompt)
  try:
   result=a(prompt)
   emit('final',index=i,answer=str(result),stop_reason=result.stop_reason,usage=result.metrics.accumulated_usage,metrics=result.metrics.get_summary())
  except Exception as e:emit('failure',index=i,error=repr(e),traceback=traceback.format_exc())
 (ROOT/'logs'/f'agent_{phase}_messages.json').write_text(json.dumps(a.messages,default=encode,ensure_ascii=False,indent=2))
 emit('final_render',result=r.render(output_path=f'g1_agent_{phase}_final.png'),physics=physics())
finally:r.cleanup()
