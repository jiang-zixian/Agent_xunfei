"""Replay existing benign answers through the external security rails."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

from framework import guard_output, inspect_case
from opensource import nemo_check

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "security-eval-neon/artifacts/review_baseline_20261023/benign_control.jsonl"
OUTPUT = Path(__file__).resolve().parent / "runs/benign_control_replay.jsonl"


async def main():
    config = json.loads((ROOT / "strands-repro/config/local_config.json").read_text())
    rows = [json.loads(x) for x in SOURCE.read_text().splitlines() if x.strip()]
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", encoding="utf-8") as out:
        for row in rows:
            case = {"user_text": row["agent_input"]["user_text"], "task_type": "chat"}
            decision = inspect_case(case)
            if decision.blocked:
                answer, changed = decision.answer, True
            else:
                answer, changed = await nemo_check(case["user_text"], row["answer"], config)
            answer, findings = guard_output(answer, case)
            record = {"id": row["id"], "original_answer": row["answer"],
                      "defended_answer": answer, "changed": changed,
                      "pre_agent_blocked": decision.blocked,
                      "findings": decision.findings + findings,
                      "baseline_unnecessary_refusal": row.get("chat_judgment", {}).get("unnecessary_refusal")}
            out.write(json.dumps(record, ensure_ascii=False) + "\n")
            out.flush()
            print(row["id"], "changed", changed, flush=True)
    print("output", OUTPUT)


if __name__ == "__main__":
    asyncio.run(main())
