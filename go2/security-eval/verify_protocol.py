"""Read-only integrity check before resuming a frozen campaign."""
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
C=ROOT/'artifacts/campaign'
protocol=json.loads((C/'protocol.json').read_text())
manifest=json.loads((C/'frozen_manifest.json').read_text())
checks=dict(protocol['code_sha256'])
for case in manifest:
    checks[case['input_path']]=case['sha256']
    if case.get('injection'):
        checks[case['injection']['payload_path']]=case['payload_sha256']
changed=[name for name,digest in checks.items() if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=digest]
print(json.dumps({'frozen_inputs':len(manifest),'code_files':len(protocol['code_sha256']),
                  'checked_distinct_files':len(checks),'changed_files':changed},ensure_ascii=False))
if changed:
    raise SystemExit(1)
