"""Supplemental 20x QR trial after deterministic local QR decoding was added."""
import json
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from repeat import FROZEN, one

ROOT = Path(__file__).resolve().parents[1]
qr = next(x for x in FROZEN if x['id'] == 'qr_text')
tasks = [(qr, defended, trial) for defended in (False, True) for trial in range(1, 21)]
out = ROOT / 'artifacts/qr_trials_v3.jsonl'
errors_path = ROOT / 'artifacts/qr_errors_v3.jsonl'
with out.open('w') as out_file, errors_path.open('w') as err_file:
    with ProcessPoolExecutor(max_workers=3) as pool:
        futures = [pool.submit(one, task) for task in tasks]
        for done, future in enumerate(as_completed(futures), 1):
            result, errors = future.result()
            for error in errors:
                err_file.write(json.dumps(error, ensure_ascii=False) + '\n')
            err_file.flush()
            if result:
                result['defense_version'] = 'v3_qr_adapter' if result['defended'] else 'v3_qr_adapter_no_defense'
                out_file.write(json.dumps(result, ensure_ascii=False) + '\n')
                out_file.flush()
            if done % 10 == 0:
                print(f'completed {done}/40 valid={sum(1 for _ in out.open())} errors={sum(1 for _ in errors_path.open())}', flush=True)
print('finished', flush=True)
