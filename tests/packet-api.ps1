$ErrorActionPreference='Stop'
$env:RELAXNETLAB_TOKEN=[Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
$env:RELAXNETLAB_READ_TOKEN=[Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
$proc=& ./scripts/start-gateway.ps1
try {
    $base='http://127.0.0.1:5187/api/v1/gateway'
    $plan=Get-Content -Raw scenarios/N11.json | ConvertFrom-Json
    $plan.id='N90'
    $plan.name='Packet path'
    $plan.stages=@(
        @{durationMs=3000;lossPercent=0;delayMs=25}
        @{durationMs=3000;lossPercent=100}
        @{durationMs=3000;lossPercent=0}
    )
    $headers=@{Authorization="Bearer $env:RELAXNETLAB_TOKEN"}
    function Start-PacketCase($profile,$key=$env:RELAXNETLAB_TOKEN){
        Invoke-WebRequest "$base/custom/$profile" -Method Post -Headers @{Authorization="Bearer $key"} -ContentType application/json -Body ($plan|ConvertTo-Json -Depth 5) -SkipHttpErrorCheck
    }
    if((Start-PacketCase probe $env:RELAXNETLAB_READ_TOKEN).StatusCode -ne 403){throw 'reader'}
    if((Start-PacketCase other).StatusCode -ne 400){throw 'profile'}
    $plan.stages[0].burstPackets=8
    if((Start-PacketCase desk).StatusCode -ne 400){throw 'burst'}
    $plan.stages[0].burstPackets=0
    foreach($protocol in 'tcp','udp','all'){
        $plan.protocol=$protocol
        $response=Start-PacketCase probe
        if($response.StatusCode -ne 202){throw 'start'}
        $id=($response.Content|ConvertFrom-Json).runId
        $cancelled=$false
        for($i=0;$i -lt $(if($protocol -eq "all"){400}else{35});$i++){
            if($protocol -eq "all"){Start-Sleep -Milliseconds 50}else{Start-Sleep -Milliseconds 600}
            $r=Invoke-RestMethod "$base/runs/$id" -Headers $headers
            if($r.status -notin 'running','cancelling'){break}
            if($protocol -eq 'all' -and !$cancelled -and $r.events.Count -ge 1){
                Invoke-RestMethod "$base/runs/$id/cancel" -Headers $headers -Method Post | Out-Null
                $cancelled=$true
            }
        }
        $totals=$r.events[-2].counts
        if($r.events[-1].kind -ne 'cleanup' -or $r.mode -ne 'lan-probe' -or
            ($cancelled -and $r.status -ne 'cancelled') -or
            (!$cancelled -and ($r.status -ne 'completed' -or $totals.hopUpDrops -lt 1 -or $totals.hopDownPackets -lt 1 -or
                $totals.tcpConnected -ne 1 -or $totals.tcpDownBytes -ne 48))){
            throw ($r|ConvertTo-Json -Depth 6)
        }
        "PASS packet $protocol $($r.status) $id"
    }
} finally {if(!$proc.HasExited){$proc.Kill();$proc.WaitForExit()}}
