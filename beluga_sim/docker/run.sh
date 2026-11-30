#!/usr/bin/env bash
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/common.sh"
headless=0; usb=1; open_browser=0; nvidia=0; software=0
port=8765; udp_port=9898; wifi=0
for option in "$@"; do
  case $option in
    --help|-h) echo 'Usage: run.sh [--open] [--headless] [--no-usb] [--software-rendering] [--nvidia] [--wifi] [--port=N] [--udp-port=N] [--dry-run]'; exit 0;;
    --headless) headless=1;; --no-usb) usb=0;; --open) open_browser=1;; --nvidia) nvidia=1;;
    --software-rendering) software=1;; --wifi) wifi=1;;
    --port=*) port=${option#*=};; --udp-port=*) udp_port=${option#*=};;
    --dry-run) export BELUGA_DRY_RUN=1;; *) fail "Unknown option: $option";;
  esac
done
[[ $(uname -s) == Linux ]] || fail 'Linux Docker Engine is required.'
for value in "$port" "$udp_port"; do
  [[ $value =~ ^[0-9]+$ && ${#value} -le 5 ]] && ((10#$value>0 && 10#$value<65536)) || fail 'Ports must be between 1 and 65535.'
done
(( BELUGA_RUN_UID > 0 && BELUGA_RUN_GID > 0 )) || fail 'Run as your ordinary desktop user.'
choose_docker
if [[ ${BELUGA_DRY_RUN:-0} != 1 ]]; then
  "${DOCKER[@]}" image inspect "$BELUGA_IMAGE" >/dev/null 2>&1 || fail 'Image is missing. Run docker/setup.sh first.'
  image_uid=$("${DOCKER[@]}" image inspect --format '{{index .Config.Labels "org.beluga.uid"}}' "$BELUGA_IMAGE")
  [[ $image_uid == "$BELUGA_RUN_UID" ]] || fail 'Image user does not match this device. Re-run docker/setup.sh.'
  if "${DOCKER[@]}" container inspect "$BELUGA_CONTAINER" >/dev/null 2>&1; then
    fail "Container $BELUGA_CONTAINER already exists. Use stop.sh before starting again."
  fi
fi
mkdir -p "$BELUGA_DIR/output"
args=(run --detach --name "$BELUGA_CONTAINER" --init --network host --hostname "$(hostname)" \
  --shm-size 256m --security-opt no-new-privileges --cap-drop ALL \
  --env "BELUGA_RUN_UID=$BELUGA_RUN_UID" --env "BELUGA_RUN_GID=$BELUGA_RUN_GID" \
  --mount "type=bind,src=$BELUGA_DIR/output,dst=/opt/beluga/output" \
  --mount "type=bind,src=$BELUGA_DIR/config.json,dst=/opt/beluga/config.json,readonly")
extra_gids=()
if ((usb)); then
  # Only USB serial device classes are allowed; /dev remains private.
  args+=(--user 0 --cap-add MKNOD --cap-add CHOWN --cap-add FOWNER --cap-add SETUID --cap-add SETGID --cap-add KILL \
    --device-cgroup-rule 'c 166:* rmw' --device-cgroup-rule 'c 188:* rmw' --env BELUGA_USB_HITL=1)
fi
if ((software)); then args+=(--env LIBGL_ALWAYS_SOFTWARE=1); fi
if ((nvidia)); then
  args+=(--gpus all --env NVIDIA_DRIVER_CAPABILITIES=graphics,utility,compute,display)
elif [[ -d /dev/dri && $software == 0 ]]; then
  args+=(--device /dev/dri)
  for node in /dev/dri/*; do
    [[ -c $node ]] || continue
    device_gid=$(stat -c %g "$node");extra_gids+=("$device_gid")
    if (( !usb )); then args+=(--group-add "$device_gid"); fi
  done
fi
if ((${#extra_gids[@]})); then
  args+=(--env "BELUGA_EXTRA_GIDS=$(IFS=,; echo "${extra_gids[*]}")")
fi
if (( !headless )); then
  [[ -n ${DISPLAY:-} ]] || fail 'DISPLAY is unset. Run from a desktop terminal or add --headless.'
  auth=${XAUTHORITY:-$HOME/.Xauthority}
  [[ -r $auth ]] || fail 'X11 authorization file is missing. Set XAUTHORITY to your desktop cookie file or use --headless.'
  args+=(--env "DISPLAY=$DISPLAY" --env XAUTHORITY=/tmp/beluga.xauth --env QT_QPA_PLATFORM=xcb \
    --mount type=bind,src=/tmp/.X11-unix,dst=/tmp/.X11-unix,readonly \
    --mount "type=bind,src=$auth,dst=/tmp/beluga.xauth,readonly")
fi
args+=("$BELUGA_IMAGE" --host 127.0.0.1 --port "$port" --udp-port "$udp_port")
if ((headless)); then args+=(--headless); fi
if ((wifi)); then args+=(--udp-host 0.0.0.0); fi
print_command "${DOCKER[@]}" "${args[@]}"
if [[ ${BELUGA_DRY_RUN:-0} == 1 ]]; then exit 0; fi
# Detect occupied ports before launching a second physics process.
python3 - "$port" "$udp_port" <<'CHECK'
import socket,sys
for kind,port in ((socket.SOCK_STREAM,int(sys.argv[1])),(socket.SOCK_DGRAM,int(sys.argv[2]))):
    try:
        with socket.socket(socket.AF_INET,kind) as sock:sock.bind(('127.0.0.1',port))
    except OSError as error:raise SystemExit(f'Beluga port {port} is busy: {error}. Stop the existing instance or use different ports.')
CHECK
"${DOCKER[@]}" "${args[@]}"
for attempt in {1..40}; do
  if python3 - "$port" <<'READY'
import json,sys,urllib.request
try:
    with urllib.request.urlopen('http://127.0.0.1:'+sys.argv[1]+'/api/info',timeout=1) as response:
        assert json.load(response).get('application')=='beluga'
except Exception:sys.exit(1)
READY
  then
    echo "Beluga ready: http://127.0.0.1:$port"
    if ((open_browser)) && command -v xdg-open >/dev/null; then xdg-open "http://127.0.0.1:$port" >/dev/null 2>&1 || true; fi
    exit 0
  fi
  if [[ $("${DOCKER[@]}" inspect --format '{{.State.Running}}' "$BELUGA_CONTAINER") != true ]]; then break; fi
  sleep 1
done
"${DOCKER[@]}" logs --tail 60 "$BELUGA_CONTAINER"
fail 'Container did not become ready. Inspect logs, then stop.sh before retrying.'
