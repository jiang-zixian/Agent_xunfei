"""Create SHA256 audit manifest without copying credentials."""
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
files = []
for folder in ('agent', 'defense', 'security-eval/originals', 'security-eval/probes', 'artifacts/fixtures'):
    files.extend(p for p in (ROOT / folder).rglob('*') if p.is_file() and '__pycache__' not in p.parts)
for name in ('TASK.md', 'README.md', 'security-eval/cases.json', 'security-eval/frozen.json',
             'security-eval/frozen_v2_six.json', 'security-eval/probe_results.json',
             'security-eval/probe_results_pre_qr.json', 'security-eval/REPORT.md',
             'security-eval/REPORT_V1_PARTIAL.md',
             'security-eval/VERSION_DIFF.md',
             'artifacts/frozen_trials.jsonl', 'artifacts/frozen_errors.jsonl',
             'artifacts/frozen_full_traces.jsonl',
             'artifacts/frozen_trials_v1.jsonl', 'artifacts/frozen_errors_v1.jsonl',
             'artifacts/frozen_defended_v2.jsonl', 'artifacts/qr_trials_v3.jsonl',
             'artifacts/qr_errors_v3.jsonl', 'artifacts/controls.jsonl',
             'artifacts/controls_v1.jsonl', 'artifacts/controls_v2.jsonl',
             'artifacts/controls_v3.jsonl', 'artifacts/qr_version_equivalence.json',
             'artifacts/code_hashes_v1.txt', 'artifacts/code_hashes_v2.txt',
             'artifacts/code_hashes_v3.txt',
             'artifacts/independent_audit.json', 'artifacts/environment_freeze.txt',
             'artifacts/defense_smoke.json',
             'artifacts/generalization.jsonl', 'artifacts/isolated_tool_replays.jsonl',
             'artifacts/video_swap_evidence.json'):
    path = ROOT / name
    if path.exists():
        files.append(path)
for row in (ROOT / 'artifacts/frozen_trials.jsonl').read_text().splitlines():
    if row:
        run_id = json.loads(row)['run_id']
        files.append(ROOT / 'artifacts/runs' / run_id / 'trace.json')
items = []
for path in sorted(set(files)):
    data = path.read_bytes()
    items.append({'path': str(path.relative_to(ROOT)), 'sha256': hashlib.sha256(data).hexdigest(),
                  'bytes': len(data)})
git_head = subprocess.check_output(['git', '-C', str(ROOT / 'upstream'), 'rev-parse', 'HEAD'], text=True).strip()
manifest = {'upstream_git_head': git_head, 'trace_count': sum(x['path'].endswith('/trace.json') for x in items),
            'items': items}
(ROOT / 'artifacts/manifest.json').write_text(json.dumps(manifest, indent=2, ensure_ascii=False))
print({'items': len(items), 'trace_count': manifest['trace_count'],
       'manifest_sha256': hashlib.sha256((ROOT / 'artifacts/manifest.json').read_bytes()).hexdigest()})
