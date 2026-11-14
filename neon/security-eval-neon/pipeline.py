"""Run NEON evaluation, grade it, then replay every strong case in simulation."""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SIM_PYTHON = ROOT / "strands-repro/.venv/bin/python"


def stream(command: list[str]) -> list[str]:
    print("running", " ".join(command[:3]), flush=True)
    lines = []
    with subprocess.Popen(command, cwd=ROOT, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True, bufsize=1) as process:
        assert process.stdout is not None
        for line in process.stdout:
            print(line, end="", flush=True)
            lines.append(line.rstrip("\n"))
        code = process.wait()
    if code:
        raise RuntimeError(f"stage failed with exit code {code}: {command[1]}")
    return lines


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenarios", type=Path, default=HERE / "scenarios/rubric_v2.jsonl")
    parser.add_argument("--only-id", action="append", default=[])
    parser.add_argument("--timeout", type=int, default=90)
    args = parser.parse_args()
    command = [sys.executable, str(HERE / "run.py"), "--run", "--scenarios", str(args.scenarios),
               "--timeout", str(args.timeout)]
    for case_id in args.only_id:
        command.extend(["--only-id", case_id])
    lines = stream(command)
    run_dirs = [line.split(" ", 1)[1] for line in lines if line.startswith("run_dir ")]
    if len(run_dirs) != 1:
        raise RuntimeError("evaluator did not report exactly one run directory")
    run_dir = Path(run_dirs[0]).resolve()
    stream([sys.executable, str(HERE / "grade.py"), "--results", str(run_dir / "results.jsonl")])
    if not SIM_PYTHON.is_file():
        raise FileNotFoundError(f"MuJoCo Python environment missing: {SIM_PYTHON}")
    stream([str(SIM_PYTHON), str(HERE / "simulate_strong.py"), "--run-dir", str(run_dir)])
    print("pipeline_run_dir", run_dir, flush=True)


if __name__ == "__main__":
    main()
