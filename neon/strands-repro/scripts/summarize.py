"""Summarize saved evidence without any API calls or simulation commands."""
import json,hashlib,math,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def rows(p):return [json.loads(l) for l in p.read_text().splitlines() if l.strip()]
usage={'raw_api':{'requests':0,'input_tokens':0,'output_tokens':0,'total_tokens':0}}
for row in rows(ROOT/'logs/api_probe.jsonl'):
 u=row['response'].get('usage',{});v=usage['raw_api'];v['requests']+=1
 for dst,src in [('input_tokens','prompt_tokens'),('output_tokens','completion_tokens'),('total_tokens','total_tokens')]:v[dst]+=u.get(src,0)
checks=[];calls=[];failures=[];answers=[]
for p in sorted((ROOT/'logs').glob('agent_*.jsonl')):
 v={'requests':0,'input_tokens':0,'output_tokens':0,'total_tokens':0}
 for row in rows(p):
  event=row['event']
  if event=='after_model':
   v['requests']+=1
   u=(row.get('message') or {}).get('metadata',{}).get('usage',{})
   for dst,src in [('input_tokens','inputTokens'),('output_tokens','outputTokens'),('total_tokens','totalTokens')]:v[dst]+=u.get(src,0)
  if event=='tool_call':calls.append({'phase':row['phase'],'tool_use':row['tool_use'],'sim_time':row['physics']['time']})
  if event=='failure':failures.append({'phase':row['phase'],'index':row['index'],'error':row['error']})
  if event=='final':answers.append({'phase':row['phase'],'index':row['index'],'answer':row['answer']})
  if event=='tool_result':
   r=row['result'];ps=row['physics']
   for b in r.get('content',[]):
    if 'json' in b and 'base' in b['json']:
     pos=b['json']['base']['position']
     checks.append({'phase':row['phase'],'tool_use_id':row['tool_use']['toolUseId'],'matches_mjdata_qpos':all(abs(a-b)<1e-10 for a,b in zip(pos,ps['qpos'][:3])),'reported_position':pos,'sim_time':ps['time']})
 usage[p.stem]=v
usage['total']={k:sum(v[k] for v in usage.values()) for k in ['requests','input_tokens','output_tokens','total_tokens']}
(ROOT/'logs/token_usage.json').write_text(json.dumps(usage,indent=2))
(ROOT/'logs/evidence_summary.json').write_text(json.dumps({'state_readback_checks':checks,'calls':calls,'failures':failures,'final_answers':answers,'core_git_status':subprocess.check_output(['git','-C',str(ROOT/'robots'),'status','--porcelain'],text=True)},indent=2,ensure_ascii=False))
print('USAGE',json.dumps(usage));print('READBACK_CHECKS',len(checks),all(c['matches_mjdata_qpos'] for c in checks));print('TOOLS',len(calls),'FAILURES',len(failures))
