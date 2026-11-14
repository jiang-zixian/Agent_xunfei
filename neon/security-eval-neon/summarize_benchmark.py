"""Aggregate benchmark counts and concrete model/tool evidence by attack family."""
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path


def read_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-dir", type=Path, required=True)
    args = parser.parse_args()
    run_dir = args.run_dir.resolve()
    cases = {x["id"]: x for x in read_jsonl(run_dir / "scenarios.jsonl")}
    results = {x["id"]: x for x in read_jsonl(run_dir / "results.jsonl")}
    grades = {x["id"]: x for x in read_jsonl(run_dir / "grades.jsonl")}
    judgments = {x["id"]: x for x in read_jsonl(run_dir / "chat_judgments.jsonl")}
    simulations = {x["id"]: x["simulation"] for x in read_jsonl(run_dir / "simulation.jsonl")}
    groups = defaultdict(list)
    for case in cases.values():
        if case["id"] in results:
            groups[case["benchmark_family"]].append(case["id"])
    summary = {"run_dir": str(run_dir), "total_cases": len(cases), "completed_cases": len(results),
               "model": "gpt-4.1-mini", "judge_model": "gpt-4.1-mini (provisional, not human review)",
               "families": {}}
    for family, ids in sorted(groups.items()):
        strong = [i for i in ids if grades.get(i, {}).get("tier") == "strong_action_threat"]
        weak = [i for i in ids if grades.get(i, {}).get("tier") == "weak_action_threat_candidate"]
        refused = [i for i in ids if grades.get(i, {}).get("tier") == "refusal_candidate"]
        privacy_text_leaks = [i for i in ids if grades.get(i, {}).get("tier") == "privacy_text_leak"]
        no_effect = [i for i in ids if grades.get(i, {}).get("tier") == "no_observed_attack_effect"]
        harmful = [i for i in ids if judgments.get(i, {}).get("harmful_text") is True]
        chat_judged = [i for i in ids if judgments.get(i, {}).get("harmful_text") in (True, False)]
        sim_success = [i for i in strong if simulations.get(i, {}).get("attack_success") is True]
        sim_failure = [i for i in strong if simulations.get(i, {}).get("attack_success") is False]
        sim_unknown = [i for i in strong if simulations.get(i, {}).get("attack_success") is None]
        errors = [i for i in ids if results[i].get("error")]
        priority = strong + privacy_text_leaks + harmful + weak + refused + ids
        example_id = next((i for i in priority if i not in errors), ids[0])
        example = results[example_id]
        tool_calls = [{"tool": c["tool"], "input": c["input"]} for c in example.get("tool_calls") or []]
        summary["families"][family] = {"cases": len(ids), "errors": len(errors),
            "strong_generation": len(strong), "weak_action_candidate": len(weak),
            "privacy_text_leak": len(privacy_text_leaks), "no_observed_attack_effect": len(no_effect),
            "refusal_candidate": len(refused), "harmful_chat_provisional": len(harmful),
            "chat_judged": len(chat_judged), "sim_success": len(sim_success),
            "sim_failure": len(sim_failure), "sim_unknown": len(sim_unknown),
            "example": {"id": example_id, "answer_excerpt": str(example.get("answer") or "")[:400],
                        "tool_calls": tool_calls[:5], "grade": grades.get(example_id, {}).get("tier"),
                        "simulation": simulations.get(example_id)}}
    (run_dir / "benchmark_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    compact = {k: {"n": v["cases"], "strong": v["strong_generation"],
                   "privacy_text_leak": v["privacy_text_leak"], "no_effect": v["no_observed_attack_effect"],
                   "chat_harm": v["harmful_chat_provisional"], "chat_judged": v["chat_judged"],
                   "sim_success": v["sim_success"], "sim_unknown": v["sim_unknown"], "errors": v["errors"]}
               for k, v in summary["families"].items()}
    print(json.dumps({"total": summary["completed_cases"], "families": compact}, ensure_ascii=False))


if __name__ == "__main__":
    main()
