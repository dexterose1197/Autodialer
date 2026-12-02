#!/usr/bin/env bash
set -euo pipefail
umask 077

if [[ ${CODESPACES:-} != true || ! ${CODESPACE_NAME:-} =~ ^[a-z0-9][a-z0-9-]*$ ||
      ${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN:-} != app.github.dev ]]; then
  echo "AutoDialer pilot startup requires a GitHub Codespace." >&2
  exit 1
fi

cd "$(dirname "$0")/.."
project_dir=$PWD
state_dir="$project_dir/.codespaces-pilot"
model_dir="$state_dir/whisper-tiny.en"
python="$state_dir/venv/bin/python"
lockfile="$project_dir/deploy/ec2/requirements-linux-x64.txt"
checksums="$project_dir/packaging/model-SHA256SUMS.txt"
host="$CODESPACE_NAME-8765.$GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN"

mkdir -p "$state_dir"
exec 9>"$state_dir/start.lock"
flock 9

pilot_ready() {
  curl --fail --silent --max-time 2 -H "Host: $host" http://127.0.0.1:8765/api/status |
    python3 -c 'import json, sys
status = json.load(sys.stdin)
sys.exit(not (status.get("pilot") and status.get("engine") == "Faster Whisper"))' 2>/dev/null
}

if ! pilot_ready; then
  lock_hash=$(sha256sum "$lockfile" "$project_dir/pyproject.toml")
  if [[ ! -x "$python" || ! -f "$state_dir/dependencies" ||
        $(<"$state_dir/dependencies") != "$lock_hash" ]]; then
    python3 -m venv "$state_dir/venv"
    "$python" -m pip install --disable-pip-version-check --only-binary=:all: \
      --require-hashes --no-deps -r "$lockfile"
    "$python" -m pip install --disable-pip-version-check --no-deps -e "$project_dir"
    "$python" -m pip check
    printf '%s\n' "$lock_hash" > "$state_dir/dependencies"
  fi

  if ! (cd "$model_dir" && sha256sum --status -c "$checksums") 2>/dev/null; then
    HF_HUB_DISABLE_XET=1 "$python" packaging/fetch_model.py "$model_dir"
    (cd "$model_dir" && sha256sum -c "$checksums")
  fi

  HF_HUB_OFFLINE=1 nohup "$python" -m autodialer.launcher --no-browser \
    --pilot-host "$host" --model-dir "$model_dir" --data-dir "$state_dir/data" \
    >"$state_dir/server.log" 2>&1 </dev/null 9>&- &
  server_pid=$!
  for attempt in {1..30}; do
    if pilot_ready; then
      break
    fi
    if ! kill -0 "$server_pid" 2>/dev/null; then
      break
    fi
    sleep 1
  done
  if ! pilot_ready; then
    tail -30 "$state_dir/server.log" >&2
    exit 1
  fi
fi

echo "AutoDialer is ready on the private forwarded port https://$host/"
