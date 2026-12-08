<#
  Agent Office launcher: what the desktop icon runs. Starts the server from this folder if it is not running, restarts it
  when server.js or config.json changed since it started (so edits in a git clone show up on the next click), then opens
  the office in its own app window.

    powershell -ExecutionPolicy Bypass -File open.ps1             start or restart the server, open the window
    powershell -ExecutionPolicy Bypass -File open.ps1 -Shortcut   put an "Agent Office" icon on the desktop that runs this file

  dashboard.html and assets/ are re-read by the server when they change, so only server-side files need a restart.
  Messages are ASCII English because Windows PowerShell 5.1 misreads UTF-8 files without a BOM.
#>
param([switch]$Shortcut)
$ErrorActionPreference = 'Stop'
$Dir = $PSScriptRoot
$ServerJs = Join-Path $Dir 'server.js'
$AoHome = if ($env:AGENT_OFFICE_HOME) { $env:AGENT_OFFICE_HOME } else { Join-Path $env:USERPROFILE '.agent-office' }
$Config = Join-Path $AoHome 'config.json'
$Lnk = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Agent Office.lnk'

# The icon runs hidden, so problems are shown in a message box instead of a console.
function Show-Error($msg) {
  (New-Object -ComObject WScript.Shell).Popup($msg, 0, 'Agent Office', 16) | Out-Null
  exit 1
}

if ($Shortcut) {
  $s = (New-Object -ComObject WScript.Shell).CreateShortcut($Lnk)
  $s.TargetPath = Join-Path $env:WINDIR 'System32\WindowsPowerShell\v1.0\powershell.exe'
  $s.Arguments = '-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File "' + $PSCommandPath + '"'
  $s.WorkingDirectory = $Dir
  $s.IconLocation = (Join-Path $Dir 'assets\app\icon.ico') + ',0'
  $s.WindowStyle = 7
  $s.Description = 'Open Agent Office (starts the local server if needed)'
  $s.Save()
  Write-Host "  desktop icon: $Lnk -> $PSCommandPath"
  return
}

$port = 4317
try { $p = (Get-Content $Config -Raw | ConvertFrom-Json).port; if ($p) { $port = [int]$p } } catch { }
$url = "http://localhost:$port"

# The icon runs without a PowerShell profile, so node may be off PATH here (fnm, nvm, shims): prefer the node.exe that
# install.ps1 recorded, then PATH.
$node = $null
$nodePath = Join-Path $AoHome 'node.path'
if (Test-Path $nodePath) { $node = (Get-Content $nodePath -ErrorAction SilentlyContinue | Select-Object -First 1) }
if (-not $node -or -not (Test-Path $node)) { $node = (Get-Command node -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1).Source }
if (-not $node) { Show-Error 'Node.js 18 or newer is required. Install it from https://nodejs.org (LTS), then run the install command again.' }

$listener = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
if ($listener) {
  $proc = Get-CimInstance Win32_Process -Filter "ProcessId=$($listener.OwningProcess)"
  $cmd = [string]$proc.CommandLine
  if ($proc.Name -ne 'node.exe' -or $cmd -notmatch 'server\.js') {
    Show-Error "Port $port is used by another program ($($proc.Name)). Close it, or set ""port"" in $Config."
  }
  $ours = $cmd -match [regex]::Escape($ServerJs)
  $changed = @($ServerJs, $Config) | Where-Object { Test-Path $_ } | ForEach-Object { (Get-Item $_).LastWriteTime } |
    Where-Object { $_ -gt $proc.CreationDate }
  # Another copy (installed app vs git clone, or one started without its full path) or older code: replace it with this one.
  if (-not $ours -or $changed) {
    Stop-Process -Id $proc.ProcessId -Force
    $deadline = (Get-Date).AddSeconds(5)
    while ((Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) -and (Get-Date) -lt $deadline) { Start-Sleep -Milliseconds 200 }
    $listener = $null
  }
}

if (-not $listener) {
  # The full path of server.js stays in the command line so install.ps1 and this script can tell which copy is running.
  Start-Process $node -ArgumentList ('"' + $ServerJs + '"') -WorkingDirectory $Dir -WindowStyle Hidden
  $deadline = (Get-Date).AddSeconds(15)
  while (-not (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue)) {
    if ((Get-Date) -gt $deadline) { Show-Error "The server did not start on $url. Run this to see the error:`n`n""$node"" ""$ServerJs""" }
    Start-Sleep -Milliseconds 300
  }
}

# --app opens a window without tabs or an address bar, like an installed program.
$browser = @(
  "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe",
  "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe",
  "$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
  "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe",
  "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe"
) | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
if ($browser) { Start-Process $browser "--app=$url" } else { Start-Process $url }
