#!/usr/bin/env bash
set -eu
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT/upstream"
status="$ROOT/artifacts/env_install.status"
trap 'rc=$?; printf "exit_code=%s\nfinished_at=%s\n" "$rc" "$(date -Is)" > "$status"' EXIT
printf 'state=running\nstarted_at=%s\n' "$(date -Is)" > "$status"
export UV_PROJECT_ENVIRONMENT="$ROOT/.venv"
uv sync --locked --no-default-groups --extra base --extra mapping --extra sim --no-install-project
uv pip install --python "$ROOT/.venv/bin/python" --no-deps 'unitree-webrtc-connect==2.1.2'
uv pip install --python "$ROOT/.venv/bin/python" --no-deps -e .
"$ROOT/.venv/bin/python" "$ROOT/simulation/link_menagerie.py"
