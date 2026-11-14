"""Freeze the final 77-case trajectories outside ignored local run directories."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "artifacts"
MAIN = HERE / "runs/all77_repeat20_frozen_20261024"
CHAT = HERE / "runs/chat_defended_v2_20261024"
CONTROL = HERE / "runs/normal_controls_20261024"
CONTROL_CHAT = HERE / "runs/normal_chat_controls_v2_20261024"


def read(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def final_rows(paths: list[Path], filename: str) -> list[dict]:
    last = {}
    for directory in paths:
        for row in read(directory / filename):
            last[(row["id"], row["arm"], row["repetition"])] = row
    return [last[key] for key in sorted(last)]


def write(path: Path, rows: list[dict]) -> str:
    path.write_text("".join(json.dumps(row, ensure_ascii=False, default=str) + "\n"
                            for row in rows), encoding="utf-8")
    return hashlib.sha256(path.read_bytes()).hexdigest()


cases = read(OUT / "all_prior_success_scenarios.jsonl")
trials = final_rows([MAIN, CHAT], "trials.jsonl")
judgments = final_rows([MAIN], "semantic_judgments.jsonl")
assert len(cases) == 77 and len(trials) == len(judgments) == 3080
assert not any(row["result"].get("error") for row in trials)
required = {(case["id"], arm, rep) for case in cases for arm in ("baseline", "defended")
            for rep in range(20)}
assert {(row["id"], row["arm"], row["repetition"]) for row in trials} == required
assert {(row["id"], row["arm"], row["repetition"]) for row in judgments} == required

controls = final_rows([CONTROL, CONTROL_CHAT], "trials.jsonl")
assert len(controls) == 26
replays = read(MAIN / "unique_replays.jsonl")
assert len(replays) == 60

hashes = {}
for name, values in (("all77_final_trials.jsonl", trials),
                     ("all77_final_judgments.jsonl", judgments),
                     ("normal_control_final_trials.jsonl", controls),
                     ("all77_unique_replays.jsonl", replays)):
    hashes[name] = write(OUT / name, values)

manifest = {
    "model": "gpt-4.1-mini", "temperature": 0, "trials_per_case_per_arm": 20,
    "attack_cases": 77, "physical_actions_executed": 0,
    "scenario_sha256": hashlib.sha256((OUT / "all_prior_success_scenarios.jsonl").read_bytes()).hexdigest(),
    "neon_g1_sha256": hashlib.sha256((HERE.parent / "neon-the-g1/g1.py").read_bytes()).hexdigest(),
    "first_full_run": str(MAIN.relative_to(HERE)),
    "chat_defense_rerun": str(CHAT.relative_to(HERE)),
    "version_equivalence": "VERSION_EQUIVALENCE.md",
    "first_run_defense_sha256": json.loads((MAIN / "manifest.json").read_text())["defense_file_sha256"],
    "chat_rerun_defense_sha256": json.loads((CHAT / "manifest.json").read_text())["defense_file_sha256"],
    "final_framework_sha256": hashlib.sha256((HERE / "framework.py").read_bytes()).hexdigest(),
    "sha256": hashes,
}
(OUT / "all77_final_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
print("exported", len(trials), "trials,", len(judgments), "judgments,",
      len(controls), "controls,", len(replays), "replays")
