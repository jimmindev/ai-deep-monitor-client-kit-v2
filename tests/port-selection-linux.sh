#!/usr/bin/env bash

set -Eeuo pipefail

KIT_DIR="${1:-$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)}"
# shellcheck source=../scripts/linux/client-common.sh
# shellcheck disable=SC1091
source "${KIT_DIR}/scripts/linux/client-common.sh"

available_ports="80 8001 8082"

port_is_available_for_project() {
  local port="$1"
  [[ " ${available_ports} " == *" ${port} "* ]]
}

[[ "$(select_runtime_port 80 8080 test-project)" == "80" ]]
[[ "$(select_runtime_port 8000 8001 test-project 80)" == "8001" ]]

available_ports="8082"
[[ "$(select_runtime_port 80 8080 test-project)" == "8082" ]]

available_ports="8001 8002"
[[ "$(select_runtime_port 8001 8001 test-project 8001)" == "8002" ]]

ip() {
  printf '192.0.2.1 via 192.168.10.1 dev eth0 src 192.168.10.42 uid 1000\n'
}

env_file="$(mktemp)"
trap 'rm -f -- "$env_file"' EXIT
printf 'FRONTEND_PORT=5443\nAPI_PORT=5444\n' > "$env_file"
available_ports="5443 5444 5446"
configure_client_https "$env_file" test-project
[[ "$(read_env_value "$env_file" FRONTEND_HTTPS_PORT)" == 5446 ]]
[[ "$(read_env_value "$env_file" AI_MONITOR_TLS_MODE)" == dual ]]
[[ "$(read_env_value "$env_file" AI_MONITOR_TLS_ADVERTISE_HOST)" == 192.168.10.42 ]]

available_ports="5447"
configure_client_https "$env_file" test-project
[[ "$(read_env_value "$env_file" FRONTEND_HTTPS_PORT)" == 5446 ]]

printf 'AI_MONITOR_TLS_MODE=off\nFRONTEND_HTTPS_PORT=7443\n' > "$env_file"
configure_client_https "$env_file" test-project
[[ "$(read_env_value "$env_file" AI_MONITOR_TLS_MODE)" == off ]]
[[ -z "$(read_env_value "$env_file" AI_MONITOR_TLS_ADVERTISE_HOST)" ]]

printf 'PORT_SELECTION_OK\n'
