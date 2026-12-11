#!/usr/bin/env bash

set -Eeuo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=client-common.sh
source "${SCRIPT_DIR}/client-common.sh"

CLIENT_KIT_STAGE_DIR=""
cleanup_client_kit_stage() {
  if [[ -n "$CLIENT_KIT_STAGE_DIR" && -d "$CLIENT_KIT_STAGE_DIR" ]]; then
    rm -rf -- "$CLIENT_KIT_STAGE_DIR"
  fi
}
trap cleanup_client_kit_stage EXIT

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

stage_latest_client_kit() {
  local release_base="${AI_DEEP_MONITOR_CLIENT_KIT_RELEASE_BASE:-https://github.com/jimmindev/ai-deep-monitor-client-kit-v2/releases/download/latest}"
  local archive_name='ai-deep-monitor-client-kit-v2.tar.gz'
  local checksum_name='ai-deep-monitor-client-kit-v2-SHA256.txt'
  local archive_file checksum_file listing_file expected_hash actual_hash entry

  require_command tar
  require_command sha256sum
  CLIENT_KIT_STAGE_DIR="$(mktemp -d -t ai-monitor-kit-refresh-XXXXXX)"
  archive_file="${CLIENT_KIT_STAGE_DIR}/${archive_name}"
  checksum_file="${CLIENT_KIT_STAGE_DIR}/${checksum_name}"
  listing_file="${CLIENT_KIT_STAGE_DIR}/archive.list"

  if [[ -d "$release_base" ]]; then
    cp -f "${release_base}/${archive_name}" "$archive_file"
    cp -f "${release_base}/${checksum_name}" "$checksum_file"
  else
    require_command curl
    curl -fL --retry 3 --retry-delay 2 -o "$archive_file" "${release_base}/${archive_name}"
    curl -fL --retry 3 --retry-delay 2 -o "$checksum_file" "${release_base}/${checksum_name}"
  fi

  expected_hash="$(awk -v file="$archive_name" '{ sub(/\r$/, "", $2); if ($2 == file) { print $1; exit } }' "$checksum_file")"
  [[ "$expected_hash" =~ ^[0-9a-fA-F]{64}$ ]] ||
    die "Somme SHA256 du Client Kit absente ou invalide."
  actual_hash="$(sha256sum "$archive_file" | awk '{ print $1 }')"
  [[ "${actual_hash,,}" == "${expected_hash,,}" ]] ||
    die "L'archive du Client Kit est corrompue ou ne correspond pas a sa somme SHA256."

  tar -tzf "$archive_file" >"$listing_file"
  while IFS= read -r entry; do
    case "$entry" in
      ai-deep-monitor-client-kit-v2|ai-deep-monitor-client-kit-v2/*) ;;
      *) die "Chemin inattendu dans l'archive du Client Kit: ${entry}" ;;
    esac
    case "/${entry}/" in
      */../*|*/./*) die "Chemin dangereux dans l'archive du Client Kit: ${entry}" ;;
    esac
  done <"$listing_file"
  if tar -tvzf "$archive_file" | awk '$1 ~ /^[lh]/ { found=1 } END { exit !found }'; then
    die "Les liens symboliques ou physiques sont refuses dans le Client Kit."
  fi

  tar --no-same-owner --no-same-permissions -xzf "$archive_file" -C "$CLIENT_KIT_STAGE_DIR"
  CLIENT_KIT_STAGE_ROOT="${CLIENT_KIT_STAGE_DIR}/ai-deep-monitor-client-kit-v2"
  [[ -x "${CLIENT_KIT_STAGE_ROOT}/scripts/linux/update-client.sh" ]] ||
    die "Le nouveau script de mise a jour Linux est absent de l'archive."
}

run_latest_client_kit_updater() {
  local status=0
  stage_latest_client_kit
  log "Client Kit latest telecharge et verifie; reprise avec les nouveaux outils."
  "${CLIENT_KIT_STAGE_ROOT}/scripts/linux/update-client.sh" \
    --skip-kit-refresh "${ORIGINAL_ARGS[@]}" || status=$?
  cleanup_client_kit_stage
  CLIENT_KIT_STAGE_DIR=""
  exit "$status"
}

INSTALL_DIR="${HOME}/ai-deep-monitor-v2"
APP_VERSION=""
SKIP_DOCKER_LOGIN=false
SKIP_BACKUP=false
SKIP_AGENT_INSTALL=false
NO_START=false
ASSUME_YES=false
LLAMA_PROFILE=""
REQUIRE_GPU=false
REDETECT_LLAMA_RUNTIME=false
SKIP_KIT_REFRESH=false
REFRESH_KIT_ONLY=false
ORIGINAL_ARGS=("$@")

usage() {
  cat <<'EOF'
Usage: ./update-client.sh [options]
  --install-dir CHEMIN
  --app-version VERSION
  --skip-docker-login
  --skip-backup
  --skip-agent-install
  --skip-kit-refresh        Ne pas telecharger le Client Kit (usage interne/tests)
  --refresh-kit-only        Actualiser uniquement les fichiers d'installation
  --llama-profile PROFIL
  --require-gpu
  --redetect-llama-runtime
  --no-start
  --yes
EOF
}

while (($#)); do
  case "$1" in
    --install-dir) INSTALL_DIR="$2"; shift 2 ;;
    --app-version) APP_VERSION="$2"; shift 2 ;;
    --skip-docker-login) SKIP_DOCKER_LOGIN=true; shift ;;
    --skip-backup) SKIP_BACKUP=true; shift ;;
    --skip-agent-install) SKIP_AGENT_INSTALL=true; shift ;;
    --skip-kit-refresh) SKIP_KIT_REFRESH=true; shift ;;
    --refresh-kit-only) REFRESH_KIT_ONLY=true; shift ;;
    --llama-profile) LLAMA_PROFILE="${2,,}"; shift 2 ;;
    --require-gpu) REQUIRE_GPU=true; shift ;;
    --redetect-llama-runtime) REDETECT_LLAMA_RUNTIME=true; shift ;;
    --no-start) NO_START=true; shift ;;
    --yes) ASSUME_YES=true; shift ;;
    -h|--help) usage; exit 0 ;;
    *) die "Option inconnue: $1" ;;
  esac
done

[[ -z "$LLAMA_PROFILE" || "$LLAMA_PROFILE" =~ ^(auto|cpu|nvidia|jetson)$ ]] ||
  die "Profil llama.cpp invalide: ${LLAMA_PROFILE}"

ENV_FILE="${INSTALL_DIR}/.env"
if [[ -f "$ENV_FILE" && "$(read_env_value "$ENV_FILE" AI_DEEP_MONITOR_EDITION)" != v2 ]]; then
  die "Ce dossier ne correspond pas au canal V2."
fi
check_env_file_permissions "$ENV_FILE"
COMPOSE_FILE="${INSTALL_DIR}/docker-compose.release.yml"
[[ -f "$ENV_FILE" ]] || die "Installation introuvable: ${ENV_FILE}"
[[ -f "$COMPOSE_FILE" ]] || die "Installation introuvable: ${COMPOSE_FILE}"
if [[ "$SKIP_KIT_REFRESH" == "false" ]]; then
  run_latest_client_kit_updater
fi
for file in repair_update_access.py docker-compose.release.yml docker-compose.linux-host-storage.yml docker-compose.dhcp.yml dhcp/Dockerfile dhcp/bootstrap.sh dhcp/README.md docker-compose.accel.nvidia.yml docker-compose.accel.jetson.yml Dockerfile.llama-cuda client-common.sh client-platform.ps1 ai-deep-monitor.sh ai-deep-monitor.ps1 AI-Deep-Monitor.cmd install-client.sh check-update.sh update-client.sh backup-client.sh backup-maintenance.sh restore-client.sh uninstall-client.sh repair-terminal.sh verify-llama-gpu.sh verify-images.sh verify-images.ps1 signing-policy.json install-client.ps1 check-update.ps1 update-client.ps1 backup-client.ps1 backup-maintenance.ps1 restore-client.ps1 uninstall-client.ps1 repair-terminal.ps1 README_CLIENT.md; do
  source_file="$(kit_source "$file" || true)"
  [[ -n "$source_file" ]] || continue
  if [[ "$source_file" != "${INSTALL_DIR}/${file}" ]]; then
    mkdir -p "$(dirname "${INSTALL_DIR}/${file}")"
    mkdir -p "$(dirname "${INSTALL_DIR}/${file}")"
    cp -f "$source_file" "${INSTALL_DIR}/${file}"
  fi
done
rm -f -- "${INSTALL_DIR}/VERSION"
chmod +x "${INSTALL_DIR}"/*.sh 2>/dev/null || true
sync_host_terminal_agent
sync_host_storage_agent
if [[ "$REFRESH_KIT_ONLY" == "true" ]]; then
  if [[ "$NO_START" == "false" ]]; then
    configure_client_https "$ENV_FILE" "$(project_name_from_dir "$INSTALL_DIR")"
  fi
  log "Fichiers d'installation du Client Kit actualises."
  exit 0
fi
remove_env_value "$ENV_FILE" KIT_VERSION
ensure_auth_config "$ENV_FILE"
ensure_llama_cpp_config "$ENV_FILE"
[[ -n "$(read_env_value "$ENV_FILE" HOST_TERMINAL_QUEUE_GID)" ]] ||
  write_env_value "$ENV_FILE" HOST_TERMINAL_QUEUE_GID 10003
[[ -n "$(read_env_value "$ENV_FILE" TERMINAL_SESSION_TTL_SECONDS)" ]] ||
  write_env_value "$ENV_FILE" TERMINAL_SESSION_TTL_SECONDS 300
[[ -n "$(read_env_value "$ENV_FILE" TERMINAL_POLICY_ADMIN_PASSWORD)" ]] ||
  write_env_value "$ENV_FILE" TERMINAL_POLICY_ADMIN_PASSWORD "$(new_secret)"
if [[ "$AUTH_CONFIG_CHANGED" == "true" ]]; then
  log "Configuration d'authentification reparee; les volumes SQL et les comptes existants restent inchanges."
fi
if [[ "$LLAMA_CPP_CONFIG_CHANGED" == "true" ]]; then
  log "Configuration migree vers le runtime llama.cpp adaptatif; les donnees applicatives sont conservees."
fi

if [[ "$NO_START" == "true" ]]; then
  detect_host_platform
  write_env_value "$ENV_FILE" DOCKER_PLATFORM "$DOCKER_PLATFORM"
  [[ -z "$APP_VERSION" ]] || write_env_value "$ENV_FILE" APP_VERSION "$APP_VERSION"
  if [[ -n "$LLAMA_PROFILE" ]]; then
    write_env_value "$ENV_FILE" LLAMA_CPP_RUNTIME_PROFILE "$LLAMA_PROFILE"
    write_env_value "$ENV_FILE" LLAMA_CPP_PROFILE_SOURCE manual
  fi
  log "Fichiers du kit actualises sans lancement Docker pour ${DOCKER_PLATFORM}."
  print_bootstrap_credentials
  exit 0
fi

ensure_docker
write_env_value "$ENV_FILE" DOCKER_PLATFORM "$DOCKER_PLATFORM"

# La version Docker peut deja etre a jour alors que l'agent hote provient
# encore d'un ancien kit. Reparer l'agent avant tout retour anticipe garantit
# que l'action normale "Mettre a jour" maintient aussi le terminal.
if [[ "$SKIP_AGENT_INSTALL" == "false" ]]; then
  install_host_terminal_agent
  configure_sudo
  run_root bash "${INSTALL_DIR}/host_storage_agent/install_linux_service.sh" --no-recreate
fi

require_command curl
owner="$(read_env_value "$ENV_FILE" GITHUB_OWNER)"
owner="${owner:-jimmindev}"
github_user="${UPDATE_CHECK_USER:-$(read_env_value "$ENV_FILE" UPDATE_CHECK_USER)}"
github_token="${UPDATE_CHECK_TOKEN:-$(read_env_value "$ENV_FILE" UPDATE_CHECK_TOKEN)}"

if [[ "$SKIP_DOCKER_LOGIN" == "false" || -z "$APP_VERSION" ]]; then
  [[ -n "$github_user" ]] || read -r -p 'Utilisateur GitHub: ' github_user
  if [[ -z "$github_token" ]]; then
    read -r -s -p 'Token GitHub avec read:packages: ' github_token
    printf '\n'
  fi
fi

if [[ -z "$APP_VERSION" ]]; then
  APP_VERSION="$(latest_common_app_version "$owner" "$github_user" "$github_token")"
fi
[[ "$APP_VERSION" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] || die "Version applicative invalide: ${APP_VERSION}"

current_version="$(read_env_value "$ENV_FILE" APP_VERSION)"
refresh_images=false
if [[ "$current_version" == "$APP_VERSION" ]]; then
  # Refresh stable tags even when the installed version number matches.
  refresh_images=true
  log "L'application reste en ${APP_VERSION}; le deploiement est resynchronise pour ${DOCKER_PLATFORM}."
fi

if [[ "$refresh_images" == "false" ]]; then
  confirm "Mettre a jour l'application de ${current_version} vers ${APP_VERSION} ?" "$ASSUME_YES" ||
    die "Mise a jour annulee."
fi

if [[ "$SKIP_BACKUP" == "false" ]]; then
  "${INSTALL_DIR}/backup-client.sh" --install-dir "$INSTALL_DIR"
fi

cp -f "$ENV_FILE" "${ENV_FILE}.before-${APP_VERSION}.bak"
write_env_value "$ENV_FILE" APP_VERSION "$APP_VERSION"

if [[ "$SKIP_DOCKER_LOGIN" == "false" ]]; then
  docker_registry_login ghcr.io "$github_user" "$github_token"
  write_env_value "$ENV_FILE" UPDATE_CHECK_USER "$github_user"
  write_env_value "$ENV_FILE" UPDATE_CHECK_TOKEN "$github_token"
fi
unset github_token

project_name="$(project_name_from_dir "$INSTALL_DIR")"
configure_client_https "$ENV_FILE" "$project_name"
configure_llama_cpp_runtime "$ENV_FILE" "$LLAMA_PROFILE" "$REQUIRE_GPU" "$REDETECT_LLAMA_RUNTIME"
compose_runtime_exec "$project_name" "$COMPOSE_FILE" "$ENV_FILE" config --quiet
compose_runtime_pull "$project_name" "$COMPOSE_FILE" "$ENV_FILE"
if ! AI_MONITOR_COSIGN_DOCKER_SUDO="$(( ${#DOCKER_CMD[@]} > 1 ))" \
   GHCR_USER="$(read_env_value "$ENV_FILE" UPDATE_CHECK_USER)" \
     GHCR_TOKEN="$(read_env_value "$ENV_FILE" UPDATE_CHECK_TOKEN)" \
     "${INSTALL_DIR}/verify-images.sh" "$owner" "$APP_VERSION"; then
  cp -f "${ENV_FILE}.before-${APP_VERSION}.bak" "$ENV_FILE"
  die "La vérification Cosign des images a échoué. La version précédente est conservée."
fi
log "Preparation de la base de donnees; les grandes bases peuvent demander plusieurs minutes."
if ! compose_runtime_exec "$project_name" "$COMPOSE_FILE" "$ENV_FILE" up -d --wait --wait-timeout 300 mysql ||
   ! compose_runtime_exec "$project_name" "$COMPOSE_FILE" "$ENV_FILE" run --rm --no-deps api alembic upgrade head; then
  cp -f "${ENV_FILE}.before-${APP_VERSION}.bak" "$ENV_FILE"
  die "La migration a echoue. La version precedente est conservee; aucun service applicatif n'a ete redemarre."
fi
if ! compose_runtime_exec "$project_name" "$COMPOSE_FILE" "$ENV_FILE" up -d --pull never --wait --wait-timeout 300 api ||
   ! compose_runtime_exec "$project_name" "$COMPOSE_FILE" "$ENV_FILE" up -d --no-deps --force-recreate --pull never --wait --wait-timeout 300 collector discovery-worker ||
   ! compose_runtime_exec "$project_name" "$COMPOSE_FILE" "$ENV_FILE" up -d --pull never; then
  show_startup_diagnostics "$project_name" "$COMPOSE_FILE" "$ENV_FILE"
  die "Le stack Docker n'a pas redemarre. Le fichier ${ENV_FILE}.before-${APP_VERSION}.bak permet un retour arriere."
fi

if ! wait_for_container ai-monitor-client-v2-api 300; then
  show_startup_diagnostics "$project_name" "$COMPOSE_FILE" "$ENV_FILE"
  die "L'API n'est pas operationnelle apres la mise a jour. Le fichier ${ENV_FILE}.before-${APP_VERSION}.bak permet un retour arriere."
fi

log "Mise a jour terminee: ${APP_VERSION} sur ${DOCKER_PLATFORM}."
print_bootstrap_credentials
