#Requires -Version 7.2
param([ValidateSet('reader','operator')][string]$CopyToken)
$ErrorActionPreference='Stop'
$site='https://nanami.tail70150.ts.net:8443'
$features=Invoke-RestMethod "$site/api/v1/features" -NoProxy -TimeoutSec 8
if(!$features.native -or !$features.gateway){throw 'Native gateway unavailable'}
if($CopyToken){
    $file=Join-Path $PSScriptRoot "../reports/deploy/ubuntu-$CopyToken.xml"
    $credential=Import-Clixml $file
    Set-Clipboard -Value $credential.GetNetworkCredential().Password
}
$edge=Join-Path ${env:ProgramFiles(x86)} 'Microsoft/Edge/Application/msedge.exe'
$profile=Join-Path $env:LOCALAPPDATA 'RelaxNetLab/Edge'
Start-Process -FilePath $edge -ArgumentList @('--no-first-run','--no-default-browser-check','--no-proxy-server',('--user-data-dir="'+$profile+'"'),('--app='+$site+'/'))
