# Run on Windows x64 with the .NET 8 SDK. Inno Setup 6 is optional.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string] $Output,
    [string] $BackendBundle,
    [string] $InnoCompiler
)
$ErrorActionPreference = 'Stop'
if (-not [System.OperatingSystem]::IsWindows() -or
    [Runtime.InteropServices.RuntimeInformation]::OSArchitecture -ne 'X64') { throw 'Use PowerShell 7 on Windows x64.' }
if (Test-Path -LiteralPath $Output) { throw 'Use a new release output directory.' }
$Output = (New-Item -ItemType Directory -Path $Output).FullName
$publish = Join-Path $Output 'app'
$project = Join-Path $PSScriptRoot 'RTL-AI-Engine.csproj'
Push-Location -LiteralPath $PSScriptRoot
try {
    if (-not (dotnet --version | Select-String '^8\.0\.4')) { throw 'The .NET 8.0.4xx SDK is required.' }
    & dotnet publish $project -c Release -r win-x64 --self-contained true -o $publish '-p:ContinuousIntegrationBuild=true'
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path (Join-Path $publish 'RTL-AI-Engine.exe'))) { throw 'Windows publish failed.' }
} finally { Pop-Location }
if ($BackendBundle) { Copy-Item -LiteralPath $BackendBundle -Destination $Output }
if ($InnoCompiler) {
    & $InnoCompiler (Join-Path $PSScriptRoot 'Setup.iss') "/DAppSource=$publish" "/O$Output"
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path (Join-Path $Output 'RTL-AI-Engine-Setup.exe'))) { throw 'Installer build failed.' }
}
Compress-Archive -Path (Join-Path $publish '*') -DestinationPath (Join-Path $Output 'RTL-AI-Engine-win-x64.zip')
Get-ChildItem -LiteralPath $Output -File -Recurse | Sort-Object FullName | ForEach-Object {
    $relative = [IO.Path]::GetRelativePath($Output, $_.FullName).Replace('\', '/')
    '{0}  {1}' -f (Get-FileHash -Algorithm SHA256 -LiteralPath $_.FullName).Hash.ToLowerInvariant(), $relative
} | Set-Content -Encoding ascii (Join-Path $Output 'SHA256SUMS')
