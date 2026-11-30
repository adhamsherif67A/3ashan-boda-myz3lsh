#!/usr/bin/env bash
BELUGA_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
BELUGA_IMAGE=${BELUGA_IMAGE:-beluga-float:harmonic}
BELUGA_CONTAINER=${BELUGA_CONTAINER:-beluga-float}
BELUGA_RUN_UID=${SUDO_UID:-$(id -u)}
BELUGA_RUN_GID=${SUDO_GID:-$(id -g)}
fail() { echo "Beluga: $*" >&2; exit 1; }
choose_docker() {
  if [[ ${BELUGA_DRY_RUN:-0} == 1 ]]; then DOCKER=(docker); return; fi
  command -v docker >/dev/null || fail 'Docker is missing. Run docker/setup.sh first.'
  if docker info >/dev/null 2>&1; then DOCKER=(docker)
  elif command -v sudo >/dev/null && sudo docker info >/dev/null; then DOCKER=(sudo docker)
  else fail 'Docker daemon is unavailable. Start Docker Engine and check access.'; fi
}
print_command() { printf '%q ' "$@"; printf '\n'; }
