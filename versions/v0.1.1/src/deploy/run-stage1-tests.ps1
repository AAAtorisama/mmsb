[CmdletBinding()]
param(
  [string]$Python = "",
  [string]$Bash = ""
)
$ErrorActionPreference = "Continue"
$root = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot ".."))
$evidence = Join-Path $root "docs/reports/stage-01"
if ([string]::IsNullOrWhiteSpace($Python)) { $Python = Join-Path $root ".venv-stage1/Scripts/python.exe" }
if ([string]::IsNullOrWhiteSpace($Bash)) { $Bash = "C:\Program Files\Git\bin\bash.exe" }
if (-not (Test-Path $python)) { throw "Test Python not found: $python" }
if (-not (Test-Path $bash)) { throw "Git Bash not found: $bash" }
New-Item -ItemType Directory -Force $evidence | Out-Null

Push-Location (Join-Path $root "server")
try {
  & $python -m pytest tests -q *>&1 | Tee-Object -FilePath (Join-Path $evidence "backend-pytest.txt")
  if ($LASTEXITCODE -ne 0) { throw "Backend pytest failed." }
  & $python -m pip check *>&1 | Tee-Object -FilePath (Join-Path $evidence "pip-check.txt")
  if ($LASTEXITCODE -ne 0) { throw "pip check failed." }
} finally {
  Pop-Location
}

Push-Location $root
try {
  & $python -m unittest discover -s tests/packaging -v *>&1 |
    Tee-Object -FilePath (Join-Path $evidence "packaging-unittest.txt")
  if ($LASTEXITCODE -ne 0) { throw "Packaging unittest failed." }
  & $bash (Join-Path $root "tests/packaging/check-scripts.sh") *>&1 |
    Tee-Object -FilePath (Join-Path $evidence "shell-syntax.txt")
  if ($LASTEXITCODE -ne 0) { throw "Shell syntax checks failed." }
  & $bash (Join-Path $root "tests/packaging/test-lifecycle.sh") *>&1 |
    Tee-Object -FilePath (Join-Path $evidence "lifecycle-test.txt")
  if ($LASTEXITCODE -ne 0) { throw "Lifecycle regression failed." }
  & $bash (Join-Path $root "tests/packaging/test-other-lifecycle.sh") *>&1 |
    Tee-Object -FilePath (Join-Path $evidence "other-lifecycle-test.txt")
  if ($LASTEXITCODE -ne 0) { throw "Install/upgrade/uninstall regression failed." }
} finally {
  Pop-Location
}
foreach ($name in @("backend-pytest.txt", "pip-check.txt", "packaging-unittest.txt", "shell-syntax.txt", "lifecycle-test.txt", "other-lifecycle-test.txt")) {
  $path = Join-Path $evidence $name
  if (Test-Path $path) {
    $content = Get-Content -Raw $path
    [IO.File]::WriteAllText($path, $content, [Text.UTF8Encoding]::new($false))
  }
}
Write-Output "All stage-01 local tests completed. Evidence: $evidence"
