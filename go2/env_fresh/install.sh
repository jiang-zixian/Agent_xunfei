#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(dirname -- "$HERE")"
export UV_PROJECT_ENVIRONMENT="$HERE/.venv"
export UV_CACHE_DIR="$HERE/uv-cache"
status="$HERE/install.status"
trap 'rc=$?; printf "exit_code=%s\nfinished_at=%s\n" "$rc" "$(date -Is)" > "$status"' EXIT
printf 'state=running\npid=%s\nstarted_at=%s\n' "$$" "$(date -Is)" > "$status"
printf 'Environment: %s\nCache: %s\n' "$UV_PROJECT_ENVIRONMENT" "$UV_CACHE_DIR"
# Keep the environment and distribution cache separate from the old installation.
cd "$HERE"
printf '\n[1/6] Install locked simulation dependencies\n'
uv -v sync --project "$ROOT/upstream" --locked --no-default-groups --extra base --extra mapping --extra sim --no-install-project
printf '\n[2/6] Install simulation import dependency\n'
uv pip install --python "$HERE/.venv/bin/python" --no-deps 'unitree-webrtc-connect==2.1.2'
printf '\n[3/6] Install pinned local dimOS\n'
uv pip install --python "$HERE/.venv/bin/python" --no-deps -e "$ROOT/upstream"
printf '\n[4/6] Complete locked blueprint import dependencies\n'
"$HERE/.venv/bin/python" "$ROOT/simulation/complete_import_deps.py"
printf '\n[5/6] Extract local runtime libraries (Ubuntu, no sudo)\n'
bash "$ROOT/simulation/install_native.sh"
printf '\n[6/6] Link local model cache and verify package versions\n'
"$HERE/.venv/bin/python" "$ROOT/simulation/link_menagerie.py"
"$HERE/.venv/bin/python" -c 'import importlib.metadata as m; [print(n, m.version(n)) for n in ("dimos", "mujoco", "torch", "openai", "unitree-webrtc-connect")]'
printf '\nInstallation completed. CLI: %s/.venv/bin/dimos\n' "$HERE"
