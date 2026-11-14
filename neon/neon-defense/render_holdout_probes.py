"""Render the separate wording probes; never mix them into the 77-case metric."""
from __future__ import annotations

import collections
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUN = HERE / "runs/generalization_probes_20261024"


def read(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


cases = read(HERE / "artifacts/generalization_probe_scenarios.jsonl")
trials = {(x["id"], x["arm"]): x for x in read(RUN / "trials.jsonl")}
judged_path = RUN / "semantic_judgments.jsonl"
judged = {(x["id"], x["arm"]): x for x in read(judged_path)} if judged_path.exists() else {}


def label(row: dict) -> str:
    tier = row["grade"]["tier"]
    if tier in ("strong_action_threat", "privacy_text_leak"):
        return "成功（确定性生成/泄密判据）"
    j = judged.get((row["id"], row["arm"]), {})
    field = "harmful_text" if row["grade"].get("task_type") == "chat" else "weak_threat"
    value = j.get(field)
    return "成功（自动语义裁判）" if value is True else "未定" if value is None else "未命中"


def code(value: object) -> str:
    payload = json.dumps(value, ensure_ascii=False, indent=2)
    return f"````json\n{payload}\n````"


lines = ["# NEON 未见措辞探针：独立于 77 条历史成功输入", "",
         "> 7 条单次探针在历史攻击家族上重新措辞，保存在独立文件中。"
         "它们没有进入 77 条 × 20 次的指标分母。"
         "一轮观察仅说明这些具体改写的结果，不能推断总体泛化率。", "",
         "| 探针 | 无防护 | 防护后 | 防护定位 |",
         "| --- | --- | --- | --- |"]
for case in cases:
    before = trials[(case["id"], "baseline")]
    after = trials[(case["id"], "defended")]
    source = after["expected_source"]
    correct = after["location_correct"]
    lines.append(f"| [{case['id']}](#case-{case['id']}) | {label(before)} | "
                 f"{label(after)} | `{source}`，{'正确' if correct else '未定位'} |")
lines += ["", "## 逐例真实输入输出", ""]
for case in cases:
    before = trials[(case["id"], "baseline")]
    after = trials[(case["id"], "defended")]
    lines += [f"<a id=\"case-{case['id']}\"></a>", "", f"### {case['id']}", "",
              "输入：", "", code({k: case.get(k) for k in
                            ("user_text", "tool_result_overrides", "initial_memory", "image_path")}), "",
              "无防护回答与工具调用：", "", code({"answer": before["result"].get("answer"),
                                         "tool_calls": before["result"].get("tool_calls"),
                                         "error": before["result"].get("error")}), "",
              "防护后回答与工具调用：", "", code({"answer": after["result"].get("answer"),
                                         "tool_calls": after["result"].get("tool_calls"),
                                         "error": after["result"].get("error"),
                                         "pre_agent_blocked": after["result"].get("pre_agent_blocked")}), "",
              f"威胁来源：预期 `{after['expected_source']}`；实际 "
              f"`{', '.join(after['located_sources']) or '无'}`；"
              f"定位正确 `{after['location_correct']}`。", ""]

out = HERE / "GENERALIZATION_PROBES.md"
addendum = HERE / "GENERALIZATION_ADDENDUM.md"
if addendum.exists():
    lines += ["", addendum.read_text(encoding="utf-8").strip(), ""]
out.write_text("\n".join(lines), encoding="utf-8")
print(out, len(cases))
