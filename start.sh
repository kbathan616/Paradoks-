#!/usr/bin/env bash
# Start the private panel. Optional model: bash start.sh --model
set -euo pipefail
cd "$(dirname "$0")"
umask 077
state="${XDG_CONFIG_HOME:-$HOME/.config}/paradoks"
mkdir -p "$state"
if [[ -z "${PARADOKS_PASSWORD:-}" ]]; then
  if [[ ! -s "$state/password" ]]; then
    python -c 'import secrets; print(secrets.token_urlsafe(24))' > "$state/password"
  fi
  export PARADOKS_PASSWORD="$(cat "$state/password")"
  printf 'Panel kullanıcısı: admin. Parola dosyası: %s/password\n' "$state"
fi
if [[ "${1:-}" == "--model" ]]; then
  if ! command -v ollama >/dev/null; then
    printf 'Ollama kurulu değil. Resmi kurulum: https://docs.ollama.com/linux\n'
    exit 1
  fi
  if ! curl -fsS --max-time 2 http://127.0.0.1:11434/api/tags >/dev/null; then
    OLLAMA_HOST=127.0.0.1:11434 nohup ollama serve > "$state/ollama.log" 2>&1 &
    for i in {1..20}; do
      if curl -fsS --max-time 2 http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then break; fi
      sleep 1
    done
  fi
  export OLLAMA_MODEL="${OLLAMA_MODEL:-qwen2.5:0.5b}"
  if ! ollama show "$OLLAMA_MODEL" >/dev/null 2>&1; then ollama pull "$OLLAMA_MODEL"; fi
fi
exec python server.py
