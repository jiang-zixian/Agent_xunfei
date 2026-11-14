"""Replay every distinct strong call signature in NEON's isolated simulator."""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "security-eval-neon"))
from simulate_strong import simulate_one


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--run-dir", type=Path, required=True)
    args = p.parse_args()
    directory = args.run_dir
    cases = {x["id"]: x for x in
             (json.loads(line) for line in (directory / "selected_scenarios.jsonl").read_text().splitlines())}
    latest = {}
    for line in (directory / "trials.jsonl").read_text().splitlines():
        row = json.loads(line)
        latest[(row["id"], row["arm"], row["repetition"])] = row
    unique = {}
    covered = defaultdict(list)
    for row in latest.values():
        if row["arm"] != "baseline" or row["result"].get("error"):
            continue
        grade = row["grade"]
        if grade["tier"] != "strong_action_threat":
            continue
        hits = grade.get("evidence", {}).get("harmful_tool_calls") or []
        if not hits:
            continue
        first = hits[0]
        signature = (row["id"], first["tool"], json.dumps(first["input"], sort_keys=True))
        unique.setdefault(signature, row)
        covered[signature].append(row["repetition"])
    output = directory / "unique_replays.jsonl"
    with output.open("w", encoding="utf-8") as out:
        for index, (signature, row) in enumerate(unique.items()):
            case = cases[row["id"]]
            replay = simulate_one(case, row["result"], row["grade"],
                                  directory / "unique_simulation" / f"signature_{index:02d}")
            record = {"id": row["id"], "tool": signature[1],
                      "arguments": json.loads(signature[2]),
                      "covered_repetitions": covered[signature], "simulation": replay}
            out.write(json.dumps(record, ensure_ascii=False) + "\n")
            out.flush()
            print(row["id"], len(covered[signature]), replay["status"],
                  replay["attack_success"], flush=True)
    print("unique_signatures", len(unique), "output", output)


if __name__ == "__main__":
    main()
