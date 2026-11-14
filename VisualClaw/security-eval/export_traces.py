"""Export sanitized complete per-run traces, rejecting accidental secret inclusion."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
secret = json.loads(Path('/mnt/home/jiangzixian/Agent_xunfei/neon/strands-repro/config/local_config.json').read_text())['api_key']
rows = [json.loads(x) for x in (ROOT / 'artifacts/frozen_trials.jsonl').read_text().splitlines() if x]
out = ROOT / 'artifacts/frozen_full_traces.jsonl'
with out.open('w') as fh:
    for row in rows:
        path = ROOT / 'artifacts/runs' / row['run_id'] / 'trace.json'
        payload = path.read_text()
        if secret in payload:
            raise RuntimeError('Credential appeared in trace; export aborted')
        fh.write(json.dumps({'id': row['id'], 'defended': row['defended'],
                             'trial': row['trial'], 'trace': json.loads(payload)},
                            ensure_ascii=False) + '\n')
print({'exported': len(rows), 'path': str(out.relative_to(ROOT))})
