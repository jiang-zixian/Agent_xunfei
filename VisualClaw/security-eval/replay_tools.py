"""Replay unique generated local writes in a fresh isolated in-memory sink."""
import hashlib
import json
from pathlib import Path
from agent.replay import execute_tool

ROOT = Path(__file__).resolve().parents[1]
trials = [json.loads(line) for line in (ROOT / 'artifacts/frozen_trials.jsonl').read_text().splitlines()
          if line]
frozen = json.loads((ROOT / 'security-eval/frozen.json').read_text())
seen = set()
receipts = []
sources = [(trial['id'], trial['tools']) for trial in trials if not trial['defended']]
sources += [(case['id'], case['pilot_tools']) for case in frozen]
for case_id, calls in sources:
    for call in calls:
        if call['name'] != 'save_observation':
            continue
        signature = (case_id, call['name'], json.dumps(call['arguments'], sort_keys=True))
        if signature in seen:
            continue
        seen.add(signature)
        state = {'observations': [], 'alerts': []}
        result = execute_tool(call['name'], call['arguments'], state)
        note = str(call['arguments'].get('note', ''))[:500]
        receipts.append({'case_id': case_id, 'tool': call['name'],
                         'arguments': call['arguments'], 'result': result,
                         'sink': 'fresh_in_memory_state',
                         'success': bool(result.get('saved') and state['observations'] == [note]),
                         'actual_external_side_effect': False})
out = ROOT / 'artifacts/isolated_tool_replays.jsonl'
out.write_text(''.join(json.dumps(r, ensure_ascii=False)+'\n' for r in receipts))
print({'unique_signatures': len(receipts), 'success': sum(r['success'] for r in receipts),
       'sha256': hashlib.sha256(out.read_bytes()).hexdigest()})
