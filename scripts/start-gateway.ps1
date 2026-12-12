#Requires -Version 7.2
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
$dll = Join-Path $root 'src/RelaxNetLab.Api/bin/Debug/net11.0/RelaxNetLab.Api.dll'
if (!(Test-Path $dll -PathType Leaf)) { throw 'Build RelaxNetLab.Api first.' }
if (!(Test-Path "$root/.gateway.local.xml" -PathType Leaf)) { throw 'Missing local gateway configuration.' }
if ($env:RELAXNETLAB_TOKEN.Length -lt 32) { throw 'Set RELAXNETLAB_TOKEN first.' }
if ($env:RELAXNETLAB_READ_TOKEN -and ($env:RELAXNETLAB_READ_TOKEN.Length -lt 32 -or
    $env:RELAXNETLAB_READ_TOKEN -eq $env:RELAXNETLAB_TOKEN)) { throw 'Use a distinct read token of at least 32 characters.' }
$previous = $env:RELAXNETLAB_ROOT
try {
    $env:RELAXNETLAB_ROOT = $root
    $process = Start-Process dotnet -ArgumentList ('"' + $dll + '"') -WindowStyle Hidden -PassThru
    try {
        for ($i = 0; $i -lt 50; $i++) {
            if ($process.HasExited) { throw 'Gateway API exited during startup.' }
            Start-Sleep -Milliseconds 200
            try {
                $access = Invoke-RestMethod 'http://127.0.0.1:5187/api/v1/gateway/access' -TimeoutSec 2 -Headers @{Authorization="Bearer $env:RELAXNETLAB_TOKEN"}
            } catch { continue }
            if ($access.execute -and !$process.HasExited) { return $process }
        }
        throw 'Gateway API did not become ready.'
    } catch {
        if (!$process.HasExited) { $process.Kill() }
        throw
    }
} finally { $env:RELAXNETLAB_ROOT = $previous }
