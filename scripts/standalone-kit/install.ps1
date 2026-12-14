[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('apc', 'claude')]
    [string]$Kit,
    [ValidateSet('install', 'check', 'update')]
    [string]$Action = 'install'
)

$ErrorActionPreference = 'Stop'

function Refresh-Path {
    $env:Path += ';' + [Environment]::GetEnvironmentVariable('Path', 'Machine')
    $env:Path += ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
}

function Install-WinGetPackage([string]$Package) {
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        throw 'Installez App Installer depuis Microsoft Store pour disposer de WinGet.'
    }
    winget install --id $Package --exact --source winget --accept-source-agreements --accept-package-agreements
    if ($LASTEXITCODE -ne 0) { throw "Installation WinGet impossible : $Package." }
    Refresh-Path
}

Refresh-Path
$pythonReady = $false
if (Get-Command py -ErrorAction SilentlyContinue) {
    py -0p | Select-String '^\s*-(?:V:)?3\.12(?:-|\s)' | ForEach-Object { $pythonReady = $true }
}
if (-not $pythonReady) { Install-WinGetPackage 'Python.Python.3.12' }

$folder = if ($Kit -eq 'apc') { 'APC-Kit' } else { 'Claude-Ollama-Kit' }
$root = Join-Path $env:LOCALAPPDATA "AI-Deep-Monitor\$folder"
$service = Join-Path $root 'kit_service.py'
if ($Action -eq 'update' -and (Test-Path "$root\service-enabled") -and (Test-Path $service)) {
    py -3.12 $service update
    if ($LASTEXITCODE) { throw 'Echec de la demande de mise a jour.' }
    return
}
if ($Kit -eq 'apc' -and $Action -ne 'check') {
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        throw 'Installez et démarrez Docker Desktop en mode conteneurs Linux avant de lancer le kit APC.'
    }
    $engine = docker info --format '{{.OSType}}'
    if ($LASTEXITCODE -ne 0 -or $engine -ne 'linux') {
        throw 'Ouvrez Docker Desktop en mode conteneurs Linux puis relancez.'
    }
    docker compose version | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Docker Compose est requis pour le kit APC.' }
    if (-not (Get-Command pwsh -ErrorAction SilentlyContinue)) { Install-WinGetPackage 'Microsoft.PowerShell' }
}

$launcher = Join-Path $env:TEMP ('adm-kit-' + [guid]::NewGuid() + '.py')
try {
    $url = 'https://raw.githubusercontent.com/jimmindev/ai-deep-monitor-client-kit-v2/c1e596474ac70c588e9273359f7432f775baa851/scripts/standalone-kit/distribution.py'
    Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $launcher
    if ((Get-FileHash -LiteralPath $launcher -Algorithm SHA256).Hash -ne 'FCB67D0E762A82A055D0760921035FBC9BC2931F8A3EE600F2221A77413DEC6D') {
        throw 'Empreinte du lanceur GHCR incorrecte.'
    }
    py -3.12 $launcher $Kit $Action
    if ($LASTEXITCODE -ne 0) { throw "Le lanceur s'est arrêté avec le code $LASTEXITCODE." }
} finally {
    Remove-Item -LiteralPath $launcher -ErrorAction SilentlyContinue
}
