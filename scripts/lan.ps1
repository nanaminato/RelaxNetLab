param(
    [ValidateSet('probe','desk','rdp')][string]$ProfileName='probe',
    [switch]$CheckOnly,
    [ValidateSet('N01','N11','N90')][string]$Scenario='N11'
)
$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot
$config=Import-Clixml (Join-Path $root '.gateway.local.xml')
if ('192.168.1.4' -notin $config.Hosts) { throw 'Missing LAN gateway' }
$mode = if ($CheckOnly) { 'CHECK' } else { $Scenario.ToUpperInvariant() }
$OutputEncoding=[Text.UTF8Encoding]::new($false)
[Net.NetworkCredential]::new('',$config.Secret).Password |
    python "$PSScriptRoot/lan.py" $config.User $ProfileName.ToLowerInvariant() $mode
if ($LASTEXITCODE) { throw 'LAN test failed' }
