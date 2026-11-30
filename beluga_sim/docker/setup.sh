#!/usr/bin/env bash
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/common.sh"
case ${1:-} in
  --help|-h) echo 'Usage: setup.sh [--dry-run] [--allow-low-space]'; exit 0;;
esac
allow_low=0
for option in "$@"; do
  case $option in --dry-run) export BELUGA_DRY_RUN=1;; --allow-low-space) allow_low=1;; *) fail "Unknown option: $option";; esac
done
[[ $(uname -s) == Linux ]] || fail 'This launcher requires Linux Docker Engine.'
(( BELUGA_RUN_UID > 0 && BELUGA_RUN_GID > 0 )) || fail 'Run setup as your ordinary desktop user.'
if ! command -v docker >/dev/null && [[ ${BELUGA_DRY_RUN:-0} != 1 ]]; then
  source /etc/os-release
  [[ $ID == ubuntu ]] || fail 'Automatic Docker installation supports Ubuntu; install Docker Engine for your distribution first.'
  command -v sudo >/dev/null || fail 'sudo is required for first-time Docker installation.'
  # Do not remove or replace an existing container runtime automatically.
  for package in docker.io podman-docker containerd runc; do
    if [[ $(dpkg-query -W -f='${Status}' "$package" 2>/dev/null || true) == 'install ok installed' ]]; then
      fail "Existing $package installation found. Configure its Docker CLI first; see README."
    fi
  done
  missing=()
  for package in ca-certificates curl; do
    [[ $(dpkg-query -W -f='${Status}' "$package" 2>/dev/null || true) == 'install ok installed' ]] || missing+=("$package")
  done
  if ((${#missing[@]})); then sudo apt-get update; sudo apt-get install -y "${missing[@]}"; fi
  sudo install -m 0755 -d /etc/apt/keyrings
  sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
  sudo chmod a+r /etc/apt/keyrings/docker.asc
  printf 'Types: deb\nURIs: https://download.docker.com/linux/ubuntu\nSuites: %s\nComponents: stable\nArchitectures: %s\nSigned-By: /etc/apt/keyrings/docker.asc\n' \
    "${UBUNTU_CODENAME:-$VERSION_CODENAME}" "$(dpkg --print-architecture)" | sudo tee /etc/apt/sources.list.d/docker.sources >/dev/null
  sudo apt-get update
  sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin
fi
if [[ ${BELUGA_DRY_RUN:-0} != 1 ]]; then
  host_missing=()
  for item in python3:python3 xauth:xauth xdg-open:xdg-utils; do
    command -v "${item%%:*}" >/dev/null || host_missing+=("${item#*:}")
  done
  if ((${#host_missing[@]})); then
    command -v apt-get >/dev/null || fail "Install these host packages first: ${host_missing[*]}"
    sudo apt-get update
    sudo apt-get install -y "${host_missing[@]}"
  fi
  if ! docker info >/dev/null 2>&1 && command -v systemctl >/dev/null; then
    if ! systemctl is-active --quiet docker; then sudo systemctl enable --now docker; fi
  fi
fi
choose_docker
if [[ ${BELUGA_DRY_RUN:-0} != 1 ]]; then
  storage=$("${DOCKER[@]}" info --format '{{.DockerRootDir}}')
  if [[ -d $storage ]]; then check_path=$storage; else check_path=$BELUGA_DIR; fi
  free_kb=$(df -Pk "$check_path" | awk 'NR==2 {print $4}')
  if (( free_kb < 8*1024*1024 && allow_low == 0 )); then
    fail "Only $((free_kb/1024)) MiB free at $check_path. Free at least 8 GiB before building (12 GiB recommended), or move Docker storage. Nothing was deleted."
  fi
  if ! "${DOCKER[@]}" buildx version >/dev/null 2>&1; then
    command -v apt-get >/dev/null || fail 'Install Docker Buildx for your distribution first.'
    sudo apt-get update
    if apt-cache show docker-buildx-plugin >/dev/null 2>&1; then buildx_package=docker-buildx-plugin
    elif apt-cache show docker-buildx >/dev/null 2>&1; then buildx_package=docker-buildx
    else fail 'No Buildx package is available. Configure the Docker apt repository as described in README.'; fi
    sudo apt-get install -y "$buildx_package"
    "${DOCKER[@]}" buildx version >/dev/null || fail 'Docker cannot find the installed Buildx plugin.'
  fi
fi
build=("${DOCKER[@]}" build --file "$BELUGA_DIR/docker/Dockerfile" --build-arg BELUGA_SOURCE=. \
  --build-arg "BELUGA_UID=$BELUGA_RUN_UID" --build-arg "BELUGA_GID=$BELUGA_RUN_GID" \
  --build-arg "BUILD_JOBS=${BELUGA_BUILD_JOBS:-2}" --tag "$BELUGA_IMAGE" "$BELUGA_DIR")
print_command "${build[@]}"
if [[ ${BELUGA_DRY_RUN:-0} != 1 ]]; then "${build[@]}"; fi
printf 'Beluga environment prepared. Start with: %q --open\n' "$BELUGA_DIR/docker/run.sh"
