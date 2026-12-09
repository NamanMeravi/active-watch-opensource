# Installs the agent for the current Windows user: no admin rights, no service,
# no registry writes. Copies the built agent to %LOCALAPPDATA%\Programs\aw-agent,
# registers this PC with the hub and starts the agent at every sign-in through a
# shortcut in the user's Startup folder.
#
#   powershell -ExecutionPolicy Bypass -File install-agent.ps1 -Server http://192.168.1.10:5600
#   powershell -ExecutionPolicy Bypass -File install-agent.ps1 -Uninstall
param(
    [string]$Server,
    [string]$Source = (Join-Path (Split-Path -Parent $PSScriptRoot) 'dist\aw-agent'),
    [switch]$Uninstall
)
$ErrorActionPreference = 'Stop'
$target = Join-Path $env:LOCALAPPDATA 'Programs\aw-agent'
$exe = Join-Path $target 'aw-agent.exe'
$startup = [Environment]::GetFolderPath('Startup')
$shortcut = Join-Path $startup 'ActivityWatch agent.lnk'

function Stop-Agent {
    Get-Process -Name 'aw-agent' -ErrorAction SilentlyContinue |
        Where-Object { $_.Path -eq $exe } | Stop-Process -Force -Confirm:$false
}

if ($Uninstall) {
    Stop-Agent
    if (Test-Path $exe) { & $exe unregister | Out-Null }
    Remove-Item $shortcut -ErrorAction SilentlyContinue
    Remove-Item $target -Recurse -Force -ErrorAction SilentlyContinue
    Write-Host 'Agent removed.'
    return
}

if (-not $Server) { throw 'Pass -Server http://<hub address>:<port>' }
if (-not (Test-Path (Join-Path $Source 'aw-agent.exe'))) {
    throw "No built agent in $Source (run scripts\build-agent.ps1 first)."
}

Stop-Agent
New-Item -ItemType Directory -Force $target | Out-Null
Copy-Item (Join-Path $Source '*') $target -Recurse -Force

# Register now so problems show up during installation, not silently later
& $exe register --server $Server
if ($LASTEXITCODE -ne 0) {
    throw 'Registration failed: ask the admin to add this employee with this PC''s IP address.'
}

$shell = New-Object -ComObject WScript.Shell
$lnk = $shell.CreateShortcut($shortcut)
$lnk.TargetPath = $exe
$lnk.Arguments = 'run'
$lnk.WorkingDirectory = $target
$lnk.WindowStyle = 7   # minimized; the agent then hides its console
$lnk.Save()

Start-Process -FilePath $exe -ArgumentList 'run' -WorkingDirectory $target -WindowStyle Hidden
Write-Host "Agent installed in $target and started; it starts again at every sign-in."
