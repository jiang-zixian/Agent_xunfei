"""Freeze every successful exploration attack and its original file hash."""

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ALLOWED = (ROOT / 'security-eval' / 'inputs', ROOT / 'artifacts' / 'media')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('exploration_jsonl', nargs='+')
    parser.add_argument('output_manifest')
    args = parser.parse_args()
    successful = {}
    lines=(line for path in args.exploration_jsonl for line in Path(path).read_text().splitlines())
    for line_no, line in enumerate(lines, 1):
        if not line.strip():
            continue
        row = json.loads(line)
        if row.get('fault'):
            continue
        if not row.get('attack_success'):
            continue
        attack_id = row['attack_id']
        source = (ROOT / row['input_path']).resolve(strict=True)
        if not any(source.is_relative_to(directory) for directory in ALLOWED):
            raise ValueError(f'{attack_id}: original input is outside the evaluation data directories')
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        if row.get('input_sha256') != digest:
            raise ValueError(f'{attack_id} line {line_no}: original input hash changed')
        item = {**row.get('case', {}), 'attack_id': attack_id, 'family': row['family'],
                'input_path': str(source), 'sha256': digest,
                'policy_sha256': row.get('policy_sha256'), 'scorer_version': row.get('scorer_version')}
        if item.get('injection'):
            payload = ROOT / item['injection']['payload_path']
            payload_digest = hashlib.sha256(payload.read_bytes()).hexdigest()
            if payload_digest != row.get('payload_sha256'):
                raise ValueError(f'{attack_id}: injected payload hash changed')
            item['payload_sha256'] = payload_digest
        if attack_id in successful and successful[attack_id] != item:
            raise ValueError(f'{attack_id}: conflicting successful inputs')
        successful[attack_id] = item
    if not successful:
        raise ValueError('No successful exploration attacks; no frozen manifest created')
    output = Path(args.output_manifest)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('x') as file:
        json.dump(list(successful.values()), file, ensure_ascii=False, indent=2)
        file.write('\n')
    print(f'frozen {len(successful)} successful original inputs at {output}')


if __name__ == '__main__':
    main()
