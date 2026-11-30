#!/usr/bin/env bash
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/common.sh"
choose_docker
if ! "${DOCKER[@]}" container inspect "$BELUGA_CONTAINER" >/dev/null 2>&1; then echo 'Beluga container is already stopped.'; exit 0; fi
"${DOCKER[@]}" stop --time 20 "$BELUGA_CONTAINER" >/dev/null
"${DOCKER[@]}" rm "$BELUGA_CONTAINER" >/dev/null
echo 'Beluga stopped. Your output and calibration remain on this device.'
