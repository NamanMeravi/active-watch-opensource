# Builds dist\aw-agent\aw-agent.exe (one folder: the agent and all five watchers).
#
# Needs PyInstaller in the agent environment (not installed by default):
#   ..\.venv-agent\Scripts\python -m pip install pyinstaller
# Run from the aw-agent folder:  powershell -ExecutionPolicy Bypass -File scripts\build-agent.ps1
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path (Split-Path -Parent $root) '.venv-agent\Scripts\python.exe'
if (-not (Test-Path $python)) { throw "Agent environment not found: $python" }

& $python -c "import PyInstaller" 2>$null
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller is not installed in .venv-agent (see the comment at the top).' }

$watchers = 'aw_watcher_afk', 'aw_watcher_input', 'aw_watcher_meeting', 'aw_watcher_rdp', 'aw_watcher_vpn'
$piArgs = @('-m', 'PyInstaller', '--noconfirm', '--clean', '--name', 'aw-agent', '--onedir',
          '--console', '--distpath', (Join-Path $root 'dist'), '--workpath', (Join-Path $root 'build'))
foreach ($w in $watchers) { $piArgs += @('--collect-submodules', $w) }
# comtypes generates interface modules at run time; pynput needs its win32 backend
$piArgs += @('--collect-submodules', 'comtypes', '--hidden-import', 'pynput.keyboard._win32',
           '--hidden-import', 'pynput.mouse._win32', '--collect-data', 'aw_core')
$piArgs += (Join-Path $root 'scripts\aw_agent_entry.py')

Push-Location $root
try { & $python @piArgs; if ($LASTEXITCODE -ne 0) { throw 'PyInstaller failed' } }
finally { Pop-Location }
Write-Host "Built $(Join-Path $root 'dist\aw-agent\aw-agent.exe')"
