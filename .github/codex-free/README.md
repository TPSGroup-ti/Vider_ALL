# Brilla Free Local Coding Agent

This is the no-API-key alternative to the paid Codex GitHub Action. It runs an open model locally with Ollama and uses Aider as the coding-agent interface.

## Cost and requirements

- No OpenAI API key, paid inference API, or per-token charge.
- Model inference runs on the computer where Ollama is installed. Model downloads use disk space and internet bandwidth; CPU/GPU, electricity, and hardware are not free.
- Default model: `qwen2.5-coder:3b` (a small model; quality and speed are lower than larger hosted coding models).
- A practical starting point is 8 GB system RAM; 16 GB or more is preferable. GPU acceleration helps but is not required. Larger models need more memory.
- This does not provide free cloud compute or make a local PC reachable from the internet.

## Install once

1. Install Ollama: https://ollama.com/download
2. Install Python 3.10+ if it is not already installed: https://www.python.org/downloads/
3. Install Aider: `python -m pip install --user aider-chat`
4. Open a new terminal after installation so the `aider` command is on PATH.

## Run on Windows

From the repository root, open PowerShell and run:

```powershell
.\scripts\brilla-codex-free.ps1
```

## Run on macOS / Linux

From the repository root, run:

```bash
bash scripts/brilla-codex-free.sh
```

The launcher checks Ollama, downloads the default model if missing, and opens Aider in the current repository. To choose another Ollama model, set `BRILLA_CODE_MODEL` before launching.

## Safety

- Start on a development branch and make a backup or clean Git commit first.
- Aider can edit files in the current working directory. Review every diff and run tests before merging.
- The launcher disables Aider's automatic commits. It does not push, merge, or deploy.
- Do not expose Ollama's local port (11434) to the public internet without a properly secured gateway.
- Do not paste production secrets into prompts.

## Official references

- Ollama install and local model runtime: https://ollama.com/download
- Aider's Ollama integration: https://aider.chat/docs/llms/ollama.html
