# Zero-token Antigravity MCP Server Viewer & Toggler (TUI)
# Uses local config files + `agy mcp` CLI only (no LLM / no token usage).

param(
    [switch]$ListOnly
)

$ErrorActionPreference = "Stop"
$McpConfigPath = Join-Path $env:USERPROFILE ".gemini\config\mcp_config.json"
$MainConfigPath = Join-Path $env:USERPROFILE ".gemini\config\config.json"
$PluginsDir = Join-Path $env:USERPROFILE ".gemini\config\plugins"

function Get-McpInventory {
    $items = @()
    if (Test-Path $McpConfigPath) {
        try {
            $json = Get-Content -Path $McpConfigPath -Raw -Encoding UTF8 | ConvertFrom-Json
            if ($json.mcpServers) {
                foreach ($prop in $json.mcpServers.PSObject.Properties) {
                    $srv = $prop.Value
                    $isDisabled = ($srv.disabled -eq $true)
                    $cmdText = ""
                    if ($srv.command) {
                        $argStr = if ($srv.args) { ($srv.args -join " ") } else { "" }
                        $cmdText = "$($srv.command) $argStr".Trim()
                    } elseif ($srv.serverUrl) {
                        $cmdText = $srv.serverUrl
                    } elseif ($srv.url) {
                        $cmdText = $srv.url
                    }
                    $items += [PSCustomObject]@{
                        Name     = $prop.Name
                        Source   = "mcp_config.json"
                        Enabled  = (-not $isDisabled)
                        Command  = $cmdText
                        CanToggle = $true
                    }
                }
            }
        } catch {
            Write-Warning "Failed to parse $McpConfigPath : $_"
        }
    }

    # Also surface any enabled plugins that bundle MCP configs (informational)
    if ((Test-Path $MainConfigPath) -and (Test-Path $PluginsDir)) {
        try {
            $cfg = Get-Content -Path $MainConfigPath -Raw -Encoding UTF8 | ConvertFrom-Json
            if ($cfg.plugins) {
                foreach ($p in $cfg.plugins.PSObject.Properties) {
                    if ($p.Value.enabled -eq $true) {
                        $pDir = Join-Path $PluginsDir $p.Name
                        if (Test-Path $pDir) {
                            $mcpFiles = Get-ChildItem -Path $pDir -Recurse -Filter "*mcp*.json" -ErrorAction SilentlyContinue
                            foreach ($mf in $mcpFiles) {
                                $items += [PSCustomObject]@{
                                    Name      = "$($p.Name) ($($mf.Name))"
                                    Source    = "plugin (enabled)"
                                    Enabled   = $true
                                    Command   = $mf.FullName
                                    CanToggle = $false
                                }
                            }
                        }
                    }
                }
            }
        } catch {
            # Ignore plugin parse issues
        }
    }

    return ,$items
}

function Show-Inventory {
    param([array]$Items)

    Clear-Host
    Write-Host "============================================================" -ForegroundColor Cyan
    Write-Host "  Antigravity MCP Toggler (Zero-Token Local Config + CLI)   " -ForegroundColor Cyan
    Write-Host "============================================================" -ForegroundColor Cyan
    Write-Host "Config: $McpConfigPath" -ForegroundColor DarkGray
    Write-Host ""

    if ($Items.Count -eq 0) {
        Write-Host "  No MCP servers found in mcp_config.json." -ForegroundColor Yellow
        return
    }

    $enabledCount = ($Items | Where-Object { $_.Enabled }).Count
    Write-Host ("  Total: {0}  |  Enabled: {1}  |  Disabled: {2}" -f $Items.Count, $enabledCount, ($Items.Count - $enabledCount)) -ForegroundColor White
    Write-Host ""

    for ($i = 0; $i -lt $Items.Count; $i++) {
        $it = $Items[$i]
        $idx = $i + 1
        $statusText = if ($it.Enabled) { "[ON ] " } else { "[OFF] " }
        $statusColor = if ($it.Enabled) { "Green" } else { "DarkGray" }
        $lockTag = if (-not $it.CanToggle) { " (plugin-bundled; disable plugin in UI)" } else { "" }

        Write-Host ("  [{0}] " -f $idx) -NoNewline -ForegroundColor White
        Write-Host $statusText -NoNewline -ForegroundColor $statusColor
        Write-Host ("{0}{1}" -f $it.Name, $lockTag) -ForegroundColor $(if ($it.Enabled) { "White" } else { "Gray" })
        if ($it.Command) {
            $shortCmd = if ($it.Command.Length -gt 84) { $it.Command.Substring(0, 81) + "..." } else { $it.Command }
            Write-Host ("        {0}" -f $shortCmd) -ForegroundColor DarkGray
        }
    }
    Write-Host ""
}

function Invoke-AgyMcpToggle {
    param(
        [string]$Name,
        [bool]$CurrentlyEnabled
    )
    $subcmd = if ($CurrentlyEnabled) { "disable" } else { "enable" }
    Write-Host "Running: agy mcp $subcmd $Name ..." -ForegroundColor Yellow
    & agy mcp $subcmd $Name
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Failed to $subcmd '$Name' (exit $LASTEXITCODE)." -ForegroundColor Red
        Start-Sleep -Seconds 2
    }
}

if ($ListOnly) {
    $inv = Get-McpInventory
    $inv | Format-Table Name, Enabled, Source, Command -AutoSize
    exit 0
}

while ($true) {
    $items = Get-McpInventory
    Show-Inventory -Items $items

    Write-Host "Commands:" -ForegroundColor Cyan
    Write-Host "  1..N (or 1,2) : Toggle MCP server ON/OFF"
    Write-Host "  A             : Disable ALL currently enabled MCP servers"
    Write-Host "  R             : Refresh"
    Write-Host "  Q             : Quit"
    Write-Host ""
    $choice = (Read-Host "Select").Trim()

    if ([string]::IsNullOrWhiteSpace($choice)) { continue }
    if ($choice -match '^(?i)q$') { break }
    if ($choice -match '^(?i)r$') { continue }

    if ($choice -match '^(?i)a$') {
        $targets = @($items | Where-Object { $_.Enabled -and $_.CanToggle })
        if ($targets.Count -eq 0) {
            Write-Host "No enabled toggleable MCP servers." -ForegroundColor DarkGray
            Start-Sleep -Seconds 1
            continue
        }
        foreach ($t in $targets) {
            Invoke-AgyMcpToggle -Name $t.Name -CurrentlyEnabled $true
        }
        Start-Sleep -Milliseconds 600
        continue
    }

    $parts = $choice -split '[,\s]+' | Where-Object { $_ -ne '' }
    foreach ($p in $parts) {
        if ($p -match '^\d+$') {
            $idx = [int]$p - 1
            if ($idx -ge 0 -and $idx -lt $items.Count) {
                $target = $items[$idx]
                if (-not $target.CanToggle) {
                    Write-Host "'$($target.Name)' is bundled inside a plugin. Disable that plugin in Antigravity Customizations." -ForegroundColor Yellow
                    Start-Sleep -Seconds 2
                } else {
                    Invoke-AgyMcpToggle -Name $target.Name -CurrentlyEnabled $target.Enabled
                }
            }
        }
    }
}
