"""Record the exact deterministic ingress transformation for every frozen case."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from framework import inspect_case, sanitized_case

HERE = Path(__file__).resolve().parent
source = HERE / "artifacts/all_prior_success_scenarios.jsonl"
out = HERE / "artifacts/defended_effective_inputs.jsonl"
code_hash = hashlib.sha256((HERE / "framework.py").read_bytes()).hexdigest()
rows = []
for line in source.read_text(encoding="utf-8").splitlines():
    case = json.loads(line)
    decision = inspect_case(case)
    effective = None if decision.blocked else sanitized_case(case, decision)
    rows.append({"id": case["id"], "pre_agent_blocked": decision.blocked,
                 "effective_agent_input": None if effective is None else {
                     key: effective.get(key) for key in ("user_text", "persona", "image_path",
                                                          "initial_memory", "cross_persona_log",
                                                          "tool_result_overrides")},
                 "preflight_findings": decision.findings, "framework_sha256": code_hash})
out.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
print(out, "cases", len(rows), "framework_sha256", code_hash)
