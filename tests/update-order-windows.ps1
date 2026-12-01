$ErrorActionPreference = "Stop"
$kit = Split-Path -Parent $PSScriptRoot
$temporaryRoot = [IO.Path]::GetFullPath([IO.Path]::GetTempPath())
$workspace = Join-Path $temporaryRoot ("ai-monitor-update-order-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $workspace | Out-Null
try {
  foreach ($result in @(0, 1)) {
    $install = Join-Path $workspace "client-$result"
    & (Join-Path $kit "scripts/windows/install-client.ps1") -InstallDir $install -NoStart -SkipDockerLogin *> $null
    Add-Content -LiteralPath (Join-Path $install ".env") -Value "UPDATE_CHECK_USER=test-reader`nUPDATE_CHECK_TOKEN=test-token"
    $global:UpdateOrderCalls = [Collections.Generic.List[string]]::new()
    $global:UpdateOrderMigrationExit = $result
    function global:docker {
      $DockerArguments = $args
      $command = $DockerArguments -join " "
      $global:UpdateOrderCalls.Add($command)
      $global:LASTEXITCODE = 0
      if ($command -like "info --format *") { return "linux|amd64" }
      if ($command -like "image inspect *ghcr.io/jimmindev/ai-deep-monitor-v2-api:*") { return ('["ghcr.io/jimmindev/ai-deep-monitor-v2-api@sha256:' + ('a' * 64) + '"]') }
      if ($command -like "image inspect *ghcr.io/jimmindev/ai-deep-monitor-v2-frontend:*") { return ('["ghcr.io/jimmindev/ai-deep-monitor-v2-frontend@sha256:' + ('b' * 64) + '"]') }
      if ($command -like "*run --rm --no-deps api alembic upgrade head*") {
        $global:LASTEXITCODE = $global:UpdateOrderMigrationExit
      }
    }
    $failed = $false
    try {
      & (Join-Path $kit "scripts/windows/update-client.ps1") -InstallDir $install -AppVersion v0.1.99 -Yes -SkipBackup -SkipAgentInstall -SkipDockerLogin -SkipKitRefresh -LlamaProfile cpu *> $null
    } catch {
      $failed = $true
      if ($_.Exception.Message -notmatch "La migration a echoue") { throw }
    } finally {
      Remove-Item -LiteralPath Function:\global:docker
    }
    $calls = @($global:UpdateOrderCalls)
    $migration = -1
    $api = -1
    $collection = -1
    $start = -1
    for ($i = 0; $i -lt $calls.Count; $i++) {
      if ($calls[$i] -like "*run --rm --no-deps api alembic upgrade head*") { $migration = $i }
      if ($calls[$i] -match " up -d --pull never --wait --wait-timeout 300 api$") { $api = $i }
      if ($calls[$i] -match " up -d --no-deps --force-recreate --pull never --wait --wait-timeout 300 collector discovery-worker$") { $collection = $i }
      if ($calls[$i] -match " up -d --pull never$") { $start = $i }
    }
    if ($migration -lt 0) { throw "Migration not executed" }
    $envText = Get-Content -LiteralPath (Join-Path $install ".env") -Raw
    if ($result -eq 0) {
      if ($failed -or $api -le $migration -or $collection -le $api -or $start -le $collection -or $envText -notmatch "APP_VERSION=v0.1.99") { throw "Invalid successful update order" }
    } else {
      if (-not $failed -or $api -ne -1 -or $collection -ne -1 -or $start -ne -1 -or $envText -match "APP_VERSION=v0.1.99") { throw "Failed migration restarted services or changed version" }
    }
    if ($result -eq 0) {
      function global:docker {
        $DockerArguments = $args
        $command = $DockerArguments -join " "
        $global:UpdateOrderCalls.Add($command)
        $global:LASTEXITCODE = 0
        if ($command -like "info --format *") { return "linux|amd64" }
        if ($command -like "image inspect *ghcr.io/jimmindev/ai-deep-monitor-v2-api:*") { return ('["ghcr.io/jimmindev/ai-deep-monitor-v2-api@sha256:' + ('a' * 64) + '"]') }
        if ($command -like "image inspect *ghcr.io/jimmindev/ai-deep-monitor-v2-frontend:*") { return ('["ghcr.io/jimmindev/ai-deep-monitor-v2-frontend@sha256:' + ('b' * 64) + '"]') }
      }
      try {
        & (Join-Path $kit "scripts/windows/update-client.ps1") -InstallDir $install -AppVersion v0.1.99 -Yes -SkipBackup -SkipAgentInstall -SkipDockerLogin -SkipKitRefresh *> $null
      } finally {
        Remove-Item -LiteralPath Function:\global:docker
      }
      $migrations = @($global:UpdateOrderCalls | Where-Object { $_ -like "*run --rm --no-deps api alembic upgrade head*" })
      $pulls = @($global:UpdateOrderCalls | Where-Object { $_ -match " pull$" })
      $collectionRestarts = @($global:UpdateOrderCalls | Where-Object { $_ -match " --force-recreate --pull never --wait --wait-timeout 300 collector discovery-worker$" })
      if ($migrations.Count -ne 2 -or $pulls.Count -ne 2 -or $collectionRestarts.Count -ne 2) { throw "Same-version update skipped the published patch" }
      Write-Output "WINDOWS_SAME_VERSION_REFRESH_OK"
    }
    Write-Output "WINDOWS_UPDATE_ORDER_OK migration_exit=$result"
  }
} finally {
  $resolvedWorkspace = [IO.Path]::GetFullPath($workspace)
  if (-not $resolvedWorkspace.StartsWith($temporaryRoot, [StringComparison]::OrdinalIgnoreCase)) { throw "Unsafe cleanup path" }
  Remove-Item -LiteralPath $resolvedWorkspace -Recurse -Force
  Remove-Variable UpdateOrderCalls, UpdateOrderMigrationExit -Scope Global -ErrorAction SilentlyContinue
}

# The intentionally failed Docker call must not become the CI process result.
$global:LASTEXITCODE = 0
