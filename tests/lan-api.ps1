$ErrorActionPreference='Stop'
$env:RELAXNETLAB_TOKEN=[Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
$env:RELAXNETLAB_READ_TOKEN=[Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
$proc=& ./scripts/start-gateway.ps1
try {
    $url='http://127.0.0.1:5187/api/v1/gateway/runs'
    $post=@{Method='POST';ContentType='application/json';Body='{"scenarioId":"N11","profile":"probe"}'}
    $headers=@{Authorization="Bearer $env:RELAXNETLAB_TOKEN"}
    if ((Invoke-WebRequest $url @post -Headers @{Authorization="Bearer $env:RELAXNETLAB_READ_TOKEN"} -SkipHttpErrorCheck).StatusCode -ne 403){throw 'reader'}
    foreach ($body in '{"scenarioId":"N10","profile":"desk"}','{"scenarioId":"N11","profile":"other"}'){
        if ((Invoke-WebRequest $url -Method Post -ContentType application/json -Body $body -Headers $headers -SkipHttpErrorCheck).StatusCode -ne 400){throw 'profile'}
    }
    $id=(Invoke-RestMethod $url @post -Headers $headers).runId
    for($i=0;$i -lt 55;$i++){
        Start-Sleep -Seconds 1
        $r=Invoke-RestMethod "$url/$id" -Headers $headers
        if($r.status -ne 'running'){break}
    }
    if ($r.status -ne 'completed' -or $r.mode -ne 'lan-probe' -or $r.events[1].lossPercent -ne 100 -or
        !$r.events[2].observedUtc -or $r.events[3].counts.udpDownDropped -ne 2 -or $r.events[-1].kind -ne 'cleanup'){
        throw ($r|ConvertTo-Json -Depth 6)
    }
    if ((Invoke-WebRequest "$url/$id.csv" -Headers $headers).Content -notmatch 'udpUpDropped=2'){throw 'CSV'}
    "PASS LAN API $id"
} finally { if(!$proc.HasExited){$proc.Kill();$proc.WaitForExit()} }
