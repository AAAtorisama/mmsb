[CmdletBinding()]
param(
  [string]$Fnpack = ".build/tools/fnpack-1.3.4-windows-amd64.exe",
  [string]$Python = "",
  [string]$Key = "",
  [string]$Cert = "",
  [switch]$AllowMissingRuntime,
  [switch]$NoSign
)

$ErrorActionPreference = "Stop"
$root = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot ".."))
$stage = [IO.Path]::GetFullPath((Join-Path $root ".build/fpk"))
$buildRoot = [IO.Path]::GetFullPath((Join-Path $root ".build"))
if (-not $stage.StartsWith($buildRoot + [IO.Path]::DirectorySeparatorChar)) {
  throw "Refusing to clean a directory outside the build root: $stage"
}
if (Test-Path $stage) {
  Remove-Item -Recurse -Force $stage
}
New-Item -ItemType Directory -Force $stage | Out-Null

foreach ($name in @("manifest", "ICON.PNG", "ICON_256.PNG")) {
  Copy-Item (Join-Path $root $name) (Join-Path $stage $name)
}
foreach ($name in @("config", "cmd", "wizard", "app")) {
  Copy-Item -Recurse (Join-Path $root $name) (Join-Path $stage $name)
}

Copy-Item -Recurse (Join-Path $root "server") (Join-Path $stage "app/server")
foreach ($generated in @("tests", ".pytest_cache")) {
  $target = Join-Path $stage "app/server/$generated"
  if (Test-Path $target) { Remove-Item -Recurse -Force $target }
}
Get-ChildItem -Recurse -Directory (Join-Path $stage "app/server") -Filter "__pycache__" |
  Remove-Item -Recurse -Force

$webDist = Join-Path $root "web/dist"
if (Test-Path $webDist) {
  $www = Join-Path $stage "app/www"
  if (Test-Path $www) { Remove-Item -Recurse -Force $www }
  Copy-Item -Recurse $webDist $www
}

$runtime = Join-Path $root "runtime/x86_64"
if (Test-Path (Join-Path $runtime "bin/python3")) {
  Copy-Item -Recurse $runtime (Join-Path $stage "app/runtime")
} elseif (-not $AllowMissingRuntime) {
  throw "Missing runtime/x86_64/bin/python3. A release build requires the private x86_64 runtime; use -AllowMissingRuntime only for skeleton checks."
}

$fnpackPath = [IO.Path]::GetFullPath((Join-Path $root $Fnpack))
if (-not (Test-Path $fnpackPath)) {
  throw "fnpack not found: $fnpackPath"
}
$output = [IO.Path]::GetFullPath((Join-Path $root ".build/output"))
if (-not $output.StartsWith($buildRoot + [IO.Path]::DirectorySeparatorChar)) {
  throw "Refusing to clean packages outside the build root: $output"
}
New-Item -ItemType Directory -Force $output | Out-Null
Get-ChildItem -File $output -Filter "*.fpk" | Remove-Item -Force
Push-Location $output
try {
  $arguments = @("build", "--directory", $stage)
  $buildHelp = (& $fnpackPath build --help 2>&1 | Out-String)
  if ($NoSign) {
    if ($buildHelp -match "--nosign") {
      $arguments += "--nosign"
    } else {
      Write-Warning "This fnpack version has no --nosign flag; using its default local-package behavior."
    }
  } else {
    if ($buildHelp -notmatch "--key" -or $buildHelp -notmatch "--cert") {
      throw "This fnpack version has no signing support. Use a signing-capable fnpack, or use -NoSign only for a skeleton debug build."
    }
    if ([string]::IsNullOrWhiteSpace($Key) -or [string]::IsNullOrWhiteSpace($Cert)) {
      throw "A signed release build requires -Key and -Cert; private key contents are never read or logged by this script."
    }
    $keyPath = $(if ([IO.Path]::IsPathRooted($Key)) { $Key } else { Join-Path $root $Key })
    $certPath = $(if ([IO.Path]::IsPathRooted($Cert)) { $Cert } else { Join-Path $root $Cert })
    if (-not (Test-Path $keyPath) -or -not (Test-Path $certPath)) {
      throw "Signing key or certificate not found."
    }
    $arguments += @("--key", $keyPath, "--cert", $certPath)
  }
  & $fnpackPath @arguments
  if ($LASTEXITCODE -ne 0) { throw "fnpack build failed with exit code $LASTEXITCODE" }
} finally {
  Pop-Location
}
$package = Get-ChildItem -File $output -Filter "*.fpk" | Sort-Object LastWriteTime -Descending | Select-Object -First 1
if ($null -eq $package -or $package.Length -le 0) {
  throw "fnpack returned without producing a non-empty .fpk file."
}
$permissionScript = Join-Path $root "deploy/fpk_permissions.py"
$reportPath = Join-Path $root "docs/reports/stage-01/fpk-content-check.json"
if ([string]::IsNullOrWhiteSpace($Python)) {
  $venvPython = Join-Path $root ".venv-stage1/Scripts/python.exe"
  if (Test-Path $venvPython) {
    $Python = $venvPython
  } else {
    $Python = (Get-Command python -ErrorAction Stop).Source
  }
}
$pythonPath = [IO.Path]::GetFullPath($Python)
# 只做结构与 checksum 校验；改写权限会破坏应用中心校验（曾导致 10111）。
& $pythonPath $permissionScript $package.FullName --structure-check --report $reportPath
if ($LASTEXITCODE -ne 0) { throw "FPK content, checksum and permission verification failed." }
Write-Output "FPK build completed: $($package.FullName)"
$hash = Get-FileHash -Algorithm SHA256 $package.FullName
"$($hash.Hash)  $($package.Name)" | Set-Content -Encoding ascii "$($package.FullName).sha256"
Write-Output "FPK SHA-256: $($hash.Hash)"
if (-not $NoSign) {
  Write-Warning "Signing was requested from fnpack; signature validity and device installation still require verification."
}
if ($AllowMissingRuntime) {
  Write-Warning "This skeleton package has no private runtime and is not release or PKG-09 evidence."
}
if ($NoSign) {
  Write-Warning "This --nosign package is for local debugging only."
}
