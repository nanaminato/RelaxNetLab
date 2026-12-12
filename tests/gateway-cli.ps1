$env:RELAXNETLAB_TOKEN=[Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
$env:RELAXNETLAB_READ_TOKEN=[Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
$ErrorActionPreference='Stop'
$base='http://127.0.0.1:5187'
$proc=& ./scripts/start-gateway.ps1
try {

 if($proc.HasExited){throw 'Server startup failed'}
 $cli='src/RelaxNetLab.Cli/bin/Debug/net11.0/RelaxNetLab.Cli.dll'
 $r=dotnet $cli gateway start N11 | ConvertFrom-Json
 if(!$r.runId){throw 'Start failed'}
 $id=$r.runId
 for($i=0;$i -lt 55;$i++){
   Start-Sleep -Seconds 1
   $report=Invoke-RestMethod "$base/api/v1/gateway/runs/$id" -Headers @{Authorization="Bearer $env:RELAXNETLAB_READ_TOKEN"}
   if($report.status -ne 'running'){break}
 }
 if($report.status -ne 'completed' -or $report.events[2].lossPercent -ne 100 -or $null -ne $report.events[2].udpMs -or $null -eq $report.events[2].tcpMs -or $report.events[-1].kind -ne 'cleanup'){throw ($report|ConvertTo-Json -Depth 5)}
 $proc.Kill()
 $proc.WaitForExit()
 $proc=& ./scripts/start-gateway.ps1
 Start-Sleep -Seconds 1
 if($proc.HasExited){throw 'Restart failed'}
 $copy=dotnet $cli gateway get $id | ConvertFrom-Json
 if($copy.status -ne 'completed' -or $copy.runId -ne $id -or $copy.events.Count -ne $report.events.Count){throw 'Lost report'}
 $copy.events | Format-Table
 "PASS persisted N11 $id"
} finally { if(!$proc.HasExited){$proc.Kill();$proc.WaitForExit()} }
