param([string]$Server='https://nanami.tail70150.ts.net:8443')
$ErrorActionPreference='Stop'
if(([uri]$Server).Scheme -ne 'https'){throw 'HTTPS required'}
$base="$Server/api/v1"
$features=Invoke-RestMethod "$base/features" -NoProxy
if(!$features.native -or !$features.gateway){throw 'Wrong service'}
$url="$base/gateway"
function Get-NativeHeader([string]$role){
    $file=Join-Path $PSScriptRoot "../reports/deploy/ubuntu-$role.xml"
    return @{Authorization='Bearer '+(Import-Clixml $file).GetNetworkCredential().Password}
}
$reader=Get-NativeHeader reader
$operator=Get-NativeHeader operator
if((Invoke-WebRequest "$url/access" -NoProxy -SkipHttpErrorCheck).StatusCode -ne 401){throw 'Missing auth'}
if((Invoke-RestMethod "$url/access" -Headers $reader -NoProxy).execute){throw 'Reader has write access'}
if(!(Invoke-RestMethod "$url/access" -Headers $operator -NoProxy).execute){throw 'Operator denied'}
if(!(Invoke-RestMethod "$url/health" -Headers $reader -NoProxy).device.local){throw 'Agent unavailable'}
$history=Invoke-RestMethod "$url/runs" -NoProxy -Headers $reader
"PASS native HTTPS, roles, agent and $($history.Count) reports"
