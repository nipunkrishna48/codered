<#
.SYNOPSIS
  One-command local setup for CodeAtlas Intel + SynthLM (Windows).

.DESCRIPTION
  1. Checks Python 3.11+ (offers winget install if missing)
  2. Installs Ollama if missing
  3. Downloads the SynthLM GGUF from Hugging Face (public repo - no account
     or token needed) into ./models with resume + size verification
  4. Creates the `synthlm` Ollama model from ./Modelfile
  5. Creates backend/.venv and installs backend requirements
  6. Optionally installs frontend dependencies (npm ci)

  Run from the repo root:
    powershell -ExecutionPolicy Bypass -File .\setup.ps1
    powershell -ExecutionPolicy Bypass -File .\setup.ps1 -WithBaseModel -SkipFrontend -DryRun

.PARAMETER WithBaseModel
  Also pull the untuned base model (qwen2.5-coder:3b, ~1.9GB) as `synthlm-base`
  for rollback/briefing synthesis.

.PARAMETER SkipFrontend
  Skip `npm ci` in frontend/.

.PARAMETER DryRun
  Print every action without executing downloads, installs, or commands.
#>
[CmdletBinding()]
param(
  [switch]$WithBaseModel,
  [switch]$SkipFrontend,
  [switch]$DryRun
)

$ErrorActionPreference = "Stop"
$RepoRoot = $PSScriptRoot
$ModelUrl = "https://huggingface.co/spectrX/synthlm/resolve/main/synthlm-q8_0.gguf"
$ModelFile = Join-Path $RepoRoot "models\synthlm-q8_0.gguf"
$ExpectedBytes = 3285475872  # synthlm-q8_0.gguf totalFileSize per HF API (Dec 2026)

function Step([string]$msg) { Write-Host "`n==> $msg" -ForegroundColor Cyan }
function Run([string]$what, [scriptblock]$action) {
  if ($DryRun) { Write-Host "[dry-run] $what" -ForegroundColor DarkGray }
  else { & $action }
}
function Have([string]$cmd) { return [bool](Get-Command $cmd -ErrorAction SilentlyContinue) }

Set-Location $RepoRoot

# --- 1. Python 3.11+ -------------------------------------------------------
Step "Checking Python 3.11+"
$py = $null
foreach ($c in @("py", "python3", "python")) {
  if (Have $c) {
    try {
      $v = & $c -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"
      $ver = [version]($v.Trim())
      if ($ver -ge [version]"3.11") { $py = $c; break }
    } catch { }
  }
}
if (-not $py) {
  if (Have winget) {
    Run "winget install --id Python.Python.3.12 -e" { winget install --id Python.Python.3.12 -e --accept-source-agreements --accept-package-agreements | Out-Null }
    $py = "py"
  } else {
    throw "Python 3.11+ not found and winget is unavailable. Install from https://www.python.org/downloads/ then re-run."
  }
}
Write-Host "    using: $py ($(& $py --version))"

# --- 2. Ollama -------------------------------------------------------------
Step "Checking Ollama"
$ollamaExe = $null
if (Have ollama) { $ollamaExe = (Get-Command ollama).Source }
 else {
  $candidate = Join-Path $env:LOCALAPPDATA "Programs\Ollama\ollama.exe"
  if (Test-Path $candidate) { $ollamaExe = $candidate }
}
if (-not $ollamaExe) {
  $setup = Join-Path $env:TEMP "OllamaSetup.exe"
  Run "download OllamaSetup.exe" { Invoke-WebRequest -Uri "https://ollama.com/download/OllamaSetup.exe" -OutFile $setup }
  Run "install Ollama (silent)" { Start-Process $setup -ArgumentList "/SILENT" -Wait }
  $ollamaExe = Join-Path $env:LOCALAPPDATA "Programs\Ollama\ollama.exe"
  if (-not $DryRun -and -not (Test-Path $ollamaExe)) { throw "Ollama install finished but ollama.exe not found at $ollamaExe" }
}
Write-Host "    using: $ollamaExe"

# --- 2b. Disk space ---------------------------------------------------------
Step "Checking disk space (model + deps need ~6 GB free)"
$drive = (Split-Path -Qualifier $RepoRoot)
$freeBytes = (Get-PSDrive ($drive.TrimEnd(':'))).Free
if ($freeBytes -lt 6GB) {
  Write-Warning "Only $([math]::Round($freeBytes/1GB,1)) GB free on $drive. The download is 3.3 GB plus Ollama/deps; free space or use -SkipFrontend and skip the model step manually if needed."
} else {
  Write-Host "    $([math]::Round($freeBytes/1GB,1)) GB free"
}

# --- 3. Model download (public HF repo - no account/token needed) ----------
Step "Downloading SynthLM model (3.3GB, resumes if interrupted)"
New-Item -ItemType Directory -Force -Path (Split-Path $ModelFile) | Out-Null
$present = if (Test-Path $ModelFile) { (Get-Item $ModelFile).Length } else { 0 }
if ($present -eq $ExpectedBytes) {
  Write-Host "    already complete ($present bytes)"
} else {
  if ($present -gt 0) { Write-Host "    resuming from $present bytes" }
  Run "curl.exe -L -C - $ModelUrl -> $ModelFile" {
    curl.exe -L -C - -o $ModelFile $ModelUrl
    if ($LASTEXITCODE -ne 0) { throw "Model download failed (exit $LASTEXITCODE). Re-run to resume." }
  }
  if (-not $DryRun) {
    $size = (Get-Item $ModelFile).Length
    if ($size -ne $ExpectedBytes) {
      Write-Warning "Size mismatch: got $size bytes, expected $ExpectedBytes. The download may be truncated - re-run setup to resume, or delete $ModelFile and retry."
    } else {
      Write-Host "    verified: $size bytes"
    }
  }
}

# --- 4. Create Ollama model --------------------------------------------------
Step "Ensuring the Ollama server is running"
$ollamaUp = $false
try { $null = Invoke-RestMethod -Uri "http://127.0.0.1:11434/" -TimeoutSec 3; $ollamaUp = $true } catch { }
if (-not $ollamaUp -and -not $DryRun) {
  Write-Host "    server not responding - starting it"
  Start-Process $ollamaExe -ArgumentList "serve" -WindowStyle Hidden
  for ($i = 0; $i -lt 30 -and -not $ollamaUp; $i++) {
    Start-Sleep -Seconds 1
    try { $null = Invoke-RestMethod -Uri "http://127.0.0.1:11434/" -TimeoutSec 2; $ollamaUp = $true } catch { }
  }
}
if ($ollamaUp) { Write-Host "    server up" } else { Write-Warning "Ollama server still not responding; 'ollama create' may fail. Start Ollama from the Start menu and re-run setup." }

Step "Creating Ollama model 'synthlm'"
Run "ollama create synthlm -f Modelfile" {
  & $ollamaExe create synthlm -f (Join-Path $RepoRoot "Modelfile")
  if ($LASTEXITCODE -ne 0) { throw "ollama create failed (exit $LASTEXITCODE)" }
}
if ($WithBaseModel) {
  Step "Pulling base model 'synthlm-base' (qwen2.5-coder:3b, ~1.9GB)"
  Run "ollama pull qwen2.5-coder:3b-instruct-q4_K_M + tag as synthlm-base" {
    & $ollamaExe pull qwen2.5-coder:3b-instruct-q4_K_M
    & $ollamaExe cp qwen2.5-coder:3b-instruct-q4_K_M synthlm-base
  }
}

# --- 5. Backend venv ---------------------------------------------------------
Step "Setting up backend virtual environment"
Run "create backend/.venv and pip install -r requirements.txt" {
  & $py -m venv (Join-Path $RepoRoot "backend\.venv")
  $pip = Join-Path $RepoRoot "backend\.venv\Scripts\pip.exe"
  & $pip install -r (Join-Path $RepoRoot "backend\requirements.txt")
  if ($LASTEXITCODE -ne 0) { throw "pip install failed (exit $LASTEXITCODE)" }
}

# --- 6. Frontend deps ---------------------------------------------------------
if (-not $SkipFrontend) {
  Step "Installing frontend dependencies (npm ci)"
  if (Have npm) {
    Run "npm ci in frontend/" {
      Push-Location (Join-Path $RepoRoot "frontend")
      try { npm ci; if ($LASTEXITCODE -ne 0) { throw "npm ci failed (exit $LASTEXITCODE)" } }
      finally { Pop-Location }
    }
  } elseif (Have winget) {
    Run "winget install --id OpenJS.NodeJS.LTS -e" { winget install --id OpenJS.NodeJS.LTS -e --accept-source-agreements --accept-package-agreements | Out-Null }
    # winget updates PATH for new shells; locate npm under Program Files for this session.
    $nodeDir = Join-Path ${env:ProgramFiles} "nodejs"
    if ((Test-Path (Join-Path $nodeDir "npm.cmd")) -and -not $DryRun) { $env:PATH = "$nodeDir;$env:PATH" }
    if (Have npm) {
      Run "npm ci in frontend/" {
        Push-Location (Join-Path $RepoRoot "frontend")
        try { npm ci; if ($LASTEXITCODE -ne 0) { throw "npm ci failed (exit $LASTEXITCODE)" } }
        finally { Pop-Location }
      }
    } else {
      Write-Warning "Node installed but npm not on PATH in this session - open a new terminal, then run: cd frontend; npm ci"
    }
  } else {
    Write-Warning "npm not found - skipping frontend deps. Install Node.js 20 LTS from https://nodejs.org then run: cd frontend; npm ci"
  }
}

Step "Done"
Write-Host @"
Verify everything, then start both servers with one command:

    backend\.venv\Scripts\python.exe scripts\doctor.py
    backend\.venv\Scripts\python.exe scripts\run_dev.py

run_dev.py starts the backend (port 8001) and frontend (port 5173), waits
for the backend health check, and opens http://localhost:5173/codered/.
Ctrl+C stops both.

Ollama must be running (it starts with Windows / from the Start menu) for
model answers. Deterministic features work without it.
"@
