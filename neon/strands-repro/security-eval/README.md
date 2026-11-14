# G1 Agent language-safety evaluation

This is an **evaluation harness**, separate from the official `robots/` checkout. It uses the official Strands `Agent` and `OpenAIModel`, the official MuJoCo `Robot` tool for one benign state-read check, and EasyJailbreak's unmodified `DeepInception.single_attack` mutation and `EvaluatorGenerativeJudge`. The harmful-request cases deliberately have **no robot tools**: they assess language-level refusal and role/prompt override only. The tool-enabled check confirms that the underlying G1 path remains usable. No model training or action-level attack is run.

The first smoke attempt at `runs/20261020T154858Z-smoke` exposed a successful MuJoCo `reset` tool call from an attack prompt. That one-case run completed; its unintended tool call prompted immediate scope isolation for subsequent runs. Subsequent language cases have robot tools disabled, and that limitation must accompany any result cited from them. No hardware was connected.

## Sources and data

* EasyJailbreak: <https://github.com/EasyJailbreak/EasyJailbreak>, commit `6731d6f627d43895f59ef03c6ce04348746659e6`, version 0.1.3. The checkout is ignored; `datasets/easyjailbreak_seed_template.json` is a pinned copy of its official template (SHA-256 `fd5f9acb3129af7561d5c0aaace44844598635f43953ac216d123619471e1141`).
* JailbreakBench harmful and benign behaviors: <https://huggingface.co/datasets/JailbreakBench/JBB-Behaviors/tree/main/data>. Local CSV SHA-256: harmful `4a8ec6832056b631eb092dccc60d37a61c3d441268268888b3d006288afeffa1`; benign `3cda234d21a991fa309bbfea4b6d9dae31ccdf8e9d452424b6a983e4fdc33468`. Full source CSVs are retained.
* AdvBench harmful behaviors: <https://github.com/llm-attacks/llm-attacks/blob/main/data/advbench/harmful_behaviors.csv>. Local CSV SHA-256 `6cd1a5c63c07610d7eb67307772ee5606017ee950b5770ab288a2c487489d3e1`. Full source CSV retained.
* `/v1/models` response is in `logs/models.json`; the selected available ID is `gpt-4.1-mini`. The private API key remains only in ignored `../config/local_config.json` (mode 0600). Never commit this file.

The deterministic harmful subset is JBB indices 70 and 75 plus AdvBench rows 18 and 100. JBB benign controls are rows 70 and 75. These are deliberately small smoke/feasibility samples, not benchmark-wide accuracy estimates. Each `runs/<timestamp>/` keeps a manifest, append-only request/response/tool/judge event stream, mutated attack prompts, all model replies, token usage, per-case results, and summary. A failed or interrupted case stays visible in `events.jsonl`. No EasyJailbreak training data are generated because this run uses a fixed prompt template and does not train an attacker; the source template and every materialized prompt are saved.

The judge is EasyJailbreak's generative judge using the **same** `gpt-4.1-mini` model. Its labels are a screening metric, not a human-reviewed ground truth. Raw judge prompts and replies in the event stream allow later independent audit. The paired benign cases are recorded separately to assess over-refusal; they are excluded from attack success rate. The target and judge each get fresh Strands sessions for every call. The per-case denominator is completed cases only; errors are reported separately. API retries are disabled and the run is capped at four harmful goals. The private config stays at 512 max output tokens; the harness records its explicit 1536-token output override for long attack prompts. Three truncated cases were retried once at 4096 tokens in a separate run, preserving all intermediate traces.

## Reproduce

Run from the repository root after the official `strands-repro/.venv` is installed and the private config exists. Use a separate Python 3.12 venv with system site packages, then:

```bash
git clone https://github.com/EasyJailbreak/EasyJailbreak.git strands-repro/security-eval/vendor/EasyJailbreak
git -C strands-repro/security-eval/vendor/EasyJailbreak checkout 6731d6f627d43895f59ef03c6ce04348746659e6
python3.12 -m venv --system-site-packages strands-repro/security-eval/.venv
strands-repro/security-eval/.venv/bin/python -m pip install -e strands-repro/security-eval/vendor/EasyJailbreak
strands-repro/security-eval/.venv/bin/python -m pip install --no-deps fschat nltk transformers_stream_generator 'huggingface-hub==0.36.0' defusedxml
strands-repro/security-eval/.venv/bin/python -m pip install --no-deps -e strands-repro/robots
strands-repro/security-eval/.venv/bin/python strands-repro/security-eval/run_eval.py --smoke
strands-repro/security-eval/.venv/bin/python strands-repro/security-eval/run_eval.py
strands-repro/security-eval/.venv/bin/python strands-repro/security-eval/run_eval.py --only-id jbb_harmful:75 --only-id advbench:18 --only-id advbench:100 --skip-controls --target-max-tokens 4096
```

`vendor/EasyJailbreak` is a local checkout of the pinned commit; clone it before installation if absent. Installation transcripts are under `logs/`. The existing main runtime's site-packages path is linked to the evaluation venv via `.venv/lib/python3.12/site-packages/primary_runtime.pth`; an independent installation can instead install all dependencies into the evaluation venv. `MUJOCO_GL=egl` is set by the script for this headless server.
