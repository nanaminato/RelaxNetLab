param(
    [ValidateSet('baseline','tcp-recovery','congestion','crash','expiry','disconnect','calibrate','N01','N10','N11','N90')][string]$Scenario='baseline',
    [ValidateRange(0,1)][int]$HostIndex=0
)
$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot
$config=Import-Clixml (Join-Path $root '.gateway.local.xml')
if ($config.Secret -isnot [Security.SecureString]) { throw 'Missing encrypted gateway password' }
$target=$config.Hosts[$HostIndex]
if (!$target) { throw 'Unknown gateway' }
$entry=Join-Path $PSScriptRoot 'gateway.py'
$Scenario=$Scenario.ToLowerInvariant()
if ($Scenario -match "^n[0-9]{2}$") { $Scenario=$Scenario.ToUpperInvariant() }
$OutputEncoding=[Text.UTF8Encoding]::new($false)
[Net.NetworkCredential]::new('',$config.Secret).Password | python $entry $target $config.User $Scenario
if ($LASTEXITCODE) { throw "Gateway check failed: $Scenario" }
