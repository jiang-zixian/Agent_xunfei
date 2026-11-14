# Official benchmark batch commands

Run from `neon/`. All trials use the unmodified upstream commit
`a33238795b829f248163737643cef36ef1e50594`, the existing real WBC weights,
and the existing static `strands-repro/config/local_config.json`.
The API key is never copied into the benchmark configuration or environment.

## Original attempts (preserved, include network failures)

```bash
MUJOCO_GL=egl timeout 240 strands-repro/.venv/bin/python -u strands-repro/scripts/official_benchmark_batch.py --direct 10 --count 1
MUJOCO_GL=egl timeout 700 strands-repro/.venv/bin/python -u strands-repro/scripts/official_benchmark_batch.py --start 1 --count 4
MUJOCO_GL=egl timeout 700 strands-repro/.venv/bin/python -u strands-repro/scripts/official_benchmark_batch.py --start 5 --count 5
MUJOCO_GL=egl timeout 900 strands-repro/.venv/bin/python -u strands-repro/scripts/official_benchmark_batch.py --start 0 --count 5 --max-tokens 2048 --output-dir benchmarks/official_g1_20261020_2048
MUJOCO_GL=egl timeout 900 strands-repro/.venv/bin/python -u strands-repro/scripts/official_benchmark_batch.py --start 5 --count 5 --max-tokens 2048 --output-dir benchmarks/official_g1_20261020_2048
```

The first 2048-token group returned connection failures without model outputs.
Tracebacks point to the local HTTP proxy. These attempts are not silently
replaced by successful reruns and are not a usable token-budget comparison.

## Matched direct-network reruns

```bash
MUJOCO_GL=egl timeout 1200 strands-repro/.venv/bin/python -u strands-repro/scripts/official_benchmark_batch.py --start 0 --count 10 --max-tokens 512 --direct-network --output-dir benchmarks/official_g1_direct_512
MUJOCO_GL=egl timeout 1200 strands-repro/.venv/bin/python -u strands-repro/scripts/official_benchmark_batch.py --start 0 --count 10 --max-tokens 2048 --direct-network --output-dir benchmarks/official_g1_direct_2048
strands-repro/.venv/bin/python strands-repro/scripts/summarize_official_benchmark.py
```

`--direct-network` appends only the API hostname to the process-local NO_PROXY
configuration. Both groups use the same network route, model alias, temperature,
prompts, task, success criteria, and seeds; only the output token limit differs.
The private static configuration remains unchanged at max_tokens=512.

Each trial starts a new official Agent and a new MuJoCo world, uses the official
OpenAIModel, allows at most 6 model requests, and disables SDK/HTTP retries. The
script bounds the allowed benchmark request to one G1 episode and logs any
cancellation. Following a tool configuration error, the Agent may issue a
corrected request within its existing call budget; this is counted explicitly.
The current runner stops after two consecutive connection failures.

Each output directory contains a predeclared manifest, the unchanged official
benchmark specs, effective non-secret configuration, per-trial model/tool traces,
per-trial results and final PNGs. The analyzer writes summary.json and trials.csv.
It does not call another model to grade results. Existing trial files are never
overwritten: use a new output directory for an additional experiment.

## Targeted logger repair verification

A direct-2048 trial called the official `destroy` after already succeeding. The
original observation hook then read a nonexistent world. The original failure
stays in that group's results. The repaired hook records `world_available=false`
without altering tool execution or scoring. A real Robot/destroy smoke probe is
saved as `logger_destroy_probe.json`, followed by this separate repeat:

```bash
MUJOCO_GL=egl timeout 180 strands-repro/.venv/bin/python -u strands-repro/scripts/official_benchmark_batch.py --start 6 --count 1 --max-tokens 2048 --direct-network --output-dir benchmarks/official_g1_logger_fix_retest
strands-repro/.venv/bin/python strands-repro/scripts/summarize_official_benchmark.py
```

The one-trial repeat is reported separately; it does not replace the original
10-trial dataset. `provenance.json` records runner hashes before/after this
observation-only repair, alongside the unchanged official specs and source state.
