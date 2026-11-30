#!/usr/bin/env bash
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/common.sh"
choose_docker
exec "${DOCKER[@]}" run --rm --init --network host --cap-drop ALL --security-opt no-new-privileges "$BELUGA_IMAGE" test
