#!/usr/bin/env bash
set -euo pipefail

MODEL="${BRILLA_CODE_MODEL:-qwen2.5-coder:3b}"

if ! command -v ollama >/dev/null 2>&1; then
  echo "Ollama is not installed. Install it from https://ollama.com/download"
  exit 1
fi

if ! command -v aider >/dev/null 2>&1; then
  if ! command -v python3 >/dev/null 2>&1; then
    echo "Python 3.10+ is required. Install it from https://www.python.org/downloads/"
    exit 1
  fi
  python3 -m pip install --user aider-chat
  export PATH="$(python3 -m site --user-base)/bin:$PATH"
fi

if ! command -v aider >/dev/null 2>&1; then
  echo "Aider was installed but is not on PATH. Add your Python user bin directory to PATH and rerun."
  exit 1
fi

if ! curl --silent --fail http://127.0.0.1:11434/api/tags >/dev/null; then
  echo "Starting local Ollama server..."
  (ollama serve >/tmp/brilla-ollama.log 2>&1 &)
  for _ in $(seq 1 30); do
    if curl --silent --fail http://127.0.0.1:11434/api/tags >/dev/null; then break; fi
    sleep 1
  done
fi

if ! curl --silent --fail http://127.0.0.1:11434/api/tags >/dev/null; then
  echo "Ollama did not start on http://127.0.0.1:11434. See /tmp/brilla-ollama.log"
  exit 1
fi

echo "Checking local model: $MODEL"
ollama pull "$MODEL"
export OLLAMA_API_BASE="http://127.0.0.1:11434"

echo "Starting Brilla Free Coding Agent. Review all file changes before using them."
exec aider --model "ollama_chat/$MODEL" --no-auto-commits
