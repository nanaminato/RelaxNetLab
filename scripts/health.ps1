$ErrorActionPreference='Stop'
$config=Import-Clixml (Join-Path (Split-Path $PSScriptRoot) '.gateway.local.xml')
if ('192.168.1.4' -notin $config.Hosts) { throw 'Missing LAN gateway' }
$OutputEncoding=[Text.UTF8Encoding]::new($false)
[Net.NetworkCredential]::new('',$config.Secret).Password |
    python "$PSScriptRoot/health.py" $config.User
if ($LASTEXITCODE) { throw 'Gateway health unavailable' }
