#!/usr/bin/env bash

set -Eeuo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=client-common.sh
source "${SCRIPT_DIR}/client-common.sh"

KIT_ROOT="$SCRIPT_DIR"
[[ -f "${SCRIPT_DIR}/../../ai-deep-monitor.sh" ]] && KIT_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"

kit_source() {
  local name="$1"
  local candidate
  for candidate in \
    "${SCRIPT_DIR}/${name}" \
    "${SCRIPT_DIR}/../windows/${name}" \
    "${KIT_ROOT}/${name}" \
    "${KIT_ROOT}/scripts/${name}" \
    "${KIT_ROOT}/deploy/${name}"; do
    [[ -f "$candidate" ]] && { printf '%s\n' "$candidate"; return 0; }
  done
  if [[ "$name" == "README_CLIENT.md" && -f "${KIT_ROOT}/docs/installation.md" ]]; then
    printf '%s\n' "${KIT_ROOT}/docs/installation.md"
    return 0
  fi
  return 1
}

sync_host_terminal_agent() {
  local source_dir="${KIT_ROOT}/host_terminal_agent"
  local target_dir="${INSTALL_DIR}/host_terminal_agent"
  local file
  [[ -d "$source_dir" ]] || return 0
  [[ "$(cd "$source_dir" && pwd)" == "$(mkdir -p "$target_dir" && cd "$target_dir" && pwd)" ]] && return 0
  for file in agent.py time_helper.py terminal_policy.py install_linux_service.sh uninstall_linux_service.sh install_windows_task.ps1 uninstall_windows_task.ps1 README.md; do
    [[ -f "${source_dir}/${file}" ]] && cp -f "${source_dir}/${file}" "${target_dir}/${file}"
  done
  chmod +x "${target_dir}"/*.sh 2>/dev/null || true
}

sync_host_storage_agent() {
  local source_dir="${KIT_ROOT}/host_storage_agent"
  local target_dir="${INSTALL_DIR}/host_storage_agent"
  [[ -d "$source_dir" ]] || return 0
  mkdir -p "$target_dir"
  for file in auto_mount.py locations.py install_linux_service.sh; do
    [[ -f "${source_dir}/${file}" && "${source_dir}/${file}" != "${target_dir}/${file}" ]] && cp -f "${source_dir}/${file}" "${target_dir}/${file}"
  done
  chmod +x "${target_dir}"/*.sh 2>/dev/null || true
}

install_host_terminal_agent() {
  local repair_script="${INSTALL_DIR}/repair-terminal.sh"
  [[ -x "$repair_script" ]] || die "Outil de reparation du terminal absent: ${repair_script}"
  "$repair_script" --install-dir "$INSTALL_DIR"
}

INSTALL_DIR="${HOME}/ai-deep-monitor-v2"
APP_VERSION="$DEFAULT_APP_VERSION"
GITHUB_OWNER="jimmindev"
FRONTEND_PORT=8182
API_PORT=8012
CORS_ORIGINS=""
SKIP_DOCKER_LOGIN=false
STRICT_PORTS=false
NO_START=false
LLAMA_PROFILE=""
REQUIRE_GPU=false
REDETECT_LLAMA_RUNTIME=false

usage() {
  cat <<'EOF'
Usage: ./install-client.sh [options]

Options:
  --install-dir CHEMIN       Dossier cible (defaut: ~/ai-deep-monitor)
  --app-version VERSION      Version applicative (defaut: v2.0.0)
  --github-owner NOM         Proprietaire des images GHCR
  --frontend-port PORT       Port web souhaite (auto: 8182 puis 8183)
  --api-port PORT            Port API souhaite
  --cors-origins URLS        Origines CORS separees par des virgules
  --skip-docker-login        Tests uniquement; exige aussi --no-start
  --strict-ports             Echouer si un port demande est occupe
  --llama-profile PROFIL     auto, cpu, nvidia ou jetson
  --require-gpu              Echouer au lieu de revenir sur CPU
  --redetect-llama-runtime   Ignorer le profil materiel memorise
  --no-start                 Preparer les fichiers sans Docker
  -h, --help                 Afficher cette aide
EOF
}

while (($#)); do
  case "$1" in
    --install-dir) INSTALL_DIR="$2"; shift 2 ;;
    --app-version) APP_VERSION="$2"; shift 2 ;;
    --github-owner) GITHUB_OWNER="$2"; shift 2 ;;
    --frontend-port) FRONTEND_PORT="$2"; shift 2 ;;
    --api-port) API_PORT="$2"; shift 2 ;;
    --cors-origins) CORS_ORIGINS="$2"; shift 2 ;;
    --skip-docker-login) SKIP_DOCKER_LOGIN=true; shift ;;
    --strict-ports) STRICT_PORTS=true; shift ;;
    --llama-profile) LLAMA_PROFILE="${2,,}"; shift 2 ;;
    --require-gpu) REQUIRE_GPU=true; shift ;;
    --redetect-llama-runtime) REDETECT_LLAMA_RUNTIME=true; shift ;;
    --no-start) NO_START=true; shift ;;
    -h|--help) usage; exit 0 ;;
    *) die "Option inconnue: $1" ;;
  esac
done

[[ -z "$LLAMA_PROFILE" || "$LLAMA_PROFILE" =~ ^(auto|cpu|nvidia|jetson)$ ]] ||
  die "Profil llama.cpp invalide: ${LLAMA_PROFILE}"
[[ "$SKIP_DOCKER_LOGIN" == "false" || "$NO_START" == "true" ]] ||
  die "--skip-docker-login est reserve a la preparation sans demarrage et exige --no-start. Une installation reelle doit s'authentifier sur GHCR."

[[ "$FRONTEND_PORT" =~ ^[0-9]+$ ]] || die "Port frontend invalide."
[[ "$API_PORT" =~ ^[0-9]+$ ]] || die "Port API invalide."
compose_source="$(kit_source docker-compose.release.yml)" ||
  die "docker-compose.release.yml introuvable."

mkdir -p "$INSTALL_DIR"
INSTALL_DIR="$(cd "$INSTALL_DIR" && pwd)"
ENV_FILE="${INSTALL_DIR}/.env"
if [[ -f "$ENV_FILE" && "$(read_env_value "$ENV_FILE" AI_DEEP_MONITOR_EDITION)" != v2 ]]; then
  die "Ce dossier contient une installation hors canal V2. Choisissez un dossier V2 distinct."
fi
check_env_file_permissions "$ENV_FILE"
COMPOSE_FILE="${INSTALL_DIR}/docker-compose.release.yml"
PROJECT_NAME="$(project_name_from_dir "$INSTALL_DIR")"

kit_files=(
  repair_update_access.py
  docker-compose.release.yml
  docker-compose.linux-host-storage.yml
  docker-compose.dhcp.yml
  dhcp/Dockerfile
  dhcp/bootstrap.sh
  dhcp/README.md
  docker-compose.accel.nvidia.yml
  docker-compose.accel.jetson.yml
  Dockerfile.llama-cuda
  client-common.sh
  client-platform.ps1
  ai-deep-monitor.sh
  ai-deep-monitor.ps1
  install-client.sh
  check-update.sh
  update-client.sh
  backup-client.sh
  backup-maintenance.sh
  restore-client.sh
  uninstall-client.sh
  repair-terminal.sh
  verify-llama-gpu.sh
  verify-images.sh
  verify-images.ps1
  signing-policy.json
  install-client.ps1
  check-update.ps1
  update-client.ps1
  backup-client.ps1
  backup-maintenance.ps1
  restore-client.ps1
  uninstall-client.ps1
  repair-terminal.ps1
  AI-Deep-Monitor.cmd
  README_CLIENT.md
)

for file in "${kit_files[@]}"; do
  source_file="$(kit_source "$file" || true)"
  [[ -n "$source_file" ]] || continue
  if [[ "$(cd "$(dirname "$source_file")" && pwd)/$(basename "$source_file")" != "${INSTALL_DIR}/${file}" ]]; then
    mkdir -p "$(dirname "${INSTALL_DIR}/${file}")"
    cp -f "$source_file" "${INSTALL_DIR}/${file}"
  fi
done
rm -f -- "${INSTALL_DIR}/VERSION"
chmod +x "${INSTALL_DIR}"/*.sh 2>/dev/null || true
sync_host_terminal_agent
sync_host_storage_agent

existing_env=false
[[ -f "$ENV_FILE" ]] && existing_env=true
existing_volumes=""
requested_frontend_port="$FRONTEND_PORT"
requested_api_port="$API_PORT"

if [[ "$NO_START" == "true" ]]; then
  detect_host_platform
else
  ensure_docker
  existing_volumes="$(existing_data_volumes "$PROJECT_NAME")"
fi

if [[ "$existing_env" == "false" && -n "$existing_volumes" ]]; then
  die "Des volumes AI Deep Monitor existent mais .env est absent. Restaurez l'ancien .env ou utilisez la desinstallation complete. Volumes: $(tr '\n' ' ' <<<"$existing_volumes")"
fi

if [[ "$existing_env" == "true" ]]; then
  FRONTEND_PORT="$(read_env_value "$ENV_FILE" FRONTEND_PORT)"
  API_PORT="$(read_env_value "$ENV_FILE" API_PORT)"
  FRONTEND_PORT="${FRONTEND_PORT:-8182}"
  API_PORT="${API_PORT:-8012}"
  requested_frontend_port="$FRONTEND_PORT"
  requested_api_port="$API_PORT"
  [[ -n "$CORS_ORIGINS" ]] || CORS_ORIGINS="$(read_env_value "$ENV_FILE" CORS_ORIGINS)"
  remove_env_value "$ENV_FILE" KIT_VERSION
  write_env_value "$ENV_FILE" DOCKER_PLATFORM "$DOCKER_PLATFORM"
  log "Installation existante detectee: configuration et volumes conserves."
fi

selected_port="$(select_runtime_port "$FRONTEND_PORT" 8183 "$PROJECT_NAME")"
if [[ "$selected_port" != "$FRONTEND_PORT" ]]; then
  [[ "$STRICT_PORTS" == "false" ]] ||
    die "Le port frontend ${FRONTEND_PORT} est occupe par $(describe_port_owner "$FRONTEND_PORT")."
  log "Port frontend ${FRONTEND_PORT} occupe par $(describe_port_owner "$FRONTEND_PORT"); ${selected_port} selectionne."
  FRONTEND_PORT="$selected_port"
fi

selected_port="$(select_runtime_port "$API_PORT" 8013 "$PROJECT_NAME" "$FRONTEND_PORT")"
if [[ "$selected_port" != "$API_PORT" ]]; then
  [[ "$STRICT_PORTS" == "false" ]] ||
    die "Le port API ${API_PORT} est occupe par $(describe_port_owner "$API_PORT")."
  log "Port API ${API_PORT} occupe par $(describe_port_owner "$API_PORT"); ${selected_port} selectionne."
  API_PORT="$selected_port"
fi

if [[ "$existing_env" == "true" ]]; then
  if [[ "$FRONTEND_PORT" != "$requested_frontend_port" || "$API_PORT" != "$requested_api_port" ]]; then
    write_env_value "$ENV_FILE" FRONTEND_PORT "$FRONTEND_PORT"
    write_env_value "$ENV_FILE" API_PORT "$API_PORT"
    if [[ "$CORS_ORIGINS" =~ ^http://localhost(:[0-9]+)?$ ]]; then
      CORS_ORIGINS="http://localhost"
      [[ "$FRONTEND_PORT" == "80" ]] || CORS_ORIGINS="http://localhost:${FRONTEND_PORT}"
      write_env_value "$ENV_FILE" CORS_ORIGINS "$CORS_ORIGINS"
    fi
    log "Configuration des ports actualisee sans modifier les volumes."
  fi
else

  if [[ -z "$CORS_ORIGINS" ]]; then
    CORS_ORIGINS="http://localhost"
    [[ "$FRONTEND_PORT" == "80" ]] || CORS_ORIGINS="http://localhost:${FRONTEND_PORT}"
  fi

  auth_secret="$(new_secret)"
  GENERATED_BOOTSTRAP_PASSWORD="Adm1-$(new_secret)"
  (umask 077; cat >"$ENV_FILE") <<EOF
GITHUB_OWNER=${GITHUB_OWNER}
GITHUB_REPOSITORY_NAME=ai-deep-monitor
APP_VERSION=${APP_VERSION}
APP_CHANNEL=stable
DOCKER_PLATFORM=${DOCKER_PLATFORM}
AI_DEEP_MONITOR_EDITION=v2
UPDATE_CHECK_ENABLED=true
UPDATE_CHECK_CHANNEL=stable
UPDATE_CHECK_BRANCH=develop-v2
UPDATE_CHECK_USER=
UPDATE_CHECK_TOKEN=

LLAMA_CPP_RUNTIME_PROFILE=auto
LLAMA_CPP_PROFILE_SOURCE=auto
LLAMA_CPP_IMAGE=ghcr.io/ggml-org/llama.cpp:server@sha256:fcca4dac388066ca93db561751e8caf5fc7d46d9df5f00a7422026db68468e31
LLAMA_CPP_HF_REPO=bartowski/Llama-3.2-3B-Instruct-GGUF:Q4_K_M
LLAMA_CPP_MODEL=Llama-3.2-3B-Instruct-Q4_K_M
LLAMA_CPP_TEMPERATURE=0.2
LLAMA_CPP_MAX_TOKENS=512
LLAMA_CPP_TIMEOUT_SECONDS=300
LLAMA_CPP_CONTEXT_SIZE=8192
LLAMA_CPP_PARALLEL=2
LLAMA_CPP_GPU_LAYERS=0
LLAMA_CPP_ACCELERATOR=cpu
LLAMA_CPP_FLASH_ATTN=off
LLAMA_CPP_AUTO_BUILD_CUDA=true
NVIDIA_VISIBLE_DEVICES=all

MYSQL_IMAGE=mysql:8.4.13@sha256:a81d043930e51745522bd5c430961cf8286f0a23f0a9a2a6e0108f7ea71b0902
MYSQL_ROOT_PASSWORD=$(new_secret)
MYSQL_DATABASE=ai_monitor_prod
MYSQL_USER=ai_user
MYSQL_PASSWORD=$(new_secret)

AUTH_SECRET_KEY=${auth_secret}
AUTH_BOOTSTRAP_USERNAME=admin
AUTH_BOOTSTRAP_PASSWORD=${GENERATED_BOOTSTRAP_PASSWORD}
AUTH_BOOTSTRAP_DISPLAY_PENDING=true
AUTH_ACCESS_TOKEN_MINUTES=15
AUTH_REFRESH_TOKEN_DAYS=7
AUTH_MAX_FAILED_ATTEMPTS=5
AUTH_LOCK_MINUTES=15
AUTH_COOKIE_SECURE=false
AUTH_COOKIE_SAMESITE=lax

TELEMETRY_RAW_RETENTION_DAYS=7
TELEMETRY_ROLLUP_RETENTION_DAYS=365

CORS_ORIGINS=${CORS_ORIGINS}

FRONTEND_PORT=${FRONTEND_PORT}
API_PORT=${API_PORT}
EOF
  protect_env_file "$ENV_FILE" || die "Impossible de proteger .env."
  log "Configuration creee dans ${ENV_FILE}."
fi

ensure_auth_config "$ENV_FILE"
ensure_llama_cpp_config "$ENV_FILE"
[[ -n "$(read_env_value "$ENV_FILE" HOST_TERMINAL_QUEUE_GID)" ]] ||
  write_env_value "$ENV_FILE" HOST_TERMINAL_QUEUE_GID 10003
[[ -n "$(read_env_value "$ENV_FILE" TERMINAL_SESSION_TTL_SECONDS)" ]] ||
  write_env_value "$ENV_FILE" TERMINAL_SESSION_TTL_SECONDS 300
[[ -n "$(read_env_value "$ENV_FILE" TERMINAL_POLICY_ADMIN_PASSWORD)" ]] ||
  write_env_value "$ENV_FILE" TERMINAL_POLICY_ADMIN_PASSWORD "$(new_secret)"
if [[ "$AUTH_CONFIG_CHANGED" == "true" && "$existing_env" == "true" ]]; then
  log "Configuration d'authentification reparee; les donnees et comptes existants sont conserves."
fi
if [[ "$LLAMA_CPP_CONFIG_CHANGED" == "true" && "$existing_env" == "true" ]]; then
  log "Configuration migree vers le runtime llama.cpp adaptatif; les donnees applicatives sont conservees."
fi

if [[ "$(read_env_value "$ENV_FILE" AUTH_BOOTSTRAP_DISPLAY_PENDING)" == true ]]; then
  GENERATED_BOOTSTRAP_PASSWORD="$(read_env_value "$ENV_FILE" AUTH_BOOTSTRAP_PASSWORD)"
fi

if [[ "$NO_START" == "true" ]]; then
  if [[ -n "$LLAMA_PROFILE" ]]; then
    write_env_value "$ENV_FILE" LLAMA_CPP_RUNTIME_PROFILE "$LLAMA_PROFILE"
    write_env_value "$ENV_FILE" LLAMA_CPP_PROFILE_SOURCE manual
  fi
  log "Installation preparee sans lancement Docker pour ${DOCKER_PLATFORM}."
  print_bootstrap_credentials
  exit 0
fi

require_command curl
install_host_terminal_agent
configure_sudo
run_root bash "${INSTALL_DIR}/host_storage_agent/install_linux_service.sh" --no-recreate
configure_llama_cpp_runtime "$ENV_FILE" "$LLAMA_PROFILE" "$REQUIRE_GPU" "$REDETECT_LLAMA_RUNTIME"
compose_runtime_exec "$PROJECT_NAME" "$COMPOSE_FILE" "$ENV_FILE" config --quiet
[[ -z "$existing_volumes" ]] || log "Volumes existants reutilises."

if [[ "$SKIP_DOCKER_LOGIN" == "false" ]]; then
  printf 'Utilisateur GitHub: '
  read -r github_user
  printf 'Token GitHub avec read:packages: '
  read -r -s github_token
  printf '\n'
  [[ -n "$github_user" && -n "$github_token" ]] || die "Identifiants GHCR incomplets."
  log "Verification de l'acces aux deux images privees..."
  validate_private_images_access "$GITHUB_OWNER" "$APP_VERSION" "$github_user" "$github_token"
  docker_registry_login ghcr.io "$github_user" "$github_token"
  write_env_value "$ENV_FILE" UPDATE_CHECK_ENABLED true
  write_env_value "$ENV_FILE" UPDATE_CHECK_USER "$github_user"
  write_env_value "$ENV_FILE" UPDATE_CHECK_TOKEN "$github_token"
  unset github_token
fi

log "Telechargement des images Docker..."
compose_runtime_pull "$PROJECT_NAME" "$COMPOSE_FILE" "$ENV_FILE"
AI_MONITOR_COSIGN_DOCKER_SUDO="$(( ${#DOCKER_CMD[@]} > 1 ))" \
GHCR_USER="$(read_env_value "$ENV_FILE" UPDATE_CHECK_USER)" \
GHCR_TOKEN="$(read_env_value "$ENV_FILE" UPDATE_CHECK_TOKEN)" \
  "${INSTALL_DIR}/verify-images.sh" "$GITHUB_OWNER" "$APP_VERSION" ||
  die "La vÃ©rification Cosign des images a Ã©chouÃ©. Installation interrompue."
if ! compose_runtime_exec "$PROJECT_NAME" "$COMPOSE_FILE" "$ENV_FILE" up -d; then
  show_startup_diagnostics "$PROJECT_NAME" "$COMPOSE_FILE" "$ENV_FILE"
  die "Le stack Docker n'a pas demarre correctement. Le diagnostic ci-dessus indique le service bloque."
fi

if ! wait_for_container ai-monitor-client-v2-api 300; then
  show_startup_diagnostics "$PROJECT_NAME" "$COMPOSE_FILE" "$ENV_FILE"
  die "L'API n'est pas devenue operationnelle. Le diagnostic ci-dessus indique le service bloque."
fi

log "Installation terminee."
print_bootstrap_credentials
if [[ -n "$GENERATED_BOOTSTRAP_PASSWORD" ]]; then
  remove_env_value "$ENV_FILE" AUTH_BOOTSTRAP_DISPLAY_PENDING
else
  log "Configuration existante conservee. Pour une installation initiale reprise, consultez AUTH_BOOTSTRAP_PASSWORD dans ${ENV_FILE}."
  log "Si le mot de passe du compte a deja ete change, utilisez le mot de passe actuel."
fi
printf 'Frontend  : http://localhost'
[[ "$FRONTEND_PORT" == "80" ]] || printf ':%s' "$FRONTEND_PORT"
printf '\nAPI health: http://localhost:%s/health\n' "$API_PORT"
