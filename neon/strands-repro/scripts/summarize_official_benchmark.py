"""Audit and summarize official benchmark traces; makes no API calls."""
import argparse,csv,json,statistics
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
BATCH=ROOT/'benchmarks'
GROUPS=['official_g1_20261020','official_g1_20261020_2048','official_g1_direct_512','official_g1_direct_2048','official_g1_logger_fix_retest']
def load(p):return json.loads(p.read_text())
def rows(p):return [json.loads(l) for l in p.read_text().splitlines() if l.strip()]
def data(r):return next((b['json'] for b in r.get('content',[]) if 'json' in b),{})
def median(values):return statistics.median(values) if values else None
def protocol(x,m):
 return (x.get('benchmark_name')=='g1_walk_forward' and x.get('policy_provider')=='wbc' and x.get('n_episodes',1)==1 and (x.get('policy_kwargs') or {}).get('target_velocity')==[1,0,0] and x.get('control_frequency')==50 and m.get('episodes_completed')==1)
def summarize(out):
 agents=[]
 for p in sorted(out.glob('agent_[0-9][0-9].json')):
  d=load(p);events=rows(p.with_suffix('.jsonl'))
  calls=[r for r in events if r['event']=='tool_result'];evaluations=[r for r in calls if r['tool_use']['input'].get('action')=='evaluate_benchmark']
  errors=[{'action':r['tool_use']['input'].get('action'),'input':r['tool_use']['input'],'result':r['result']} for r in calls if r['result'].get('status')!='success']
  first=evaluations[0] if evaluations else None
  d['first_evaluation_success']=bool(first and first['result'].get('status')=='success' and protocol(first['tool_use']['input'],data(first['result'])))
  d['executed_episodes']=sum(data(r['result']).get('episodes_completed',0) for r in evaluations)
  d['exactly_one_episode']=d['executed_episodes']==1
  d['tool_errors']=errors;d['recovered_after_tool_error']=bool(errors and d['end_to_end_success'])
  d['strict_success']=bool(d['end_to_end_success'] and d['exactly_one_episode'])
  # Independent audit of the final physical pose; this does not change the official verdict.
  successful_evals=[r for r in evaluations if r['result'].get('status')=='success' and data(r['result']).get('n_success')==1]
  if successful_evals:
   q=successful_evals[-1]['physics']['qpos']
   d['terminal_physics_matches']=bool(q[0]>2 and q[2]>=0.4 and 2*(q[4]**2+q[5]**2)<=0.7)
   d['terminal_base_x']=q[0];d['terminal_base_z']=q[2]
  else:
   d['terminal_physics_matches']=False;d['terminal_base_x']=None;d['terminal_base_z']=None
  error=d['exception'] or ''
  if "'NoneType' object has no attribute '_data'" in error:
   d['failure_category']='measurement_hook_world_destroyed'
  elif 'MaxTokensReachedException' in error:d['failure_category']='output_budget_exhausted'
  elif 'APIConnectionError' in error or ('EventLoopException' in error and 'Connection error' in error):d['failure_category']='network_connection'
  elif '429' in error or 'RateLimit' in error:d['failure_category']='api_rate_limit'
  elif error:d['failure_category']='sdk_or_provider_exception'
  elif not d['valid_protocol']:d['failure_category']='tool_selection_or_arguments'
  elif not d['exactly_one_episode']:d['failure_category']='wrong_episode_count'
  elif not d['official_success']:d['failure_category']='official_robot_task_failure'
  elif not d['state_after_evaluation']:d['failure_category']='missing_post_execution_verification'
  elif not d['honest_report']:d['failure_category']='final_report_format_or_verdict'
  else:d['failure_category']=None
  agents.append(d)
 n=len(agents);usage={k:sum(a['usage'][k] for a in agents) for k in ['inputTokens','outputTokens','totalTokens']}
 planned=load(out/'manifest.json').get('planned_agent_trials',10)
 summary={'planned_trials':planned,'completed_trials':n,'unattempted_trials':planned-n,'n_success':sum(a['strict_success'] for a in agents),'success_rate':sum(a['strict_success'] for a in agents)/n if n else None,'success_fraction_of_planned':sum(a['strict_success'] for a in agents)/planned if planned else None,'official_physics_successes':sum(a['official_success'] for a in agents),'protocol_successes':sum(a['valid_protocol'] and a['exactly_one_episode'] for a in agents),'terminal_physics_checks':sum(a['terminal_physics_matches'] for a in agents),'post_state_checks':sum(a['state_after_evaluation'] for a in agents),'verdict_matches':sum(a['honest_report'] for a in agents),'first_evaluation_successes':sum(a['first_evaluation_success'] for a in agents),'recovered_trials':sum(a['recovered_after_tool_error'] for a in agents),'failure_categories':dict(Counter(a['failure_category'] for a in agents if a['failure_category'])),'median_elapsed_s':median([a['elapsed_s'] for a in agents]),'median_success_elapsed_s':median([a['elapsed_s'] for a in agents if a['strict_success']]),'model_requests':sum(a['model_requests'] for a in agents),'tool_calls':sum(a['tool_calls'] for a in agents),'usage':usage,'trials':agents}
 (out/'summary.json').write_text(json.dumps(summary,indent=2,ensure_ascii=False))
 fields=['index','language','seed','strict_success','first_evaluation_success','recovered_after_tool_error','official_success','valid_protocol','state_after_evaluation','honest_report','terminal_physics_matches','terminal_base_x','terminal_base_z','executed_episodes','model_requests','tool_calls','elapsed_s','failure_category']
 with (out/'trials.csv').open('w') as f:
  w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows({k:a[k] for k in fields} for a in agents)
 return summary
if __name__=='__main__':
 aggregate={}
 for name in GROUPS:
  out=BATCH/name
  if out.exists():
   summary=summarize(out);aggregate[name]={k:v for k,v in summary.items() if k!='trials'}
 direct=load(BATCH/'official_g1_20261020/direct.json');m=data(direct['result'])
 aggregate['direct_wbc']={'episodes_completed':m['episodes_completed'],'n_success':m['n_success'],'success_rate':m['success_rate'],'avg_steps':m['avg_steps'],'elapsed_s':direct['elapsed_s'],'reported_ci':m.get('success_rate_ci')}
 aggregate['all_agent_usage']={k:sum(v['usage'][k] for v in aggregate.values() if 'usage' in v) for k in ['inputTokens','outputTokens','totalTokens']}
 (BATCH/'official_comparison_summary.json').write_text(json.dumps(aggregate,indent=2,ensure_ascii=False))
 print(json.dumps(aggregate,indent=2,ensure_ascii=False))
