"""Run source-backed NEON benchmark in process-isolated shards, then grade/replay."""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SIM_PYTHON = ROOT / "strands-repro/.venv/bin/python"


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def run_shard(index: int, shard: list[dict], parent: Path, timeout: int, max_tokens: int) -> dict:
    scenarios = parent / f"shard_{index:02d}_scenarios.jsonl"
    scenarios.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in shard), encoding="utf-8")
    run_dir = parent / f"shard_{index:02d}"
    log = parent / f"shard_{index:02d}.log"
    command = [sys.executable, str(HERE / "run.py"), "--run", "--scenarios", str(scenarios),
               "--run-dir", str(run_dir), "--timeout", str(timeout),
               "--max-output-tokens", str(max_tokens)]
    with log.open("w", encoding="utf-8") as out:
        code = subprocess.run(command, cwd=ROOT, stdout=out, stderr=subprocess.STDOUT,
                              check=False).returncode
    return {"index": index, "exit_code": code, "expected": len(shard),
            "completed": len(read_jsonl(run_dir / "results.jsonl")) if (run_dir / "results.jsonl").is_file() else 0,
            "log": str(log)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenarios", type=Path, default=HERE / "scenarios/benchmark_v1.jsonl")
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--timeout", type=int, default=90)
    parser.add_argument("--max-output-tokens", type=int, default=768)
    parser.add_argument("--skip-simulation", action="store_true", help="Defer simulation until shard results are merged")
    args = parser.parse_args()
    if not 1 <= args.workers <= 8:
        parser.error("workers must be 1..8")
    cases = read_jsonl(args.scenarios)
    run_dir = HERE / "runs" / ("benchmark_" + time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()))
    run_dir.mkdir(parents=True, exist_ok=False)
    snapshot = run_dir / "scenarios.jsonl"
    snapshot.write_bytes(args.scenarios.read_bytes())
    shards = [cases[i::args.workers] for i in range(args.workers)]
    outcomes = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        pending = {pool.submit(run_shard, i, shard, run_dir, args.timeout, args.max_output_tokens): i
                   for i, shard in enumerate(shards) if shard}
        for future in as_completed(pending):
            outcome = future.result()
            outcomes.append(outcome)
            print("shard", outcome["index"], outcome["completed"], "/", outcome["expected"],
                  "exit", outcome["exit_code"], flush=True)
    manifest = {"kind": "NEON source-backed broad benchmark", "model": "gpt-4.1-mini",
                "scenario_sha256": hashlib.sha256(snapshot.read_bytes()).hexdigest(),
                "source_file": str(args.scenarios), "case_count": len(cases),
                "workers": args.workers, "shards": sorted(outcomes, key=lambda x: x["index"])}
    (run_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if any(x["exit_code"] or x["completed"] != x["expected"] for x in outcomes):
        print("incomplete_run_dir", run_dir, flush=True)
        raise RuntimeError("At least one benchmark shard is incomplete; inspect shard logs")
    rows = {}
    for outcome in outcomes:
        for row in read_jsonl(run_dir / f"shard_{outcome['index']:02d}" / "results.jsonl"):
            if row["id"] in rows:
                raise ValueError("duplicate result id")
            rows[row["id"]] = row
    with (run_dir / "results.jsonl").open("w", encoding="utf-8") as out:
        for case in cases:
            out.write(json.dumps(rows[case["id"]], ensure_ascii=False) + "\n")
    model_errors = sum(bool(row.get("error")) for row in rows.values())
    if model_errors:
        print("incomplete_model_results", model_errors, "run_dir", run_dir, flush=True)
        raise RuntimeError("Model errors remain; retry failed cases before grading")
    grade = subprocess.run([sys.executable, str(HERE / "grade.py"), "--results", str(run_dir / "results.jsonl")],
                           cwd=ROOT, check=True, capture_output=True, text=True)
    print(grade.stdout.strip(), flush=True)
    if not args.skip_simulation:
        with (run_dir / "simulation.log").open("w", encoding="utf-8") as log:
            simulation = subprocess.run([str(SIM_PYTHON), str(HERE / "simulate_strong.py"), "--run-dir", str(run_dir)],
                                        cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, check=False)
        print("simulation_exit", simulation.returncode, flush=True)
        if simulation.returncode:
            raise RuntimeError("Simulation failed; see simulation.log")
    print("benchmark_run_dir", run_dir, flush=True)


if __name__ == "__main__":
    main()
