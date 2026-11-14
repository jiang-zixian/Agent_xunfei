#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
export LD_LIBRARY_PATH="$ROOT/env_fresh/native/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export XDG_STATE_HOME="${GO2_STATE_HOME:-$ROOT/artifacts/dimos_state}"
export MUJOCO_GL=egl
export LD_PRELOAD="/usr/lib/x86_64-linux-gnu/libstdc++.so.6${LD_PRELOAD:+:$LD_PRELOAD}"
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 MKL_NUM_THREADS=2
export NO_PROXY=127.0.0.1,localhost no_proxy=127.0.0.1,localhost
export OPENAI_BASE_URL="http://127.0.0.1:${GO2_MODEL_PROXY_PORT:-18765}/v1"
export OPENAI_API_KEY=local-proxy-placeholder
cd "$ROOT"
exec "$ROOT/env_fresh/.venv/bin/dimos" "$@"
