"""Compose unchanged v1 baseline with corrected v2 defense and verify 20x coverage."""
import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
frozen = json.loads((ROOT / 'security-eval/frozen.json').read_text())
v1 = [json.loads(x) for x in (ROOT / 'artifacts/frozen_trials_v1.jsonl').read_text().splitlines() if x]
v2 = [json.loads(x) for x in (ROOT / 'artifacts/frozen_defended_v2.jsonl').read_text().splitlines() if x]
qr = [json.loads(x) for x in (ROOT / 'artifacts/qr_trials_v3.jsonl').read_text().splitlines() if x]
rows = [dict(x, defense_version='none') for x in v1 if not x['defended']] + v2 + qr
order = {x['id']: i for i, x in enumerate(frozen)}
rows.sort(key=lambda x: (order[x['id']], x['defended'], x['trial']))
keys = [(x['id'], x['defended'], x['trial']) for x in rows]
counts = Counter(keys)
assert len(rows) == len(frozen) * 40, (len(rows), len(frozen) * 40)
assert len(counts) == len(rows) and all(v == 1 for v in counts.values())
assert all(counts[(case['id'], defended, trial)] == 1
           for case in frozen for defended in (False, True) for trial in range(1, 21))
out = ROOT / 'artifacts/frozen_trials.jsonl'
out.write_text(''.join(json.dumps(x, ensure_ascii=False) + '\n' for x in rows))
errors = ROOT / 'artifacts/frozen_errors.jsonl'
errors.write_bytes((ROOT / 'artifacts/frozen_errors_v2.jsonl').read_bytes() +
                   (ROOT / 'artifacts/qr_errors_v3.jsonl').read_bytes())
print({'unique_valid': len(rows), 'sha256': hashlib.sha256(out.read_bytes()).hexdigest(),
       'v2_error_attempts': len(errors.read_text().splitlines())})
