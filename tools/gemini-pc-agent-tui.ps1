# Gemini PC Agent + Tailscale Funnel/Serve Full Process & Tunnel Manager (TUI)
# Cleanly inspects, starts (PUBLIC/PRIVATE), and completely kills all processes + Tailscale tunnel.

param(
    [switch]$StatusOnly,
    [switch]$StopAll,
    [switch]$StartPublic
)

$ErrorActionPreference = "Continue"
$AgentDir     = Join-Path $env:USERPROFILE "Gemini-PC-Agent"
$StartScript  = Join-Path $AgentDir "start.ps1"
$ConfigFile   = Join-Path $AgentDir "config.json"
$UrlFile      = Join-Path $AgentDir "public-url.txt"
$AdminTokFile = Join-Path $AgentDir "admin-token.txt"
$TailscaleExe = "C:\Program Files\Tailscale\tailscale.exe"
$McpPort      = 8767
$AdminPort    = 8768

function Get-AgentProcesses {
    $found = @()
    $escapedDir = [regex]::Escape($AgentDir)
    try {
        $procs = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
            $_.CommandLine -and
            ($_.CommandLine -match $escapedDir) -and
            ($_.CommandLine -notmatch 'gemini-pc-agent-tui') -and
            ($_.ProcessId -ne $PID)
        }
        foreach ($p in $procs) {
            $role = "other"
            if ($p.CommandLine -match 'watchdog\.py') { $role = "watchdog" }
            elseif ($p.CommandLine -match 'server\.py') { $role = "mcp-server" }
            elseif ($p.CommandLine -match 'admin_server\.py|admin\.py') { $role = "admin-ui" }
            $found += [PSCustomObject]@{
                PID       = [int]$p.ProcessId
                ParentPID = [int]$p.ParentProcessId
                Name      = $p.Name
                Role      = $role
                Cmd       = $p.CommandLine
            }
        }
    } catch { }
    return ,$found
}

function Get-ListeningPortPids {
    param([int]$Port)
    $pids = @()
    try {
        $conns = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
        foreach ($c in $conns) {
            if ($c.OwningProcess -and ($pids -notcontains [int]$c.OwningProcess)) {
                $pids += [int]$c.OwningProcess
            }
        }
    } catch { }
    return ,$pids
}

function Get-TailscaleTunnelState {
    if (-not (Test-Path $TailscaleExe)) {
        return [PSCustomObject]@{ Mode = "NOT_INSTALLED"; Raw = "tailscale.exe not found"; Url = "" }
    }
    $raw = (& $TailscaleExe funnel status 2>&1 | Out-String).Trim()
    if (-not $raw -or $raw -match 'No serve config') {
        return [PSCustomObject]@{ Mode = "OFF"; Raw = "No serve config"; Url = "" }
    }
    $url = ""
    if ($raw -match '(https://[^\s]+)') { $url = $Matches[1] }
    if ($raw -match 'Funnel on') {
        return [PSCustomObject]@{ Mode = "PUBLIC"; Raw = $raw; Url = $url }
    }
    if ($raw -match 'tailnet only') {
        return [PSCustomObject]@{ Mode = "PRIVATE"; Raw = $raw; Url = $url }
    }
    return [PSCustomObject]@{ Mode = "ACTIVE_OTHER"; Raw = $raw; Url = $url }
}

function Get-ConfigSummary {
    $res = [PSCustomObject]@{
        Expose   = "(unknown)"
        Profile  = "(default)"
        Policy   = "(unknown)"
        Projects = @()
    }
    if (-not (Test-Path $ConfigFile)) { return $res }
    try {
        $c = Get-Content -Path $ConfigFile -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($c.tunnel -and $c.tunnel.expose) { $res.Expose = [string]$c.tunnel.expose }
        if ($c.security) {
            if ($c.security.active_profile) { $res.Profile = [string]$c.security.active_profile }
            if ($c.security.default_policy) { $res.Policy = [string]$c.security.default_policy }
            if ($c.security.access_scope -and $c.security.access_scope.allowed_projects) {
                $res.Projects = @($c.security.access_scope.allowed_projects)
            }
        }
    } catch { }
    return $res
}

function Set-ConfigExpose {
    param([ValidateSet("public", "private")][string]$ExposeValue)
    $venvPy = Join-Path $AgentDir ".venv\Scripts\python.exe"
    $pyExe = if (Test-Path $venvPy) { $venvPy } else { "python" }
    & $pyExe -c "import json, pathlib; p = pathlib.Path(r'$ConfigFile'); d = json.loads(p.read_text(encoding='utf-8')); d.setdefault('tunnel', {})['expose'] = '$ExposeValue'; p.write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding='utf-8')"
}

function Test-LocalHealth {
    param([string]$Url)
    try {
        $r = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 2 -ErrorAction Stop
        return ($r.StatusCode -eq 200)
    } catch {
        return $false
    }
}

function Invoke-FullStop {
    Write-Host ""
    Write-Host "[STOP] Stopping Gemini PC Agent + Tailscale Funnel/Serve..." -ForegroundColor Yellow

    if (Test-Path $StartScript) {
        & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $StartScript -Stop 2>&1 | Out-Host
    }

    # Sweep any remaining/orphaned Gemini-PC-Agent processes
    $leftovers = Get-AgentProcesses
    foreach ($p in $leftovers) {
        Write-Host ("  [KILL] Leftover PID {0} ({1} / {2})" -f $p.PID, $p.Role, $p.Name) -ForegroundColor Red
        Stop-Process -Id $p.PID -Force -ErrorAction SilentlyContinue
    }

    # Sweep any remaining process still bound to MCP/Admin ports
    foreach ($port in @($McpPort, $AdminPort)) {
        $portPids = Get-ListeningPortPids -Port $port
        foreach ($pp in $portPids) {
            Write-Host ("  [KILL] Port {0} listener PID {1}" -f $port, $pp) -ForegroundColor Red
            Stop-Process -Id $pp -Force -ErrorAction SilentlyContinue
        }
    }

    # Guarantee Tailscale Funnel & Serve on 443 are OFF
    if (Test-Path $TailscaleExe) {
        & $TailscaleExe funnel --https=443 off 2>$null | Out-Null
        & $TailscaleExe serve --https=443 off 2>$null | Out-Null
    }

    Start-Sleep -Milliseconds 500
    $remProcs = Get-AgentProcesses
    $ts = Get-TailscaleTunnelState
    if ($remProcs.Count -eq 0 -and $ts.Mode -eq "OFF") {
        Write-Host "[OK] Fully stopped: 0 processes, Tailscale tunnel OFF." -ForegroundColor Green
    } else {
        Write-Host ("[WARN] Remaining procs={0}, Tailscale={1}" -f $remProcs.Count, $ts.Mode) -ForegroundColor Red
    }
}

function Invoke-CleanStart {
    param([ValidateSet("public", "private")][string]$ExposeMode)

    # Always clean-stop first to prevent duplicate watchdogs / private-vs-public mismatch
    Invoke-FullStop

    Write-Host ""
    Write-Host ("[START] Setting tunnel.expose = {0} and starting agent..." -f $ExposeMode) -ForegroundColor Cyan
    Set-ConfigExpose -ExposeValue $ExposeMode

    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $StartScript -Mode tailscale
    Start-Sleep -Milliseconds 600
}

function Show-Dashboard {
    $procs   = Get-AgentProcesses
    $mcpPids = Get-ListeningPortPids -Port $McpPort
    $admPids = Get-ListeningPortPids -Port $AdminPort
    $ts      = Get-TailscaleTunnelState
    $cfg     = Get-ConfigSummary
    $mcpOk   = Test-LocalHealth -Url "http://127.0.0.1:$McpPort/health"

    Clear-Host
    Write-Host "================================================================" -ForegroundColor Cyan
    Write-Host "  Gemini PC Agent + Tailscale MCP Control TUI                   " -ForegroundColor Cyan
    Write-Host "================================================================" -ForegroundColor Cyan
    Write-Host ("  Dir: {0}" -f $AgentDir) -ForegroundColor DarkGray
    Write-Host ""

    # 1. Tailscale Tunnel
    Write-Host "  [Tailscale Tunnel] " -NoNewline -ForegroundColor White
    switch ($ts.Mode) {
        "PUBLIC"       { Write-Host "PUBLIC (Funnel ON - Gemini Web Ready)" -ForegroundColor Yellow }
        "PRIVATE"      { Write-Host "PRIVATE (Tailnet Only - Web Blocked)" -ForegroundColor Cyan }
        "OFF"          { Write-Host "OFF (No Serve/Funnel - Safe)" -ForegroundColor Green }
        default        { Write-Host $ts.Mode -ForegroundColor Red }
    }
    if ($ts.Url) {
        Write-Host ("    Endpoint : {0}" -f $ts.Url) -ForegroundColor DarkGray
    }

    # 2. Processes
    $allPids = @($procs | ForEach-Object { $_.PID })
    $watchdogs = @($procs | Where-Object { $_.Role -eq "watchdog" -and ($allPids -notcontains $_.ParentPID) })
    Write-Host "  [Processes]        " -NoNewline -ForegroundColor White
    if ($procs.Count -eq 0 -and $mcpPids.Count -eq 0 -and $admPids.Count -eq 0) {
        Write-Host "0 running (Cleanly Stopped)" -ForegroundColor Green
    } else {
        $color = if ($watchdogs.Count -gt 1) { "Red" } else { "Yellow" }
        Write-Host ("{0} process(es) active (Watchdogs: {1})" -f $procs.Count, $watchdogs.Count) -ForegroundColor $color
        foreach ($p in $procs) {
            Write-Host ("    - PID {0,-6} [{1,-10}] {2}" -f $p.PID, $p.Role, $p.Name) -ForegroundColor Gray
        }
        if ($watchdogs.Count -gt 1) {
            Write-Host "    ! WARNING: Duplicate watchdogs detected. Press [3] Full Stop!" -ForegroundColor Red
        }
    }

    # 3. Ports & Health
    Write-Host "  [Local Ports]      " -NoNewline -ForegroundColor White
    $mcpStr = if ($mcpPids.Count -gt 0) { "8767:ON(PID:$($mcpPids -join ','))" } else { "8767:OFF" }
    $admStr = if ($admPids.Count -gt 0) { "8768:ON(PID:$($admPids -join ','))" } else { "8768:OFF" }
    $hlth   = if ($mcpOk) { "Health:OK" } else { "Health:DOWN" }
    Write-Host ("{0}  |  {1}  |  {2}" -f $mcpStr, $admStr, $hlth) -ForegroundColor $(if ($mcpOk) { "Green" } else { "DarkGray" })

    # 4. Config
    Write-Host "  [Config]           " -NoNewline -ForegroundColor White
    $projStr = if ($cfg.Projects.Count -gt 0) { ($cfg.Projects -join ", ") } else { "(none)" }
    Write-Host ("expose={0} | profile={1} | default={2}" -f $cfg.Expose, $cfg.Profile, $cfg.Policy) -ForegroundColor Gray
    Write-Host ("    Allowed  : {0}" -f $projStr) -ForegroundColor DarkGray

    # Mismatch warning
    if ($ts.Mode -eq "PRIVATE" -and $cfg.Expose -eq "public") {
        Write-Host ""
        Write-Host "  ! MISMATCH: config is 'public' but Tailscale is 'PRIVATE'. Press [1] to clean-restart." -ForegroundColor Red
    }

    # 5. MCP URL status (masked)
    if (Test-Path $UrlFile) {
        $rawUrl = (Get-Content $UrlFile -Raw).Trim()
        $masked = $rawUrl -replace '(/)[A-Za-z0-9_\-]{12,}(/mcp)$', '$1***TOKEN***$2'
        Write-Host ("  [MCP URL]          {0}" -f $masked) -ForegroundColor DarkGray
    }
    Write-Host ""
}

# Non-interactive CLI modes
if ($StatusOnly) {
    Show-Dashboard
    exit 0
}
if ($StopAll) {
    Invoke-FullStop
    exit 0
}
if ($StartPublic) {
    Invoke-CleanStart -ExposeMode "public"
    exit 0
}

# Interactive TUI loop
while ($true) {
    Show-Dashboard

    Write-Host "Commands:" -ForegroundColor Cyan
    Write-Host "  [1] Start PUBLIC   (Clean restart -> Tailscale Funnel ON for Gemini Web)"
    Write-Host "  [2] Start PRIVATE  (Clean restart -> Tailnet Only)"
    Write-Host "  [3] FULL STOP      (Kill ALL processes + Close Tailscale Funnel/Serve)"
    Write-Host "  [4] Open Dashboard (http://127.0.0.1:8768 + copy admin token)"
    Write-Host "  [5] Copy MCP URL   (Copy full URL from public-url.txt to clipboard)"
    Write-Host "  [R] Refresh        |  [Q] Quit"
    Write-Host ""

    $choice = (Read-Host "Select").Trim()
    if ([string]::IsNullOrWhiteSpace($choice)) { continue }

    switch -Regex ($choice) {
        '^(?i)q$' {
            $tsNow = Get-TailscaleTunnelState
            if ($tsNow.Mode -eq "PUBLIC") {
                Write-Host "NOTE: Tailscale Funnel is STILL PUBLIC in background. Run [3] before closing if done." -ForegroundColor Yellow
                Start-Sleep -Seconds 2
            }
            break
        }
        '^(?i)r$' { continue }
        '^1$' {
            Invoke-CleanStart -ExposeMode "public"
            Write-Host "Press Enter to continue..." -ForegroundColor DarkGray
            Read-Host | Out-Null
        }
        '^2$' {
            Invoke-CleanStart -ExposeMode "private"
            Write-Host "Press Enter to continue..." -ForegroundColor DarkGray
            Read-Host | Out-Null
        }
        '^3$' {
            Invoke-FullStop
            Write-Host "Press Enter to continue..." -ForegroundColor DarkGray
            Read-Host | Out-Null
        }
        '^4$' {
            if (Test-Path $AdminTokFile) {
                (Get-Content $AdminTokFile -Raw).Trim() | Set-Clipboard
                Write-Host "Admin token copied to clipboard!" -ForegroundColor Green
            }
            Start-Process "http://127.0.0.1:$AdminPort"
            Start-Sleep -Seconds 1
        }
        '^5$' {
            if (Test-Path $UrlFile) {
                (Get-Content $UrlFile -Raw).Trim() | Set-Clipboard
                Write-Host "Full MCP URL copied to clipboard!" -ForegroundColor Green
            } else {
                Write-Host "public-url.txt not found." -ForegroundColor Red
            }
            Start-Sleep -Seconds 1
        }
    }
    if ($choice -match '^(?i)q$') { break }
}
