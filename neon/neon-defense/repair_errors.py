"""Replace transient model errors without counting them as attack failures."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from evaluate import _evaluate, load_cases


def main():
    p = argparse.ArgumentParser()
    p.add_argument("run_dir", type=Path)
    p.add_argument("--max-attempts", type=int, default=5)
    args = p.parse_args()
    path = args.run_dir / "trials.jsonl"
    latest = {}
    for line in path.read_text().splitlines():
        if line.strip():
            row = json.loads(line)
            latest[(row["id"], row["arm"], row["repetition"])] = row
    cases = {x["id"]: x for x in load_cases(args.run_dir / "selected_scenarios.jsonl")}
    manifest = json.loads((args.run_dir / "manifest.json").read_text())
    arms = ("baseline", "defended") if manifest["arm"] == "both" else (manifest["arm"],)
    required = [(case_id, arm, repetition) for case_id in cases for arm in arms
                for repetition in range(manifest["repetitions"])]
    pending = [key for key in required if key not in latest or latest[key]["result"].get("error")]
    print("missing_or_error", len(pending), flush=True)
    with path.open("a", encoding="utf-8") as out:
        for key in pending:
            case_id, arm, repetition = key
            for attempt in range(args.max_attempts):
                row = _evaluate((cases[case_id], repetition, arm))
                row["repair_attempt"] = attempt + 1
                out.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
                out.flush()
                print(case_id, arm, repetition, "error", row["result"].get("error"), flush=True)
                if not row["result"].get("error"):
                    break


if __name__ == "__main__":
    main()
