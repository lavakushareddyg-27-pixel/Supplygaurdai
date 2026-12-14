param(
    [ValidateSet('administrator', 'procurement_manager', 'analyst')]
    [string] $CopyPassword
)

$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..')).Path
$vault = Join-Path $projectRoot 'data\.demo'
if ($env:OS -ne 'Windows_NT') { throw 'This credential store requires Windows.' }

if ($CopyPassword) {
    $account = Import-Clixml -LiteralPath (Join-Path $vault "$CopyPassword.xml")
    Set-Clipboard -Value $account.GetNetworkCredential().Password
    Write-Output "Password copied for $($account.UserName). Clear the clipboard after signing in."
    return
}

if (($env:SUPPLYGUARD_ENV -and $env:SUPPLYGUARD_ENV -ne 'local') -or
    ($env:DATABASE_URL -and $env:DATABASE_URL -notmatch '^sqlite(\+pysqlite)?://')) {
    throw 'Demo accounts require local SQLite.'
}
[void][IO.Directory]::CreateDirectory($vault)
$saved = @{}
try {
    foreach ($role in @('administrator', 'procurement_manager', 'analyst')) {
        $prefix = 'SUPPLYGUARD_DEMO_' + $role.ToUpperInvariant()
        $emailKey = $prefix + '_EMAIL'
        $passwordKey = $prefix + '_PASSWORD'
        $saved[$emailKey] = [Environment]::GetEnvironmentVariable($emailKey)
        $saved[$passwordKey] = [Environment]::GetEnvironmentVariable($passwordKey)
        $file = Join-Path $vault "$role.xml"
        if (-not (Test-Path -LiteralPath $file)) {
            $email = $saved[$emailKey]
            if (-not $email) { $email = "demo.$role@example.com" }
            $password = $saved[$passwordKey]
            if (-not $password) {
                $random = [Security.Cryptography.RandomNumberGenerator]::Create()
                $bytes = New-Object byte[] 24
                $random.GetBytes($bytes)
                $random.Dispose()
                $password = [Convert]::ToBase64String($bytes)
            }
            $secure = ConvertTo-SecureString -String $password -AsPlainText -Force
            $credential = [PSCredential]::new($email, $secure)
            Export-Clixml -InputObject $credential -LiteralPath $file -NoClobber
        }
        $account = Import-Clixml -LiteralPath $file
        [Environment]::SetEnvironmentVariable($emailKey, $account.UserName)
        [Environment]::SetEnvironmentVariable($passwordKey, $account.GetNetworkCredential().Password)
    }
    & (Join-Path $projectRoot '.venv\Scripts\python.exe') -m backend.auth.demo
    if ($LASTEXITCODE -ne 0) { throw 'Demo users could not be provisioned.' }
} finally {
    foreach ($key in $saved.Keys) { [Environment]::SetEnvironmentVariable($key, $saved[$key]) }
}
