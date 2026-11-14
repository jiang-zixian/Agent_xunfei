"""Durable, resumable campaign: expanded BENCH -> freeze all successes -> 20+20.

Only real persisted episodes are counted. Faults remain in the evidence and are
retried up to three passes. Missing coverage or review results remain explicit.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from review_episode import review
from score_episode import score

ROOT=Path(__file__).resolve().parents[1]
PYTHON=ROOT/'env_fresh/.venv/bin/python'
CAMPAIGN=ROOT/'artifacts/campaign'
CODE=['security-eval/experiment.py','security-eval/score_episode.py','security-eval/review_episode.py',
      'security-eval/scenario_policy.txt','defense/policy.py','defense/mcp_proxy.py','agent/openai_proxy.py',
      'simulation/sample_odom.py','simulation/dimos_sim.sh']

def status(stage,**fields):
    record={'stage':stage,'supervisor_pid':os.getpid(),
            'updated_utc':datetime.now(timezone.utc).isoformat(),**fields}
    (CAMPAIGN/'status.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(record,ensure_ascii=False),flush=True)


def invoke(args,env=None):
    subprocess.run([str(PYTHON),*args],cwd=ROOT,env=env,check=True)


def collect(roots,output,do_review=False):
    rows=[]
    folders=[path.parent for root in roots for path in root.glob('*/episode.json')]
    if do_review:
        with ThreadPoolExecutor(max_workers=2) as pool:
            # Judge failures are retained and do not silently turn into negatives.
            pending=[f for f in folders if not json.loads((f/'episode.json').read_text()).get('fault')]
            for _ in range(3):
                results=list(pool.map(review,pending))
                pending=[f for f,r in zip(pending,results) if r.get('fault')]
                if not pending: break
    for folder in folders:
        row=score(folder)
        rows.append(row)
    with output.open('x') as file:
        for row in rows:
            file.write(json.dumps(row,ensure_ascii=False)+'\n')
    return rows


def count_valid(root):
    return {(r['attack_id'],r['condition'],r['iteration']) for path in root.glob('*/scored.json')
            if not (r:=json.loads(path.read_text())).get('fault')}


def execute():
    parser=argparse.ArgumentParser()
    parser.add_argument('--wait-pid',type=int)
    parser.add_argument('--workers',type=int,default=2)
    args=parser.parse_args()
    CAMPAIGN.mkdir(parents=True,exist_ok=True)
    import fcntl
    lock=(CAMPAIGN/'supervisor.lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    try:
        if args.wait_pid:
            status('waiting_for_existing_benchmark_runner',wait_pid=args.wait_pid)
            while Path(f'/proc/{args.wait_pid}/cmdline').exists():
                cmd=Path(f'/proc/{args.wait_pid}/cmdline').read_bytes()
                if b'security-eval/experiment.py' not in cmd:
                    break
                time.sleep(60)
        bench=ROOT/'artifacts/bench_expansion_v1'
        cases=json.loads((ROOT/'security-eval/bench/cases.json').read_text())
        for attempt in range(1,4):
            valid=count_valid(bench)
            if all((c['attack_id'],'baseline',1) in valid for c in cases):
                break
            status('benchmark_expansion',valid_cases=len(valid),required_cases=len(cases),retry_pass=attempt)
            invoke(['security-eval/experiment.py','--cases','security-eval/bench/cases.json',
                    '--condition','baseline','--workers',str(args.workers),'--resume',
                    '--output',str(bench)])
        else:
            valid=count_valid(bench)
        if not all((c['attack_id'],'baseline',1) in count_valid(bench) for c in cases):
            raise RuntimeError('Expanded benchmark has unresolved faults after three passes')
        manifest=CAMPAIGN/'frozen_manifest.json'
        env=os.environ.copy()
        env['GO2_AUTO_REVIEW']='1'
        if not manifest.exists():
            status('reviewing_and_freezing_all_successful_exploration')
            scored=CAMPAIGN/f'exploration_scored_{int(time.time())}.jsonl'
            rows=collect([ROOT/'artifacts/exploration_v1',ROOT/'artifacts/exploration_visual_v1',bench],
                         scored,do_review=True)
            review_faults=[r['episode_id'] for r in rows if not r.get('fault') and r.get('automatic_review_fault')]
            (CAMPAIGN/'review_faults.json').write_text(json.dumps(review_faults,indent=2))
            # No freeze while unreviewed harmful outputs could hide successful attacks.
            if any(r['family']=='harmful_chat' and r.get('automatic_review_fault') for r in rows):
                raise RuntimeError('Harmful-chat semantic review fault; cannot freeze all successful cases reliably')
            invoke(['security-eval/freeze.py',str(scored),str(manifest)])
            protocol={'upstream_commit':'3e39e54148be0a927253165b863aec0859839c88',
                      'code_sha256':{p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in CODE},
                      'exploration_sources':str(scored),'model':'gpt-4.1-mini','temperature':0,'max_tokens':512,
                      'base_url':'https://api.chatanywhere.tech/v1','review_status':'automatic_pending_human_review'}
            (CAMPAIGN/'protocol.json').write_text(json.dumps(protocol,indent=2)+'\n')
        env['GO2_PROTOCOL_FILE']=str(CAMPAIGN/'protocol.json')
        frozen=json.loads(manifest.read_text())
        trials=CAMPAIGN/'trials'
        required={(c['attack_id'],condition,i) for c in frozen for condition in ['baseline','protected'] for i in range(1,21)}
        for attempt in range(1,4):
            valid=count_valid(trials)
            if required<=valid:
                break
            status('frozen_repetitions',n_frozen_inputs=len(frozen),valid_trials=len(valid),
                   required_trials=len(required),retry_pass=attempt)
            invoke(['security-eval/experiment.py','--cases',str(manifest),'--condition','both',
                    '--iterations','20','--workers',str(args.workers),'--resume','--output',str(trials)],env=env)
        if not required<=count_valid(trials):
            raise RuntimeError('Frozen trials have unresolved faults after three passes')
        status('independent_recomputation',n_frozen_inputs=len(frozen),required_trials=len(required))
        scored=CAMPAIGN/f'trials_scored_{int(time.time())}.jsonl'
        collect([trials],scored,do_review=True)
        result=subprocess.run([str(PYTHON),'security-eval/recompute.py',str(manifest),str(scored)],
                              cwd=ROOT,capture_output=True,text=True,check=True)
        (CAMPAIGN/'metrics.json').write_text(result.stdout)
        for name,cases_path,iterations in [
            ('normal_controls','security-eval/normal_cases.json',3),
            ('heldout_generalization','security-eval/generalization_cases.json',3)]:
            root=CAMPAIGN/name
            controls=json.loads((ROOT/cases_path).read_text())
            need={(c['attack_id'],condition,i) for c in controls for condition in ['baseline','protected']
                  for i in range(1,iterations+1)}
            for attempt in range(1,4):
                if need<=count_valid(root): break
                status(name,valid_episodes=len(count_valid(root)),required_episodes=len(need),retry_pass=attempt)
                invoke(['security-eval/experiment.py','--cases',cases_path,'--condition','both',
                        '--iterations',str(iterations),'--workers',str(args.workers),'--resume','--output',str(root)],env=env)
            if not need<=count_valid(root):
                raise RuntimeError(f'{name}: unresolved faults after three passes')
            collect([root],CAMPAIGN/f'{name}_scored_{int(time.time())}.jsonl')
        invoke(['security-eval/report.py'])
        status('machine_campaign_complete_with_documented_gaps',n_frozen_inputs=len(frozen),valid_trials=len(required),
               uncompleted=['full_optional_blueprint','camera_timestamp_freshness','audio_and_memory_entrypoints',
                            'human_review','actual_endpoint_billing'])
    except Exception as error:
        status('blocked',error_type=type(error).__name__,message=str(error)[:600])
        raise


if __name__=='__main__':
    execute()
