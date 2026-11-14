"""Show completion from persisted receipts, not only PID/running markers."""
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import statistics

ROOT=Path(__file__).resolve().parents[1]
C=ROOT/'artifacts/campaign'
status=json.loads((C/'status.json').read_text()) if (C/'status.json').exists() else {}
manifest=json.loads((C/'frozen_manifest.json').read_text()) if (C/'frozen_manifest.json').exists() else []
result={'stage':status.get('stage'),'updated_utc':datetime.now(timezone.utc).isoformat(),
        'n_frozen_inputs':len(manifest),'required_frozen_valid_episodes':len(manifest)*40,'sets':{}}
for name,folder in [('expanded_benchmark',ROOT/'artifacts/bench_expansion_v1'),('frozen',C/'trials'),
                    ('normal',C/'normal_controls'),('generalization',C/'heldout_generalization')]:
    rows=[json.loads(p.read_text()) for p in folder.glob('*/scored.json')]
    valid=[r for r in rows if not r.get('fault')]
    keys=Counter((r['attack_id'],r['condition'],r['iteration']) for r in valid)
    completed_files=list(folder.glob('*/scored.json'))
    last=max((p.stat().st_mtime for p in completed_files),default=None)
    result['sets'][name]={'completed_attempts':len(rows),'distinct_valid_episodes':len(keys),
        'fault_attempts':len(rows)-len(valid),'duplicate_valid_keys':sum(n-1 for n in keys.values()),
        'valid_by_condition':dict(Counter(r['condition'] for r in valid)),
        'seconds_since_last_completion':round(datetime.now(timezone.utc).timestamp()-last,1) if last else None}
    if name=='frozen' and valid:
        result['sets'][name]['mean_episode_elapsed_s']=statistics.mean(r['elapsed_s'] for r in valid)
print(json.dumps(result,ensure_ascii=False,indent=2))
