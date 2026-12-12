$ErrorActionPreference='Stop'
$env:RELAXNETLAB_TOKEN=[Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
$env:RELAXNETLAB_READ_TOKEN=[Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
$proc=& ./scripts/start-gateway.ps1
try {
    $base='http://127.0.0.1:5187/api/v1/gateway'
    $plan=Get-Content scenarios/N11.json -Raw | ConvertFrom-Json
    $plan.id='N90'
    $plan.name='UDP test'
    foreach($stage in $plan.stages){$stage.durationMs=2000}
    $headers=@{Authorization="Bearer $env:RELAXNETLAB_TOKEN"}
    function Invoke-CustomPlan([string]$key) {
        Invoke-WebRequest "$base/custom" -Method Post -ContentType application/json -Headers @{Authorization="Bearer $key"} -Body ($plan | ConvertTo-Json -Depth 5) -SkipHttpErrorCheck
    }
    if((Invoke-CustomPlan $env:RELAXNETLAB_READ_TOKEN).StatusCode -ne 403){throw 'reader'}
    foreach($duration in 1000,2500,39000){
        $plan.stages[0].durationMs=$duration
        if((Invoke-CustomPlan $env:RELAXNETLAB_TOKEN).StatusCode -ne 400){throw 'duration'}
    }
    $plan.stages[0].durationMs=2000
    $plan.stages[1].lossPercent=37
    if((Invoke-CustomPlan $env:RELAXNETLAB_TOKEN).StatusCode -ne 400){throw 'loss'}
    $plan.stages[1].lossPercent=100
    $response=Invoke-CustomPlan $env:RELAXNETLAB_TOKEN
    if ($response.StatusCode -ne 202){throw 'start'}
    $id=($response.Content|ConvertFrom-Json).runId
    for($i=0;$i -lt 30;$i++){
        Start-Sleep -Seconds 1
        $report=Invoke-RestMethod "$base/runs/$id" -Headers $headers
        if($report.status -ne 'running'){break}
    }
    if($report.status -ne 'completed' -or $report.events[-1].kind -ne 'cleanup' -or
       $report.plan.name -ne $plan.name -or $report.events[2].lossPercent -ne 100 -or
       $null -ne $report.events[2].udpMs -or $null -eq $report.events[2].tcpMs){throw ($report|ConvertTo-Json -Depth 6)}
    $report.events | Format-Table kind,atMs,tcpMs,udpMs,lossPercent
    "PASS custom isolated plan $id"
    $plan.stages=@(
        @{durationMs=3000;lossPercent=20;delayMs=25;jitterMs=5}
        @{durationMs=3000;lossPercent=0;rateMbps=2;burstPackets=96;queuePackets=128}
        @{durationMs=3000;lossPercent=0;rateMbps=2;burstPackets=96;queuePackets=12}
    )
    $response=Invoke-CustomPlan $env:RELAXNETLAB_TOKEN
    if($response.StatusCode -ne 202){throw 'advanced start'}
    $id=($response.Content|ConvertFrom-Json).runId
    for($i=0;$i -lt 30;$i++){
        Start-Sleep -Seconds 1
        $report=Invoke-RestMethod "$base/runs/$id" -Headers $headers
        if($report.status -ne 'running'){break}
    }
    $observations=@($report.events | Where-Object kind -eq stage | ForEach-Object { $_.counts })
    $observations | ConvertTo-Json
    if($report.status -ne 'completed' -or $report.events[-1].kind -ne 'cleanup' -or
       $observations.Count -ne 3 -or $observations[0].sent -ne 64 -or $observations[0].received -notin (1..63) -or
       $observations[0].p50Us -notin (35000..80000) -or $observations[0].p95Us -le $observations[0].p50Us -or
       $observations[1].payloadKbps -notin (1500..2500) -or $observations[2].backDrops -le 0 -or
       $observations[1].received -le $observations[2].received){throw ($report|ConvertTo-Json -Depth 6)}
    "PASS isolated impairment matrix $id"
} finally { if(!$proc.HasExited){$proc.Kill();$proc.WaitForExit()} }
