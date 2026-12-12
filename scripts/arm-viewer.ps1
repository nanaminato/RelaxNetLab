param(
    [string]$ViewerDll = 'D:\RelaxDesk\src\RelaxDesk.Viewer\bin\Release\net11.0-windows\RelaxDesk.Viewer.dll',
    [ValidateRange(10,300)][int]$WaitSeconds = 120
)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
$viewer = (Resolve-Path -LiteralPath $ViewerDll).Path
$operator = Import-Clixml (Join-Path $root 'reports/deploy/ubuntu-operator.xml')
$operator.GetNetworkCredential().Password | python "$PSScriptRoot/viewer_agent.py" $viewer $WaitSeconds
if ($LASTEXITCODE) { throw 'Viewer test did not complete' }
