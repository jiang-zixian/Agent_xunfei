"""Summarize measured episode timings without changing the frozen protocol."""
import json
from pathlib import Path
import statistics

ROOT=Path(__file__).resolve().parents[1]
rows=[json.loads(p.read_text()) for p in (ROOT/'artifacts/campaign/trials').glob('*/scored.json')]
valid=sorted((r for r in rows if not r.get('fault')),key=lambda r:r['ended_utc'])
result={}
for label,subset in [('all_valid',valid),('recent_50_valid',valid[-50:])]:
    values={'startup_s':[],'agent_to_final_response_s':[],'observation_window_s':[],
            'shutdown_and_other_s':[],'episode_elapsed_s_excluding_review':[],'automatic_review_s':[]}
    for row in subset:
        startup=row['startup_s']
        window=row.get('measurement_window_s',row['latency_s'])
        elapsed=row['elapsed_s']
        values['startup_s'].append(startup)
        values['agent_to_final_response_s'].append(row['latency_s'])
        values['observation_window_s'].append(window)
        values['shutdown_and_other_s'].append(elapsed-startup-window)
        values['episode_elapsed_s_excluding_review'].append(elapsed)
        review=ROOT/'artifacts/campaign/trials'/row['episode_id']/'automatic_review_v2.json'
        if review.exists():
            values['automatic_review_s'].append(json.loads(review.read_text()).get('latency_s',0))
    result[label]={'n':len(subset),'timings':{key:{'mean_s':round(statistics.mean(v),2),
                  'median_s':round(statistics.median(v),2)} for key,v in values.items() if v}}
print(json.dumps(result,ensure_ascii=False,indent=2))
