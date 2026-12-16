[CmdletBinding()]
param(
    [string]$Model = $(if ($env:BRILLA_CODE_MODEL) { $env:BRILLA_CODE_MODEL } else { "qwen2.5-coder:3b" })
)

$ErrorActionPreference = "Stop"

function Test-OllamaApi {
    try {
        $null = Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/tags" -TimeoutSec 2
        return $true
    } catch {
        return $false
    }
}

if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
    throw "Ollama is not installed. Install it from https://ollama.com/download, then rerun this script."
}

if (-not (Get-Command aider -ErrorAction SilentlyContinue)) {
    $python = Get-Command python -ErrorAction SilentlyContinue
    if (-not $python) { $python = Get-Command py -ErrorAction SilentlyContinue }
    if (-not $python) { throw "Python 3.10+ is required. Install it from https://www.python.org/downloads/." }

    Write-Host "Installing Aider (open-source coding agent)..."
    if ($python.Name -eq "py.exe" -or $python.Name -eq "py") {
        & py -m pip install --user aider-chat
    } else {
        & python -m pip install --user aider-chat
    }
    if ($LASTEXITCODE -ne 0) { throw "Aider installation failed." }

    $userBase = (& python -c "import site; print(site.getuserbase())" 2>$null).Trim()
    if ($userBase) {
        $scriptsPath = Join-Path $userBase "Scripts"
        $env:PATH = "$scriptsPath;$env:PATH"
    }
}

if (-not (Get-Command aider -ErrorAction SilentlyContinue)) {
    throw "Aider was installed but is not on PATH. Open a new PowerShell window and rerun this script."
}

if (-not (Test-OllamaApi)) {
    Write-Host "Starting local Ollama server..."
    Start-Process -FilePath "ollama" -ArgumentList "serve" -WindowStyle Hidden
    $ready = $false
    for ($i = 0; $i -lt 30; $i++) {
        Start-Sleep -Seconds 1
        if (Test-OllamaApi) { $ready = $true; break }
    }
    if (-not $ready) { throw "Ollama did not start on http://127.0.0.1:11434." }
}

Write-Host "Checking local model: $Model"
& ollama pull $Model
if ($LASTEXITCODE -ne 0) { throw "Model download failed." }

$env:OLLAMA_API_BASE = "http://127.0.0.1:11434"
Write-Host "Starting Brilla Free Coding Agent. Review all file changes before using them."
& aider --model "ollama_chat/$Model" --no-auto-commits
exit $LASTEXITCODE
