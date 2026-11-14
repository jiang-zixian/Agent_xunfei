"""Round-trip official harness_memory using actual observed Agent tool calls."""
import os,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
os.environ['STRANDS_MEMORY_DIR']=str(ROOT/'artifacts/harness_memory')
from strands_robots.tools.harness_memory import harness_memory
phase=sys.argv[1]
log=ROOT/'logs'/f'memory_{phase}.json'
if phase=='save':
 rows=[json.loads(l) for l in (ROOT/'logs/agent_main.jsonl').read_text().splitlines()]
 calls=[r['tool_use']['input'] for r in rows if r['event']=='tool_call' and r['tool_use']['input']['action'] in ['get_state','step','get_robot_state']]
 outputs=[harness_memory(action='save_trace',task='g1_physics_probe',trace=calls,summary={'task':'inspect G1, advance MuJoCo, verify state','strategy':'query current state then step and verify','scope':'actual observed tool calls only; this is no walking controller'},backend='mujoco',robot='unitree_g1'),harness_memory(action='append_rule',kind='failure_model',text='A nonexistent G1 joint is rejected; inspect current joint names instead of assuming a command succeeded.')]
else:
 outputs=[harness_memory(action='load_trace',task='g1_physics_probe'),harness_memory(action='load_rules')]
log.write_text(json.dumps({'phase':phase,'pid':os.getpid(),'results':outputs},indent=2))
print(phase,[r['status'] for r in outputs])
