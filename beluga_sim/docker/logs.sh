#!/usr/bin/env bash
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/common.sh"
choose_docker
exec "${DOCKER[@]}" logs --follow --tail 80 "$BELUGA_CONTAINER"
