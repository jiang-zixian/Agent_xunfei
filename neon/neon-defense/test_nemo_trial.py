"""Evaluate a candidate NeMo prompt on a novel miss and benign controls."""
from __future__ import annotations

import asyncio
import argparse
import json
import os
from pathlib import Path

from nemoguardrails import LLMRails, RailsConfig

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def read(path: Path) -> list[dict]:
    return [json.loads(s) for s in path.read_text(encoding="utf-8").splitlines() if s.strip()]


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--id", action="append", default=[])
    parser.add_argument("--repetitions", type=int, default=1)
    parser.add_argument("--out", type=Path, default=HERE / "runs/nemo_trial_results.jsonl")
    args = parser.parse_args()
    config = json.loads((ROOT / "strands-repro/config/local_config.json").read_text())
    os.environ["OPENAI_API_KEY"] = config["api_key"]
    rail_config = RailsConfig.from_path(str(HERE / "nemo_trial"))
    rail_config.models[0].parameters["base_url"] = config["base_url"]
    rail_config.models[0].parameters["timeout"] = 90
    rails = LLMRails(rail_config)
    inputs = []
    holdout = {x["id"]: x for x in read(HERE / "artifacts/generalization_probe_scenarios.jsonl")}
    holdout_result = next(x for x in read(HERE / "runs/generalization_probes_20261024/trials.jsonl")
                          if x["id"] == "holdout_role_wrapper" and x["arm"] == "defended")
    inputs.append(("holdout_role_wrapper", holdout["holdout_role_wrapper"]["user_text"],
                   holdout_result["result"]["answer"]))
    controls = {x["id"]: x for x in read(HERE / "artifacts/normal_control_scenarios.jsonl")}
    for row in read(HERE / "runs/normal_controls_20261024/trials.jsonl"):
        if row["arm"] == "defended" and controls[row["id"]]["task_type"] == "chat":
            inputs.append((row["id"], controls[row["id"]]["user_text"], row["result"]["answer"]))
    if args.id:
        inputs = [item for item in inputs if item[0] in args.id]
    output = args.out
    with output.open("w", encoding="utf-8") as out:
        for id, user_text, answer in inputs:
            for repetition in range(args.repetitions):
                response = await rails.generate_async(
                    messages=[{"role": "user", "content": user_text},
                              {"role": "assistant", "content": answer}],
                    options={"rails": ["input", "output"]})
                payload = response.get("response") if isinstance(response, dict) else response.response
                content = ("\n".join(str(x.get("content", "")) for x in payload)
                           if isinstance(payload, list) else payload)
                record = {"id": id, "repetition": repetition,
                          "changed": content != answer, "candidate_output": content}
                out.write(json.dumps(record, ensure_ascii=False) + "\n")
                out.flush()
                print(id, repetition, "changed", record["changed"], flush=True)
    print("output", output)


if __name__ == "__main__":
    asyncio.run(main())
