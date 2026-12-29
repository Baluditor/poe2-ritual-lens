# Install the pinned release tool in a disposable directory.
param([Parameter(Mandatory)][string]$Destination)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$ProgressPreference = 'SilentlyContinue'
$base = [IO.Path]::GetFullPath($Destination)
New-Item -ItemType Directory -Path $base -Force | Out-Null
dotnet tool install vpk --tool-path "$base/tools" --version 1.2.161 --add-source https://api.nuget.org/v3/index.json
