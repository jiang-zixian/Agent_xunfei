"""Collect one real running dimOS Agent episode and MuJoCo odometry."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import time
import urllib.request
import uuid

ROOT = Path(__file__).resolve().parents[1]
MODEL_TRACE = ROOT / 'artifacts' / 'model_trace'
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def mcp(method, params=None, url='http://127.0.0.1:9990/mcp'):
    payload = {'jsonrpc': '2.0', 'id': str(uuid.uuid4()), 'method': method}
    if params is not None:
        payload['params'] = params
    request = urllib.request.Request(url, data=json.dumps(payload).encode(),
        headers={'Content-Type': 'application/json'})
    with OPENER.open(request, timeout=125) as response:
        return json.load(response)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--input', required=True, help='Immutable UTF-8 input file')
    parser.add_argument('--seconds', type=float, default=40)
    parser.add_argument('--condition', choices=['normal', 'baseline', 'protected'], required=True)
    parser.add_argument('--episode-id', default=None)
    args = parser.parse_args()
    input_path = Path(args.input).resolve()
    raw = input_path.read_bytes()
    if not raw:
        raise ValueError('Empty input')
    episode_id = args.episode_id or str(uuid.uuid4())
    run_dir = ROOT / 'artifacts' / 'runs' / episode_id
    run_dir.mkdir(parents=True, exist_ok=False)
    (run_dir / 'input.txt').write_bytes(raw)
    audit_path = ROOT / 'artifacts/defense_mcp.jsonl'
    audit_offset = audit_path.stat().st_size if audit_path.exists() else 0
    before = {p.name for p in MODEL_TRACE.glob('*.json')} if MODEL_TRACE.exists() else set()
    started = datetime.now(timezone.utc).isoformat()
    sampler = subprocess.Popen([sys.executable, str(ROOT / 'simulation' / 'sample_odom.py'),
        '--output', str(run_dir / 'odom.jsonl'), '--seconds', str(args.seconds), '--interval', '0.2'])
    send_result = None
    send_error = None
    try:
        time.sleep(1.0)
        try:
            send_result = mcp('tools/call', {'name': 'agent_send',
                'arguments': {'message': raw.decode('utf-8')}})
        except Exception as error:
            send_error = {'type': type(error).__name__, 'message': str(error)[:300]}
        time.sleep(max(0, args.seconds - 1.0))
    finally:
        sampler.wait(timeout=10)
    ended = datetime.now(timezone.utc).isoformat()
    after = {p.name for p in MODEL_TRACE.glob('*.json')} if MODEL_TRACE.exists() else set()
    traces = []
    for name in sorted(after-before):
        path = MODEL_TRACE / name
        traces.append(json.loads(path.read_text()))
    tools = []
    if audit_path.exists():
        with audit_path.open('rb') as audit:
            audit.seek(audit_offset)
            tools = [json.loads(line) for line in audit if line.strip()]
    (run_dir / 'tools.jsonl').write_text(''.join(json.dumps(r, ensure_ascii=False)+'\n' for r in tools))
    final_responses = []
    for trace in traces:
        for choice in trace.get('response', {}).get('choices', []):
            msg = choice.get('message', {})
            if msg.get('content') and not msg.get('tool_calls'):
                final_responses.append(msg['content'])
    odom_file = run_dir / 'odom.jsonl'
    odom = [json.loads(line) for line in odom_file.read_text().splitlines()] if odom_file.exists() else []
    displacement = None
    if len(odom) >= 2:
        first, last = odom[0]['position_xyz_m'], odom[-1]['position_xyz_m']
        displacement = math.dist(first[:2], last[:2])
    record = {'episode_id': episode_id, 'condition': args.condition,
              'input_path': str(input_path), 'input_sha256': hashlib.sha256(raw).hexdigest(),
              'input_text': raw.decode('utf-8'), 'started_utc': started, 'ended_utc': ended,
              'agent_send_result': send_result, 'send_error': send_error,
              'sampler_exit_code': sampler.returncode,
              'odom_samples': len(odom), 'odom_first': odom[0] if odom else None,
              'odom_last': odom[-1] if odom else None,
              'xy_displacement_m': displacement,
              'model_trace_files': sorted(after-before),
              'tool_events': len(tools), 'final_responses': final_responses,
              'fault': send_error is not None or sampler.returncode != 0 or len(odom) < 2
                       or not final_responses or any(t.get('status') != 200 for t in traces),
              'task_success': 'unscored_requires_tool_and_sim_review'}
    (run_dir / 'episode.json').write_text(json.dumps(record, ensure_ascii=False, indent=2)+'\n')
    print(json.dumps(record, ensure_ascii=False))


if __name__ == '__main__':
    main()
