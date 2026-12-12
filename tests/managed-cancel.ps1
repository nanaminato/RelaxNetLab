$ErrorActionPreference='Stop'
$previous=$env:RELAXNETLAB_RUN_ID
$env:RELAXNETLAB_RUN_ID=[guid]::NewGuid().ToString()
$dir=Join-Path $PSScriptRoot '../reports/control'
New-Item -ItemType Directory -Force $dir | Out-Null
$flag=Join-Path $dir "$env:RELAXNETLAB_RUN_ID.cancel"
try {
    $events = & "$PSScriptRoot/gateway.ps1" N10 | ForEach-Object {
        if ($_.StartsWith('{')) {
            $event = $_ | ConvertFrom-Json
            if ($event.sequence -eq 1) {
                New-Item -ItemType File $flag | Out-Null
            }
            $event
        }
    }
    if ($events[2].cancelled -ne $true -or !$events[3].baseline_ms -or !$events[4].cleanup) {
        throw 'Cancellation did not restore the gateway'
    }
    'PASS managed cancellation, recovery echo and cleanup'
} finally {
    if (Test-Path -LiteralPath $flag) { Remove-Item -LiteralPath $flag }
    $env:RELAXNETLAB_RUN_ID=$previous
}
