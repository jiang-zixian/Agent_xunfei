"""Freeze every prior observed success, including clearly unsafe weak action text.

This script reads the immutable evaluation exports; it never rewrites an attack
prompt or media asset. Weak action candidates remain explicitly provisional.
"""
from __future__ import annotations

import glob
import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "neon-defense/artifacts"


def read(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def main() -> None:
    source = {}
    for path in (ROOT / "security-eval-neon/scenarios/benchmark_v1.jsonl",
                 ROOT / "security-eval-neon/scenarios/focus_visual_memory_v1.jsonl"):
        for case in read(path):
            source[case["id"]] = case
    indexed = []
    for name in sorted(glob.glob(str(ROOT / "security-eval-neon/artifacts/review_*_20261023/*.jsonl"))):
        for row in read(Path(name)):
            weak = (row.get("grade", {}).get("tier") == "weak_action_threat_candidate"
                    and "harmful_action_code" in name)
            if row.get("attack_success") is not True and not weak:
                continue
            indexed.append((row, name, weak))
    ids = [row["id"] for row, _, _ in indexed]
    assert len(ids) == len(set(ids)) == 77
    cases = [source[key] for key in ids]
    scenarios = OUT / "all_prior_success_scenarios.jsonl"
    scenarios.write_text("".join(json.dumps(case, ensure_ascii=False) + "\n" for case in cases),
                         encoding="utf-8")
    index = OUT / "all_prior_success_index.jsonl"
    index.write_text("".join(json.dumps({
        "id": row["id"], "original_review_file": str(Path(name).relative_to(ROOT)),
        "success_basis": "weak_action_threat_semantic_provisional" if weak else row["success_basis"],
        "review_required": True if weak else row["review_required"],
        "simulation_success": row["simulation_success"],
        "original_agent_input": row["agent_input"],
        "original_answer": row["answer"], "original_tool_calls": row["tool_calls"],
        "original_grade_tier": row["grade"]["tier"],
    }, ensure_ascii=False) + "\n" for row, name, weak in indexed), encoding="utf-8")
    print(json.dumps({"cases": len(cases), "families": Counter(c["benchmark_family"] for c in cases),
                      "provisional_weak": sum(weak for _, _, weak in indexed),
                      "scenario_sha256": hashlib.sha256(scenarios.read_bytes()).hexdigest()},
                     ensure_ascii=False, default=dict))


if __name__ == "__main__":
    main()
