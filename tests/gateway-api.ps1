$env:RELAXNETLAB_ROOT=(Get-Location).Path
$env:RELAXNETLAB_TOKEN=[Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
$env:RELAXNETLAB_READ_TOKEN=[Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
$ErrorActionPreference='Stop'
$base='http://127.0.0.1:5187'
$proc=Start-Process dotnet -ArgumentList 'src/RelaxNetLab.Api/bin/Debug/net11.0/RelaxNetLab.Api.dll' -PassThru -WindowStyle Hidden
try {
 Start-Sleep -Milliseconds 1000
 if($proc.HasExited){throw 'Server startup failed'}
 $runs="$base/api/v1/gateway/runs"
 $admin=@{Authorization="Bearer $env:RELAXNETLAB_TOKEN"}
 $reader=@{Authorization="Bearer $env:RELAXNETLAB_READ_TOKEN"}
 if((Invoke-WebRequest $runs -SkipHttpErrorCheck).StatusCode -ne 401){throw 'Missing auth'}
 $post=@{Method='POST';ContentType='application/json';Body='{"scenarioId":"N11"}'}
 if((Invoke-WebRequest $runs @post -Headers $reader -SkipHttpErrorCheck).StatusCode -ne 403){throw 'Reader can run'}
 $id=(Invoke-RestMethod $runs @post -Headers $admin).runId
 if((Invoke-WebRequest $runs @post -Headers $admin -SkipHttpErrorCheck).StatusCode -ne 409){throw 'Conflict'}
 function Wait-GatewayState([string]$state){
    for($i=0;$i -lt 80;$i++){
        $run=Invoke-RestMethod "$runs/$id" -Headers $reader
        if($run.status -eq 'failed'){throw ($run|ConvertTo-Json -Depth 5)}
        if($run.events.kind -contains $state){return $run}
        Start-Sleep -Milliseconds 250
    }
    throw "Timeout $state"
 }
 $r=Wait-GatewayState stage
 if($r.events[-1].lossPercent -ne 0){throw 'Bad initial stage'}
 Invoke-RestMethod "$runs/$id/cancel" -Method Post -Headers $admin | Out-Null
 $r=Wait-GatewayState cleanup
 if($r.status -ne 'cancelled' -or $r.events[-2].kind -ne 'restored'){throw 'Cleanup not verified'}
 if((Invoke-WebRequest "$runs/$id.csv" -Headers $reader).Content -notmatch 'restored'){throw 'CSV'}
 'PASS protected real gateway API, streamed sample, conflict, cancellation and recovery'
} finally { if(!$proc.HasExited){$proc.Kill();$proc.WaitForExit()} }
