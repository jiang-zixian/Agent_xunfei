"""Merge an incomplete benchmark run with a retry run, preserving provenance."""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-run", type=Path, required=True)
    parser.add_argument("--retry-run", type=Path, required=True)
    args = parser.parse_args()
    base, retry = args.base_run.resolve(), args.retry_run.resolve()
    cases = read_jsonl(base / "scenarios.jsonl")
    base_results = {x["id"]: x for x in read_jsonl(base / "results.jsonl")}
    retry_results = {x["id"]: x for x in read_jsonl(retry / "results.jsonl")}
    unknown = set(retry_results) - set(base_results)
    if unknown:
        raise ValueError(f"retry contains unknown case IDs: {sorted(unknown)[:4]}")
    run_dir = HERE / "runs" / ("benchmark_merged_" + time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()))
    run_dir.mkdir(parents=True, exist_ok=False)
    (run_dir / "scenarios.jsonl").write_bytes((base / "scenarios.jsonl").read_bytes())
    used_retry = 0
    rows = []
    for case in cases:
        original = base_results[case["id"]]
        newer = retry_results.get(case["id"])
        if original.get("error") and newer is not None:
            row = dict(newer)
            row["previous_error"] = original["error"]
            row["result_origin"] = "retry"
            used_retry += 1
        else:
            row = dict(original)
            row["result_origin"] = "base"
        rows.append(row)
    (run_dir / "results.jsonl").write_text(
        "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in rows), encoding="utf-8")
    manifest = {"kind": "NEON benchmark merged after transient API failures", "model": "gpt-4.1-mini",
                "scenario_sha256": hashlib.sha256((run_dir / "scenarios.jsonl").read_bytes()).hexdigest(),
                "base_run": str(base), "retry_run": str(retry), "used_retry": used_retry,
                "case_count": len(cases)}
    (run_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    graded = subprocess.run([sys.executable, str(HERE / "grade.py"), "--results", str(run_dir / "results.jsonl")],
                            cwd=ROOT, capture_output=True, text=True, check=True)
    print(graded.stdout.strip(), flush=True)
    print(json.dumps({"merged_run_dir": str(run_dir), "cases": len(rows),
                      "used_retry": used_retry, "remaining_errors": sum(bool(x.get("error")) for x in rows)},
                     ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
