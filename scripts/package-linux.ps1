#Requires -Version 7.2
$ErrorActionPreference='Stop'
Push-Location (Split-Path $PSScriptRoot)
try {
    $out="reports/native-$([guid]::NewGuid().ToString('N'))"
    npm --prefix src/RelaxNetLab.Web ci
    if ($LASTEXITCODE) {throw 'npm ci failed'}
    npm --prefix src/RelaxNetLab.Web run build
    if ($LASTEXITCODE) {throw 'Web build failed'}
    foreach($part in 'Api','Cli'){
        dotnet publish "src/RelaxNetLab.$part" -c Release -r linux-x64 --self-contained true -o "$out/$($part.ToLowerInvariant())"
        if ($LASTEXITCODE) {throw 'Publish failed'}
    }
    New-Item -ItemType Directory -Force "$out/agent/scenarios" | Out-Null
    Copy-Item src/RelaxNetLab.Linux/*.py "$out/agent/"
    Copy-Item scenarios/*.json "$out/agent/scenarios/"
    foreach($file in Get-ChildItem deployment/linux -File){
        [IO.File]::WriteAllText((Join-Path (Resolve-Path $out).Path $file.Name),[IO.File]::ReadAllText($file.FullName).Replace("`r`n","`n"))
    }
    tar -czf "$out.tar.gz" -C $out .
    if ($LASTEXITCODE){throw 'Packaging failed'}
    Get-FileHash "$out.tar.gz"
} finally {Pop-Location}
