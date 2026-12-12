$ErrorActionPreference='Stop'
$base='http://127.0.0.1:5187'
$proc=Start-Process dotnet -ArgumentList 'src/RelaxNetLab.Api/bin/Debug/net11.0/RelaxNetLab.Api.dll' -PassThru -WindowStyle Hidden
try {
 Start-Sleep -Milliseconds 1000
 if($proc.HasExited){throw 'Server startup failed'}
 node src/RelaxNetLab.Web/layout-check.mjs
 if($LASTEXITCODE){throw "Layout check failed"}
 node src/RelaxNetLab.Web/check.mjs
 if($LASTEXITCODE){throw 'Web check failed'}
} finally { if(!$proc.HasExited){$proc.Kill();$proc.WaitForExit()} }
