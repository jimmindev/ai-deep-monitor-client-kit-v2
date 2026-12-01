#!/usr/bin/env bash

set -Eeuo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
INTERNAL_DIR="${SCRIPT_DIR}/scripts/linux"
[[ -d "$INTERNAL_DIR" ]] || INTERNAL_DIR="$SCRIPT_DIR"
# shellcheck source=client-common.sh
source "${INTERNAL_DIR}/client-common.sh"

INSTALL_DIR="${AI_DEEP_MONITOR_DIR:-${HOME}/ai-deep-monitor}"

usage() {
  cat <<'EOF'
Usage: ./ai-deep-monitor.sh [--install-dir CHEMIN] [commande]

Sans commande, ouvre le menu interactif.

Commandes:
  install       Installer ou reparer l'application
  update        Mettre a jour l'application, le Client Kit et le terminal
  status        Afficher l'etat des services et les ports
  logs          Afficher les journaux de l'API
  terminal      Installer, reparer et verifier le terminal hote
  backup        Creer une sauvegarde
  backups       Lister ou nettoyer les sauvegardes
  restore       Restaurer une sauvegarde
  stop          Arreter l'application sans supprimer les donnees
  start         Demarrer l'application
  uninstall     Desinstallation partielle
  purge         Tout supprimer: conteneurs, volumes SQL, images et fichiers
  help          Afficher cette aide

Le dossier par defaut est ~/ai-deep-monitor. Les ports libres sont choisis
automatiquement et conserves dans le fichier .env de l'installation.
EOF
}

kit_script() {
  local name="$1"
  [[ -x "${INTERNAL_DIR}/${name}" ]] || die "Script introuvable: ${INTERNAL_DIR}/${name}"
  printf '%s\n' "${INTERNAL_DIR}/${name}"
}

require_installation() {
  [[ -f "${INSTALL_DIR}/.env" && -f "${INSTALL_DIR}/docker-compose.release.yml" ]] ||
    die "Aucune installation trouvee dans ${INSTALL_DIR}. Choisissez d'abord Installer."
}

load_installation() {
  require_installation
  ENV_FILE="${INSTALL_DIR}/.env"
  COMPOSE_FILE="${INSTALL_DIR}/docker-compose.release.yml"
  PROJECT_NAME="$(project_name_from_dir "$INSTALL_DIR")"
  ensure_docker
}

show_access() {
  local frontend_port api_port
  frontend_port="$(read_env_value "${INSTALL_DIR}/.env" FRONTEND_PORT)"
  api_port="$(read_env_value "${INSTALL_DIR}/.env" API_PORT)"
  printf '\nApplication : http://localhost'
  [[ "${frontend_port:-80}" == "80" ]] || printf ':%s' "$frontend_port"
  printf '\nAPI         : http://localhost:%s/health\n\n' "${api_port:-8000}"
}

install_app() {
  "$(kit_script install-client.sh)" --install-dir "$INSTALL_DIR"
}

update_app() {
  require_installation
  "$(kit_script update-client.sh)" --install-dir "$INSTALL_DIR"
}

status_app() {
  load_installation
  compose_runtime_exec "$PROJECT_NAME" "$COMPOSE_FILE" "$ENV_FILE" ps
  show_access
}

logs_app() {
  load_installation
  compose_runtime_exec "$PROJECT_NAME" "$COMPOSE_FILE" "$ENV_FILE" \
    logs --tail=200 api collector mysql sandbox llama-cpp
}

repair_terminal() {
  require_installation
  "$(kit_script repair-terminal.sh)" --install-dir "$INSTALL_DIR"
}

backup_app() {
  require_installation
  "$(kit_script backup-client.sh)" --install-dir "$INSTALL_DIR"
}

manage_backups() {
  local action="${1:-menu}"
  local keep="${2:-5}"
  if [[ "$action" != "menu" ]]; then
    "$(kit_script backup-maintenance.sh)" \
      --install-dir "$INSTALL_DIR" \
      --action "$action" \
      --keep "$keep"
    return
  fi

  local choice
  while true; do
    cat <<'EOF'

Gestion des sauvegardes
1. Lister les sauvegardes
2. Conserver uniquement les plus recentes
3. Supprimer une selection
4. Supprimer toutes les sauvegardes
0. Retour
EOF
    read -r -p 'Votre choix: ' choice
    case "$choice" in
      1) "$(kit_script backup-maintenance.sh)" --install-dir "$INSTALL_DIR" --action list ;;
      2)
        read -r -p 'Nombre de sauvegardes recentes a conserver [5]: ' keep
        keep="${keep:-5}"
        "$(kit_script backup-maintenance.sh)" \
          --install-dir "$INSTALL_DIR" --action prune --keep "$keep"
        ;;
      3) "$(kit_script backup-maintenance.sh)" --install-dir "$INSTALL_DIR" --action delete-selected ;;
      4) "$(kit_script backup-maintenance.sh)" --install-dir "$INSTALL_DIR" --action delete-all ;;
      0) return ;;
      *) warn "Choix invalide." ;;
    esac
  done
}

restore_app() {
  local backup_file="${1:-}"
  require_installation
  if [[ -z "$backup_file" ]]; then
    read -r -p 'Chemin complet de la sauvegarde: ' backup_file
  fi
  [[ -f "$backup_file" ]] || die "Sauvegarde introuvable: $backup_file"
  "$(kit_script restore-client.sh)" \
    --install-dir "$INSTALL_DIR" \
    --backup-file "$backup_file"
}

stop_app() {
  load_installation
  compose_runtime_exec "$PROJECT_NAME" "$COMPOSE_FILE" "$ENV_FILE" stop
  log "Application arretee. Les donnees sont conservees."
}

start_app() {
  load_installation
  compose_runtime_exec "$PROJECT_NAME" "$COMPOSE_FILE" "$ENV_FILE" up -d
  if ! wait_for_container ai-monitor-client-v2-api 300; then
    show_startup_diagnostics "$PROJECT_NAME" "$COMPOSE_FILE" "$ENV_FILE"
    die "L'API n'est pas operationnelle."
  fi
  status_app
}

uninstall_partial() {
  require_installation
  "$(kit_script uninstall-client.sh)" \
    --install-dir "$INSTALL_DIR" \
    --mode partial
}

purge_all() {
  local confirmation
  require_installation
  warn "Cette operation supprime aussi MySQL, les volumes applicatifs et les images Docker."
  warn "Une sauvegarde externe sera creee avant la suppression."
  read -r -p 'Saisissez SUPPRIMER pour continuer: ' confirmation
  [[ "$confirmation" == "SUPPRIMER" ]] || die "Suppression totale annulee."
  "$(kit_script uninstall-client.sh)" \
    --install-dir "$INSTALL_DIR" \
    --mode full \
    --remove-images \
    --yes
}

run_command() {
  local command="${1:-menu}"
  shift || true
  case "$command" in
    install) install_app ;;
    update) update_app ;;
    status) status_app ;;
    logs) logs_app ;;
    terminal|repair-terminal) repair_terminal ;;
    backup) backup_app ;;
    backups) manage_backups "${1:-menu}" "${2:-5}" ;;
    restore) restore_app "${1:-}" ;;
    stop) stop_app ;;
    start) start_app ;;
    uninstall) uninstall_partial ;;
    purge) purge_all ;;
    help|-h|--help) usage ;;
    *) die "Commande inconnue: $command" ;;
  esac
}

pause_before_menu() {
  [[ -t 0 ]] || return 0
  printf '\n'
  read -r -p 'Appuyez sur Entree pour revenir au menu...' _
}

run_menu_action() {
  local action="$1"

  # Les fonctions internes utilisent die/exit pour les commandes directes.
  # Le sous-processus limite cet arret a l'action et preserve le menu.
  if ! (
    set +e
    "$action"
  ); then
    warn "L'action a echoue. Consultez le message ci-dessus."
  fi
  pause_before_menu
}

menu() {
  local choice
  while true; do
    if [[ -t 1 && "${TERM:-dumb}" != "dumb" ]]; then
      printf '\033[2J\033[H'
    fi
    cat <<'EOF'

AI Deep Monitor
1. Installer ou reparer
2. Mettre a jour l'application, le Client Kit et le terminal
3. Afficher l'etat et les ports
4. Demarrer
5. Arreter sans supprimer les donnees
6. Creer une sauvegarde
7. Gerer ou supprimer les sauvegardes
8. Restaurer une sauvegarde
9. Afficher les journaux techniques
10. Diagnostiquer ou reparer uniquement le terminal
11. Desinstaller en conservant les donnees
12. TOUT SUPPRIMER
0. Quitter
EOF
    read -r -p 'Votre choix: ' choice || return 0
    case "$choice" in
      1) run_menu_action install_app ;;
      2) run_menu_action update_app ;;
      3) run_menu_action status_app ;;
      4) run_menu_action start_app ;;
      5) run_menu_action stop_app ;;
      6) run_menu_action backup_app ;;
      7) run_menu_action manage_backups ;;
      8) run_menu_action restore_app ;;
      9) run_menu_action logs_app ;;
      10) run_menu_action repair_terminal ;;
      11) run_menu_action uninstall_partial ;;
      12) run_menu_action purge_all ;;
      0) return 0 ;;
      *) warn "Choix invalide."; pause_before_menu ;;
    esac
  done
}

while (($#)); do
  case "$1" in
    --install-dir)
      [[ $# -ge 2 ]] || die "--install-dir exige un chemin."
      INSTALL_DIR="$2"
      shift 2
      ;;
    --install-dir=*)
      INSTALL_DIR="${1#*=}"
      shift
      ;;
    *)
      break
      ;;
  esac
done

if (($#)); then
  run_command "$@"
else
  menu
fi
