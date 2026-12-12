$ErrorActionPreference='Stop'
$env:RELAXNETLAB_TOKEN=[Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
$proc=& ./scripts/start-gateway.ps1
try {
    $cli='src/RelaxNetLab.Cli/bin/Debug/net11.0/RelaxNetLab.Cli.dll'
    $id=(dotnet $cli gateway start tcp-recovery | ConvertFrom-Json).runId
    if (!$id) { throw 'Start failed' }
    for ($i=0; $i -lt 45; $i++) {
        Start-Sleep -Seconds 1
        $r=dotnet $cli gateway get $id | ConvertFrom-Json
        if ($r.status -ne 'running') { break }
    }
    $samples=@($r.events | Where-Object kind -eq 'tcp-recovery')
    if ($r.status -ne 'completed' -or $r.events[-1].kind -ne 'cleanup' -or
        ($samples.plannedMs -join ',') -ne '1000,3000,5000') { throw 'Incomplete TCP run' }
    foreach ($s in $samples) {
        if ($s.retransmissions -lt 1 -or $null -eq $s.extraWaitMs -or $null -eq $s.udpMs) { throw 'Missing evidence' }
    }
    $csv=(Invoke-WebRequest "http://127.0.0.1:5187/api/v1/gateway/runs/$id.csv" -Headers @{Authorization="Bearer $env:RELAXNETLAB_TOKEN"}).Content
    if ($csv -notmatch 'blocked_ms,extra_wait_ms,retransmissions') { throw 'Missing CSV metrics' }
    $samples | Format-Table plannedMs,blockedMs,extraWaitMs,retransmissions,udpMs
    "PASS TCP recovery $id"
} finally { if(!$proc.HasExited){$proc.Kill();$proc.WaitForExit()} }
