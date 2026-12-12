$env:RELAXNETLAB_ROOT=(Get-Location).Path
$env:RELAXNETLAB_TOKEN=[Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
$env:RELAXNETLAB_READ_TOKEN=[Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
$ErrorActionPreference='Stop'
$base='http://127.0.0.1:5187'
$proc=Start-Process dotnet -ArgumentList 'src/RelaxNetLab.Api/bin/Debug/net11.0/RelaxNetLab.Api.dll' -PassThru -WindowStyle Hidden
try {
 Start-Sleep -Milliseconds 1000
 if($proc.HasExited){throw 'Server startup failed'}
 node src/RelaxNetLab.Web/gateway-check.mjs
 if($LASTEXITCODE){throw 'Gateway web check failed'}
} finally { if(!$proc.HasExited){$proc.Kill();$proc.WaitForExit()} }
