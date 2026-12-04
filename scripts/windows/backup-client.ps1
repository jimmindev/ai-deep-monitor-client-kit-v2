param(
  [string]$InstallDir = "C:\ai-deep-monitor-v2",
  [string]$DestinationDir = ""
)

$ErrorActionPreference = "Stop"

function Require-Command {
  param([string]$Name)
  if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) {
    throw "Commande introuvable: $Name"
  }
}

function Read-DotEnv {
  param([string]$Path)
  $values = @{}
  foreach ($line in Get-Content -LiteralPath $Path) {
    if ($line -match "^\s*#" -or $line -match "^\s*$") { continue }
    if ($line -match "^\s*([^=]+?)\s*=\s*(.*)\s*$") {
      $values[$Matches[1].Trim()] = $Matches[2].Trim().Trim('"').Trim("'")
    }
  }
  return $values
}

function Wait-ForHealthyContainer {
  param(
    [string]$ContainerId,
    [int]$TimeoutSeconds = 120
  )
  $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
  while ((Get-Date) -lt $deadline) {
    $state = (& docker inspect --format "{{.State.Status}}|{{if .State.Health}}{{.State.Health.Status}}{{end}}" $ContainerId 2>$null).Trim()
    if ($state -match "^running\|(healthy)?$") { return }
    if ($state -eq "running|") { return }
    Start-Sleep -Seconds 2
  }
  throw "Le conteneur $ContainerId n'est pas pret apres $TimeoutSeconds secondes."
}

$composePath = Join-Path $InstallDir "docker-compose.release.yml"
$envPath = Join-Path $InstallDir ".env"
if (-not (Test-Path -LiteralPath $composePath)) { throw "Compose introuvable: $composePath" }
if (-not (Test-Path -LiteralPath $envPath)) { throw ".env introuvable: $envPath" }
$platformHelpers = Join-Path $PSScriptRoot "client-platform.ps1"
if (-not (Test-Path -LiteralPath $platformHelpers)) { throw "client-platform.ps1 introuvable." }
. $platformHelpers

Require-Command "docker"
docker version | Out-Null
docker compose version | Out-Null

$envValues = Read-DotEnv -Path $envPath
# Compatibility with an older running agent after its Client Kit refresh.
$stateRoot = if ($env:LOCALAPPDATA) { $env:LOCALAPPDATA } else { $InstallDir }
$legacyDestinations = @(
  (Join-Path $InstallDir ".host-agent-state\update-backups"),
  (Join-Path $stateRoot "AI-Deep-Monitor\HostAgent\update-backups")
)
if ($DestinationDir -and $DestinationDir.TrimEnd('\') -in $legacyDestinations) {
  $DestinationDir = ""
}
$savedDestination = Join-Path $InstallDir "maintenance-backup-destination.txt"
if (-not $DestinationDir -and (Test-Path -LiteralPath $savedDestination -PathType Leaf)) {
  $DestinationDir = (Get-Content -LiteralPath $savedDestination -Raw -Encoding UTF8).Trim()
  if (-not $DestinationDir) { throw "Le chemin de sauvegarde enregistre est vide." }
}
if (-not $DestinationDir) { $DestinationDir = $envValues["MAINTENANCE_BACKUP_UNC"] }
$useDockerVolume = -not $DestinationDir
if (-not $useDockerVolume -and -not $DestinationDir.StartsWith("\\")) {
  throw "Configurez le partage reseau de maintenance dans Configuration > Sauvegardes ou indiquez MAINTENANCE_BACKUP_UNC dans .env."
}
$version = $envValues["APP_VERSION"]
if (-not $version) { $version = "unknown" }

$composeArgs = @("compose") + @(Get-AiMonitorComposeArguments -ComposePath $composePath -EnvPath $envPath)
& docker @composeArgs config --quiet
& docker @composeArgs up -d mysql | Out-Null
$mysqlRows = @(& docker @composeArgs ps -q mysql)
$mysqlContainer = if ($mysqlRows.Count -gt 0) { ([string]$mysqlRows[0]).Trim() } else { "" }
if (-not $mysqlContainer) { throw "Conteneur MySQL introuvable." }
Wait-ForHealthyContainer -ContainerId $mysqlContainer

$timestamp = Get-Date -Format "yyyyMMdd-HHmmss-fff"
$archiveName = "ai-deep-monitor_v2-$version-$timestamp.zip"
$privateRoot = $null
$stagingDir = $null
$archivePath = $null

try {
  if ($useDockerVolume) {
    $labels = & docker inspect --format '{{json .Config.Labels}}' $mysqlContainer
    if ($LASTEXITCODE -ne 0) { throw "Etiquettes Docker de maintenance introuvables." }
    $project = ($labels | ConvertFrom-Json).'com.docker.compose.project'
    if ($LASTEXITCODE -ne 0 -or $project -notmatch '^[a-z0-9][a-z0-9_-]*$') {
      throw "Projet Docker de maintenance introuvable."
    }
    $volumeName = "${project}_maintenance_backups"
    $mysqlImage = & docker inspect --format '{{.Image}}' $mysqlContainer
    if ($LASTEXITCODE -ne 0 -or $mysqlImage -notmatch '^sha256:[a-f0-9]{64}$') {
      throw "Image locale de maintenance introuvable."
    }
    $privateRoot = Join-Path ([IO.Path]::GetTempPath()) ("aidm-v2-backup-" + [guid]::NewGuid().ToString("N"))
    New-Item -ItemType Directory -Path $privateRoot | Out-Null
    Protect-AiMonitorSensitiveFile -Path $privateRoot -Directory
    $DestinationDir = $privateRoot
  }
  $destination = New-Item -ItemType Directory -Force -Path $DestinationDir
  $stagingDir = Join-Path $destination.FullName ".ai-monitor-backup-staging-$timestamp-$PID"
  $archivePath = Join-Path $destination.FullName $archiveName
  New-Item -ItemType Directory -Path $stagingDir | Out-Null
  Write-Host "Sauvegarde MySQL..."
  $containerDump = "/tmp/ai-monitor-$timestamp.sql"
  $dumpCommand = 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysqldump -uroot --single-transaction --routines --triggers --events --hex-blob --default-character-set=utf8mb4 "$MYSQL_DATABASE" > "' + $containerDump + '"'
  & docker exec $mysqlContainer sh -c $dumpCommand
  if ($LASTEXITCODE -ne 0) { throw "Echec du dump MySQL." }
  try {
    & docker cp "${mysqlContainer}:$containerDump" (Join-Path $stagingDir "mysql.sql")
    if ($LASTEXITCODE -ne 0) { throw "Echec de la copie du dump MySQL." }
  } finally {
    & docker exec $mysqlContainer rm -f $containerDump | Out-Null
  }

  $apiRows = @(& docker @composeArgs ps -a -q api)
  $apiContainer = if ($apiRows.Count -gt 0) { ([string]$apiRows[0]).Trim() } else { "" }
  $includedPaths = @()
  if ($apiContainer) {
    foreach ($entry in @(
      @{ Source = "/app/data/."; Target = "api-data" },
      @{ Source = "/app/uploaded_mibs/."; Target = "uploaded-mibs" }
    )) {
      $target = Join-Path $stagingDir $entry.Target
      New-Item -ItemType Directory -Force -Path $target | Out-Null
      & docker cp "${apiContainer}:$($entry.Source)" $target
      if ($LASTEXITCODE -ne 0) { throw "Echec de la copie des donnees V2: $($entry.Target)." }
      $includedPaths += $entry.Target
    }
  } else {
    Write-Warning "Conteneur API absent: seul MySQL sera sauvegarde."
  }

  $dumpHash = (Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $stagingDir "mysql.sql")).Hash
  $manifest = [ordered]@{
    formatVersion = 1
    application = "AI Deep Monitor"
    appVersion = $version
    createdAt = (Get-Date).ToUniversalTime().ToString("o")
    computerName = $env:COMPUTERNAME
    mysqlSha256 = $dumpHash
    includedPaths = $includedPaths
    llamaCppCacheIncluded = $false
    generatedBackupsIncluded = $false
  }
  $manifest | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $stagingDir "manifest.json") -Encoding UTF8

  Compress-Archive -Path (Join-Path $stagingDir "*") -DestinationPath $archivePath -CompressionLevel Fastest
  $backupLocation = $archivePath
  if ($useDockerVolume) {
    $archiveHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $archivePath).Hash.ToLowerInvariant()
    $copyArchive = 'set -eu; umask 077; pending="/backups/$1.partial"; trap ''rm -f -- "$pending"'' EXIT; cp /source.zip "$pending"; printf "%s  %s\n" "$2" "$pending" | sha256sum -c -; mv "$pending" "/backups/$1"'
    ($copyArchive + '; exit 0 #') | docker run --rm -i --network none --mount "type=volume,source=$volumeName,target=/backups" --mount "type=bind,source=$archivePath,target=/source.zip,readonly" --entrypoint sh $mysqlImage -s -- $archiveName $archiveHash
    if ($LASTEXITCODE -ne 0) { throw "Echec de la sauvegarde dans le volume Docker de maintenance." }
    $backupLocation = "docker-volume://$volumeName/$archiveName"
  }
  Write-Host ""
  Write-Host "Sauvegarde terminee: $backupLocation"
  Write-Host "Le cache du modele llama.cpp n'est pas inclus et sera retelcharge si necessaire."
  Write-Host "Les anciennes archives de sauvegarde ne sont pas imbriquees dans cette sauvegarde."
} finally {
  if ($stagingDir -and (Test-Path -LiteralPath $stagingDir)) {
    Remove-Item -LiteralPath $stagingDir -Recurse -Force
  }
  if ($privateRoot) {
    if ($archivePath -and (Test-Path -LiteralPath $archivePath)) { Remove-Item -LiteralPath $archivePath -Force }
    Remove-Item -LiteralPath $privateRoot -Force
  }
}
