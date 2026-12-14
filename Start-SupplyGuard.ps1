param([switch] $LocalOnly, [switch] $SQLite)

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$python = Join-Path $root '.venv\Scripts\python.exe'
$frontend = Join-Path $root 'frontend'
$node = (Get-Command node.exe).Source
$oldUrl = $env:NEXT_PUBLIC_API_BASE_URL
$oldKey = $env:GROQ_API_KEY
$oldMode = $env:SUPPLYGUARD_LOCAL_ONLY

if (-not $SQLite -and (Test-Path -LiteralPath (Join-Path $root 'data\.demo\stack\ready'))) {
    Push-Location -LiteralPath $root
    try {
        if ($LocalOnly) {
            $env:SUPPLYGUARD_LOCAL_ONLY = '1'
            Remove-Item Env:GROQ_API_KEY -ErrorAction SilentlyContinue
        }
        & $python -m automation.start
        if ($LASTEXITCODE -ne 0) { throw 'SupplyGuard stack exited with an error.' }
    } finally {
        $env:GROQ_API_KEY = $oldKey
        $env:SUPPLYGUARD_LOCAL_ONLY = $oldMode
        Pop-Location
    }
    return
}

foreach ($port in 8002, 3000) {
    $listener = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, $port)
    try { $listener.Start() }
    catch { throw "Port $port is busy. Check the running SupplyGuard services first." }
    finally { $listener.Stop() }
}

try {
    if ($LocalOnly) {
        $env:SUPPLYGUARD_LOCAL_ONLY = '1'
        Remove-Item Env:GROQ_API_KEY -ErrorAction SilentlyContinue
    } elseif (-not $oldKey -and -not (Test-Path -LiteralPath (Join-Path $root '.env'))) {
        $secret = Read-Host 'Groq API key (press Enter for local checks only)' -AsSecureString
        $env:GROQ_API_KEY = [Net.NetworkCredential]::new('', $secret).Password
    }
    $api = Start-Process -FilePath $python -WorkingDirectory $root -WindowStyle Hidden -PassThru -ArgumentList @(
        '-m', 'uvicorn', 'backend.main:app', '--host', '127.0.0.1', '--port', '8002'
    )
    Remove-Item Env:GROQ_API_KEY -ErrorAction SilentlyContinue
    $env:NEXT_PUBLIC_API_BASE_URL = 'http://127.0.0.1:8002'
    $web = Start-Process -FilePath $node -WorkingDirectory $frontend -WindowStyle Hidden -PassThru -ArgumentList @(
        'node_modules/next/dist/bin/next', 'dev', '--hostname', '127.0.0.1', '--port', '3000'
    )
    foreach ($url in 'http://127.0.0.1:8002/api/v1/health', 'http://127.0.0.1:3000/login') {
        $deadline = (Get-Date).AddSeconds(45)
        while ($true) {
            if ($api.HasExited -or $web.HasExited) { throw 'A server exited during startup.' }
            try {
                $null = Invoke-RestMethod -Uri $url -TimeoutSec 4
                break
            } catch {
                if ((Get-Date) -gt $deadline) { throw }
                Start-Sleep -Milliseconds 500
            }
        }
    }
    Write-Host 'Open http://127.0.0.1:3000/login or http://127.0.0.1:8002/docs'
    Write-Host 'Keep this window open. Press Ctrl+C to stop both services.'
    while (-not $api.HasExited -and -not $web.HasExited) { Start-Sleep -Seconds 1 }
} finally {
    $env:GROQ_API_KEY = $oldKey
    $env:SUPPLYGUARD_LOCAL_ONLY = $oldMode
    $env:NEXT_PUBLIC_API_BASE_URL = $oldUrl
    foreach ($server in $web, $api) {
        if ($server -and -not $server.HasExited) {
            taskkill.exe /PID $server.Id /T /F | Out-Null
        }
    }
}
