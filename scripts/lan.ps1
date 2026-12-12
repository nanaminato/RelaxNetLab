param(
    [ValidateSet('probe','desk','rdp')][string]$ProfileName='probe',
    [switch]$CheckOnly,[string]$ViewerDll,
    [ValidateSet('auto','udp')][string]$ViewerMode='auto',
    [ValidateSet('N01','N11','N90')][string]$Scenario='N11'
)
$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot
$config=Import-Clixml (Join-Path $root '.gateway.local.xml')
if ('192.168.1.4' -notin $config.Hosts) { throw 'Missing LAN gateway' }
$mode = if ($CheckOnly) { 'CHECK' } else { $Scenario.ToUpperInvariant() }
$OutputEncoding=[Text.UTF8Encoding]::new($false)
$extra = @(if ($ViewerDll) { (Resolve-Path -LiteralPath $ViewerDll).Path; $ViewerMode })
[Net.NetworkCredential]::new('',$config.Secret).Password |
    python "$PSScriptRoot/lan.py" $config.User $ProfileName.ToLowerInvariant() $mode @extra
if ($LASTEXITCODE) { throw 'LAN test failed' }
