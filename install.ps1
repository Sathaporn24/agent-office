<#
  Agent Office installer for Windows. No admin rights needed.

    irm https://raw.githubusercontent.com/Sathaporn24/agent-office/main/install.ps1 | iex

  Run it again to update. To remove:
    & ([scriptblock]::Create((irm https://raw.githubusercontent.com/Sathaporn24/agent-office/main/install.ps1))) -Uninstall

  What it does: checks Node.js 18+, puts the app in %USERPROFILE%\.agent-office\app, adds the `ao` command to your PATH,
  starts the server hidden at sign-in (Startup folder shortcut), puts an "Agent Office" icon on the desktop (open.ps1:
  starts the server if needed and opens the office in its own window), starts it now and opens http://localhost:4317.
  Your data stays on this machine: the server listens on 127.0.0.1 only and only reads local logs.

  Options when run as a file or scriptblock (or set the AO_* environment variable before `irm | iex`):
    -Source <folder|zip>  install from a local copy instead of GitHub     (AO_SOURCE)
    -NoAutostart          do not start with Windows                        (AO_NO_AUTOSTART=1)
    -NoPath               do not add `ao` to PATH                          (AO_NO_PATH=1)
    -NoOpen               do not open the browser                          (AO_NO_OPEN=1)
    -NoDesktop            do not put an icon on the desktop                (AO_NO_DESKTOP=1)
    -Uninstall            stop the server and remove the app (keeps ~\.agent-office\runs and config.json)
#>
param(
  [string]$Source = $env:AO_SOURCE,
  [switch]$NoAutostart = ($env:AO_NO_AUTOSTART -eq '1'),
  [switch]$NoPath = ($env:AO_NO_PATH -eq '1'),
  [switch]$NoOpen = ($env:AO_NO_OPEN -eq '1'),
  [switch]$NoDesktop = ($env:AO_NO_DESKTOP -eq '1'),
  [switch]$Uninstall
)
$ErrorActionPreference = 'Stop'
$Repo = if ($env:AO_REPO) { $env:AO_REPO } else { 'Sathaporn24/agent-office' }
$Branch = if ($env:AO_BRANCH) { $env:AO_BRANCH } else { 'main' }
$AoHome = if ($env:AGENT_OFFICE_HOME) { $env:AGENT_OFFICE_HOME } else { Join-Path $env:USERPROFILE '.agent-office' }
$App = Join-Path $AoHome 'app'
$Bin = Join-Path $App 'bin'
$Lnk = Join-Path ([Environment]::GetFolderPath('Startup')) 'Agent Office server.lnk'
$DesktopLnk = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Agent Office.lnk'

function Say($msg) { Write-Host "  $msg" }
function Step($msg) { Write-Host "> $msg" -ForegroundColor Cyan }

function Get-Port {
  $cfg = Join-Path $AoHome 'config.json'
  try { $p = (Get-Content $cfg -Raw | ConvertFrom-Json).port; if ($p) { return [int]$p } } catch { }
  return 4317
}
function Test-Port($port) {
  $c = New-Object Net.Sockets.TcpClient
  try { return $c.ConnectAsync('127.0.0.1', $port).Wait(400) } catch { return $false } finally { $c.Dispose() }
}
# Only the server started from this install is stopped (start-silent.vbs passes the full path of server.js);
# a copy running from a git clone is left alone.
function Stop-AppServer {
  $pattern = [regex]::Escape((Join-Path $App 'server.js'))
  $procs = @(Get-CimInstance Win32_Process -Filter "Name='node.exe'" | Where-Object { $_.CommandLine -match $pattern })
  foreach ($p in $procs) {
    Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
    Say "stopped the old server (pid $($p.ProcessId))"
  }
  # Wait for the killed process to release handles on $App before Remove-Item runs.
  if ($procs.Count) { Wait-Process -Id ($procs | ForEach-Object { $_.ProcessId }) -Timeout 5 -ErrorAction SilentlyContinue }
}
# GitHub codeload zip archives store the 40-char commit SHA as the ZIP EOCD comment at EOF.
function Get-ZipCommit($zipPath) {
  try {
    $fs = [IO.File]::OpenRead($zipPath)
    try {
      if ($fs.Length -lt 62) { return $null }
      $buf = New-Object byte[] 62
      $null = $fs.Seek(-62, [IO.SeekOrigin]::End)
      $null = $fs.Read($buf, 0, 62)
      if ($buf[0] -eq 0x50 -and $buf[1] -eq 0x4B -and $buf[2] -eq 0x05 -and $buf[3] -eq 0x06 -and $buf[20] -eq 40 -and $buf[21] -eq 0) {
        $sha = [Text.Encoding]::ASCII.GetString($buf, 22, 40)
        if ($sha -match '^[0-9a-f]{40}$') { return $sha.ToLower() }
      }
    } finally { $fs.Dispose() }
  } catch { }
  return $null
}
function Get-RemoteCommit($repo, $branch) {
  try {
    $r = Invoke-RestMethod "https://api.github.com/repos/$repo/commits/$branch" -Headers @{ 'User-Agent' = 'agent-office'; 'Accept' = 'application/vnd.github+json' } -TimeoutSec 5 -UseBasicParsing
    if ($r.sha -match '^[0-9a-f]{40}$') { return $r.sha.ToLower() }
  } catch { }
  return $null
}
function Get-GitCommit($dir) {
  try {
    $git = Join-Path $dir '.git'
    if (Test-Path $git -PathType Leaf) {
      $m = [regex]::Match((Get-Content $git -Raw), '(?m)^gitdir:\s*(.+)$')
      if ($m.Success) { $git = [IO.Path]::GetFullPath((Join-Path $dir $m.Groups[1].Value.Trim())) }
    }
    $headFile = Join-Path $git 'HEAD'
    if (-not (Test-Path $headFile)) { return $null }
    $head = (Get-Content $headFile -Raw).Trim()
    $sha = $head
    if ($head -like 'ref:*') {
      $ref = $head.Substring(4).Trim()
      $common = $git
      $cdFile = Join-Path $git 'commondir'
      if (Test-Path $cdFile) { $common = [IO.Path]::GetFullPath((Join-Path $git (Get-Content $cdFile -Raw).Trim())) }
      $refFile = Join-Path $git $ref
      if (-not (Test-Path $refFile)) { $refFile = Join-Path $common $ref }
      if (Test-Path $refFile) { $sha = (Get-Content $refFile -Raw).Trim() }
      else {
        $packed = Join-Path $common 'packed-refs'
        if (Test-Path $packed) {
          $line = Get-Content $packed | Where-Object { $_ -match "^([0-9a-f]{40})\s+$([regex]::Escape($ref))$" } | Select-Object -First 1
          if ($line) { $sha = $line.Split(' ')[0] }
        }
      }
    }
    if ($sha -match '^[0-9a-f]{40}$') { return $sha.ToLower() }
  } catch { }
  return $null
}
function Set-UserPath([bool]$add) {
  $cur = [Environment]::GetEnvironmentVariable('Path', 'User')
  $parts = @($cur -split ';' | Where-Object { $_ -and ($_.TrimEnd('\') -ne $Bin.TrimEnd('\')) })
  if ($add) { $parts += $Bin }
  $new = ($parts -join ';')
  if ($new -ne $cur) { [Environment]::SetEnvironmentVariable('Path', $new, 'User') }
  if ($add -and ($env:Path -split ';') -notcontains $Bin) { $env:Path = "$env:Path;$Bin" }
}

if ($Uninstall) {
  Step 'Removing Agent Office'
  Stop-AppServer
  # The same shortcut name is used by autostart-on.cmd in a git clone; only remove it when it starts this install.
  if ((Test-Path $Lnk) -and ((New-Object -ComObject WScript.Shell).CreateShortcut($Lnk).Arguments -like "*$App*")) {
    Remove-Item $Lnk -Force; Say 'removed the sign-in shortcut'
  }
  # A git clone can point the same desktop icon at itself (open.ps1 -Shortcut); leave that one alone.
  if ((Test-Path $DesktopLnk) -and ((New-Object -ComObject WScript.Shell).CreateShortcut($DesktopLnk).Arguments -like "*$App*")) {
    Remove-Item $DesktopLnk -Force; Say 'removed the desktop icon'
  }
  Set-UserPath $false
  if (Test-Path $App) { Remove-Item $App -Recurse -Force; Say "removed $App" }
  Say "kept $AoHome (runs, config.json); delete it yourself if you no longer need it"
  return
}

Write-Host ''
Write-Host 'Agent Office installer' -ForegroundColor Magenta

# 1. Node.js 18+
Step 'Checking Node.js'
# Non-interactive updates spawned by the server run with -NoProfile, so fall back to the saved node.path.
if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
  $savedNode = Join-Path $AoHome 'node.path'
  if (Test-Path $savedNode) {
    $np = (Get-Content $savedNode -TotalCount 1 -ErrorAction SilentlyContinue)
    if ($np) { $np = $np.Trim() }
    if ($np -and (Test-Path $np)) { $env:Path = (Split-Path $np) + ';' + $env:Path }
  }
}
$nodeOk = $false
if (Get-Command node -ErrorAction SilentlyContinue) {
  $major = [int]((& node -v) -replace '^v(\d+).*', '$1')
  $nodeOk = $major -ge 18
  if (-not $nodeOk) { Say "found Node.js $major, need 18 or newer" }
}
if (-not $nodeOk) {
  if (Get-Command winget -ErrorAction SilentlyContinue) {
    $answer = Read-Host '  Install Node.js LTS with winget now? [Y/n]'
    if ($answer -match '^(|y|yes)$') {
      winget install -e --id OpenJS.NodeJS.LTS
      $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
      $nodeOk = [bool](Get-Command node -ErrorAction SilentlyContinue)
    }
  }
  if (-not $nodeOk) {
    Say 'Node.js 18+ is required. Install it from https://nodejs.org (LTS), open a new PowerShell and run this installer again.'
    return
  }
}
Say "node $(& node --version)"
# The sign-in shortcut and the desktop icon run without this session's PATH (fnm, nvm, shims or a PATH set only in a
# PowerShell profile), so remember the real node.exe for them.
$NodeExe = (& node -p 'process.execPath' | Select-Object -First 1)

# 2. Get the app
$tmp = Join-Path ([IO.Path]::GetTempPath()) ('agent-office-' + [guid]::NewGuid().ToString('N').Substring(0, 8))
New-Item -ItemType Directory -Path $tmp | Out-Null
try {
  $version = $null
  if ($Source -and (Test-Path $Source -PathType Container)) {
    Step "Copying from $Source"
    $src = Join-Path $tmp 'src'
    # robocopy exit codes below 8 mean success
    robocopy $Source $src /E /XD .git .tmp node_modules __pycache__ _preview /XF diagnose.json /NFL /NDL /NJH /NJS /NP | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "copy failed (robocopy $LASTEXITCODE)" }
    $version = Get-GitCommit $Source
  } else {
    $zip = Join-Path $tmp 'app.zip'
    if ($Source) { Step "Using $Source"; Copy-Item $Source $zip }
    else {
      Step "Downloading $Repo ($Branch)"
      [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
      $ProgressPreference = 'SilentlyContinue'
      Invoke-WebRequest "https://codeload.github.com/$Repo/zip/refs/heads/$Branch" -OutFile $zip -UseBasicParsing
    }
    $version = Get-ZipCommit $zip
    if (-not $version -and -not $Source) { $version = Get-RemoteCommit $Repo $Branch }
    Expand-Archive $zip (Join-Path $tmp 'x')
    $src = (Get-ChildItem (Join-Path $tmp 'x') -Directory | Select-Object -First 1).FullName
  }
  if (-not (Test-Path (Join-Path $src 'server.js'))) { throw 'the download does not contain server.js' }
  # Write without BOM so server.js reads the bare commit SHA on GET /api/version.
  if ($version) { [IO.File]::WriteAllText((Join-Path $src 'VERSION'), "$version`n") }

  # 3. Replace the old copy; runs\ and config.json live outside app\ and are kept
  Step "Installing to $App"
  Stop-AppServer
  New-Item -ItemType Directory -Path $AoHome -Force | Out-Null
  if ($NodeExe -and (Test-Path $NodeExe)) { Set-Content (Join-Path $AoHome 'node.path') $NodeExe -Encoding Unicode; Say "node.exe: $NodeExe" }
  if (Test-Path $App) { Remove-Item $App -Recurse -Force }
  Move-Item $src $App
} finally {
  Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
}

# 4. The ao command
if (-not $NoPath) { Set-UserPath $true; Say "added $Bin to your PATH (new terminals will have 'ao')" }

# 5. Start at sign-in
if (-not $NoAutostart) {
  $sh = New-Object -ComObject WScript.Shell
  $s = $sh.CreateShortcut($Lnk)
  $s.TargetPath = Join-Path $env:WINDIR 'System32\wscript.exe'
  $s.Arguments = '"' + (Join-Path $App 'start-silent.vbs') + '"'
  $s.WorkingDirectory = $App
  $s.Description = 'Agent Office local server'
  $s.Save()
  Say 'the server will start by itself when you sign in to Windows'
}

# 6. Desktop icon
# A separate process with Bypass, because the default policy on Windows refuses to run .ps1 files in this session.
if (-not $NoDesktop) { powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $App 'open.ps1') -Shortcut }

# 7. Start now and open
$port = Get-Port
if (Test-Port $port) {
  Say "port $port is already in use (another Agent Office running from a clone?). Stop it or set ""port"" in $AoHome\config.json"
} else {
  Start-Process (Join-Path $env:WINDIR 'System32\wscript.exe') -ArgumentList ('"' + (Join-Path $App 'start-silent.vbs') + '"')
  $deadline = (Get-Date).AddSeconds(10)
  while (-not (Test-Port $port) -and (Get-Date) -lt $deadline) { Start-Sleep -Milliseconds 300 }
}
$url = "http://localhost:$port"
if (Test-Port $port) { Step "Agent Office is running: $url" } else { Say "the server did not answer on $url; try: node `"$App\server.js`"" }
if (-not $NoOpen) { Start-Process $url }
Write-Host ''
Say 'Tips'
Say ' - Open it any time with the Agent Office icon on your desktop (starts the server if needed).'
Say ' - Claude Code and Codex show up by themselves. Any other agent tool:  ao run -- <command>'
Say ' - Update: use the update button in the dashboard, or run the same install command again.'
