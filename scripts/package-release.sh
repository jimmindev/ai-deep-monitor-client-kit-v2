#!/usr/bin/env bash

set -Eeuo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
REPOSITORY_ROOT="$(cd -- "${SCRIPT_DIR}/.." && pwd -P)"
OUTPUT_DIR="${1:-${REPOSITORY_ROOT}/artifacts}"
ROOT_NAME="ai-deep-monitor-client-kit-v2"
ZIP_NAME="${ROOT_NAME}.zip"
TAR_NAME="${ROOT_NAME}.tar.gz"
CHECKSUM_NAME="${ROOT_NAME}-SHA256.txt"

for command_name in zip tar sha256sum; do
  command -v "$command_name" >/dev/null 2>&1 || {
    printf 'Commande requise introuvable: %s\n' "$command_name" >&2
    exit 1
  }
done

mkdir -p "$OUTPUT_DIR"
OUTPUT_DIR="$(cd "$OUTPUT_DIR" && pwd -P)"
temporary_dir="$(mktemp -d)"
trap 'rm -rf -- "$temporary_dir"' EXIT
package_root="${temporary_dir}/${ROOT_NAME}"
mkdir -p "$package_root"

for directory in deploy docs host_terminal_agent host_storage_agent scripts; do
  cp -a "${REPOSITORY_ROOT}/${directory}" "$package_root/"
done
rm -rf -- "${package_root}/docs/release-notes"
find "$package_root" -type d -name '__pycache__' -prune -exec rm -rf -- {} +
find "$package_root" -type f \( -name '*.pyc' -o -name '*.pyo' \) -delete
for file in \
  AI-Deep-Monitor.cmd \
  ai-deep-monitor.ps1 \
  ai-deep-monitor.sh \
  CHANGELOG.md \
  README.md; do
  cp -a "${REPOSITORY_ROOT}/${file}" "$package_root/"
done


# Windows checkouts must not leak CRLF into Linux runtime scripts.
find "$package_root" -type f \( -name '*.sh' -o -name '*.py' \) -exec sed -i 's/\r$//' {} +
find "$package_root" -type f -name '*.sh' -exec chmod 0755 {} +
find "$package_root" -type f ! -name '*.sh' -exec chmod 0644 {} +

rm -f -- \
  "${OUTPUT_DIR}/${ZIP_NAME}" \
  "${OUTPUT_DIR}/${TAR_NAME}" \
  "${OUTPUT_DIR}/${CHECKSUM_NAME}"
(
  cd "$temporary_dir"
  zip -q -r "${OUTPUT_DIR}/${ZIP_NAME}" "$ROOT_NAME"
  tar -czf "${OUTPUT_DIR}/${TAR_NAME}" "$ROOT_NAME"
)
(
  cd "$OUTPUT_DIR"
  sha256sum "$ZIP_NAME" "$TAR_NAME" >"$CHECKSUM_NAME"
)

printf 'Client Kit construit dans %s\n' "$OUTPUT_DIR"
printf 'Les deux archives contiennent uniquement le dossier racine %s/.\n' "$ROOT_NAME"
