$ErrorActionPreference='Stop'
$base='http://127.0.0.1:5187'
$proc=Start-Process dotnet -ArgumentList 'src/RelaxNetLab.Api/bin/Debug/net11.0/RelaxNetLab.Api.dll' -PassThru -WindowStyle Hidden
try {
 Start-Sleep -Milliseconds 1000
 if($proc.HasExited){throw 'Server startup failed'}
 $api="$base/api/v1"
 if((Invoke-RestMethod "$api/scenarios").Count -ne 3){throw 'Catalog'}
 $data=@{scenarioId='N10'}|ConvertTo-Json
 $argsPost=@{Method='POST';ContentType='application/json';Body=$data}
 $a=Invoke-RestMethod "$api/runs" @argsPost
 if((Invoke-WebRequest "$api/runs" @argsPost -SkipHttpErrorCheck).StatusCode -ne 409){throw 'Conflict'}
 $id=$a.runId
 Invoke-RestMethod "$api/runs/$id/cancel" -Method Post -Headers @{'X-Lab-Action'='cancel'} | Out-Null
 $report=Invoke-RestMethod "$api/runs/$id"
 if($report.status -ne 'cancelled' -or $report.events[-2].kind -ne 'restored'){throw 'Cleanup'}
 if((Invoke-WebRequest "$api/runs/$id.csv").Content -notmatch 'cancelled'){throw 'CSV'}
 if((Invoke-WebRequest "$api/runs" @argsPost -Headers @{Origin='https://other.invalid'} -SkipHttpErrorCheck).StatusCode -ne 403){throw 'Origin'}
 'PASS API catalog, conflict, cancellation, CSV, origin'
} finally { if(!$proc.HasExited){$proc.Kill();$proc.WaitForExit()} }
