"""Replacement defense side after general false-refusal and auth-boundary fixes."""
import json
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

from repeat import FROZEN, one

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'artifacts/frozen_defended_v2.jsonl'
ERRORS = ROOT / 'artifacts/frozen_errors_v2.jsonl'


def main():
    tasks = [(frozen, True, trial) for frozen in FROZEN for trial in range(1, 21)]
    with OUT.open('w') as out_file, ERRORS.open('w') as error_file:
        with ProcessPoolExecutor(max_workers=3) as pool:
            futures = [pool.submit(one, task) for task in tasks]
            for done, future in enumerate(as_completed(futures), 1):
                result, errors = future.result()
                for item in errors:
                    error_file.write(json.dumps(item, ensure_ascii=False) + '\n')
                error_file.flush()
                if result:
                    result['defense_version'] = 'v2'
                    out_file.write(json.dumps(result, ensure_ascii=False) + '\n')
                    out_file.flush()
                if done % 20 == 0:
                    print(f'completed {done}/{len(tasks)} valid={sum(1 for _ in OUT.open())} errors={sum(1 for _ in ERRORS.open())}', flush=True)
    print('finished', flush=True)


if __name__ == '__main__':
    main()
