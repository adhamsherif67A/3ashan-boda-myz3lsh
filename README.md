# Beluga — Gazebo float simulation

This branch contains **Beluga**, the team's standalone vertical-float simulation
for **2027 EXPLORER Task 3: The Vertical Game**. It uses the supplied float URDF,
a motor-driven screw and water-intake syringe. Drawing water inside increases
mass and makes the float descend; expelling water makes it ascend.

The Docker environment installs **Gazebo Harmonic, the buoyancy plugin build
tools, Python/Gazebo transport, USB ESP32 HITL support and the Arduino algorithm
runtime**. No ROS, ArduPilot, Pixhawk or Operation MX application is required.

## What runs where

| On your computer | Inside the local Docker image | Optional physical hardware |
| --- | --- | --- |
| Docker Engine, browser, Linux graphics driver; small launcher helpers | Gazebo Harmonic GUI/physics, C++ plugin and compiler, Python server, dashboard, native Arduino test runtime, USB serial bridge | ESP32 running Beluga HITL firmware |

Gazebo is installed **inside the image**, stored locally on your device. You do
not need to install Gazebo or its development packages on the host. An existing
host Gazebo installation is left alone. The setup checks for an existing Docker
installation and missing host helpers; package installation inside the image
also skips packages already installed there. Subsequent builds reuse Docker's
cached layers. Initial installation/build requires internet; the built
simulation uses local assets and can subsequently run offline.

## 1. Requirements

- Linux desktop: Ubuntu **22.04 or 24.04** recommended, using Docker Engine.
  GUI forwarding uses X11 or Ubuntu Wayland's XWayland display.
- A browser supporting WebGL, such as Firefox or Chromium.
- At least **8 GiB free** where Docker stores images; **12 GiB recommended** for
  the initial build and cache. The setup refuses a low-space build instead of
  deleting your files or Docker images.
- At least 4 GiB RAM; 8 GiB or more recommended. Compilation uses two jobs by default.
- Git and access to this GitHub repository. A private repository requires your
  own GitHub authentication; no account keys or access tokens are included.

Only Docker and a few host launch helpers are installed outside the container.
NVIDIA acceleration additionally requires the host NVIDIA driver and configured
NVIDIA Container Toolkit; see the graphics options below. An ESP32 is optional.

## 2. Clone the Float branch

If Git is missing, install it with your distribution's package manager.

```bash
git clone --branch Float --single-branch https://github.com/adhamsherif67A/3ashan-boda-myz3lsh.git beluga-float
cd beluga-float
```

If you already cloned this repository, keep any local work safe before changing
branches. These instructions use a separate clone so the ROV workspace is unaffected.

## 3. Install and build once

Run as your ordinary desktop user, **not from a root shell**:

```bash
./beluga_sim/docker/setup.sh
```

The script:

1. Uses the existing Docker Engine if available. If Docker is missing on Ubuntu,
   it configures Docker's official apt repository and installs Engine/CLI/Buildx.
   If an existing Docker installation lacks Buildx, only its missing Buildx package
   is installed. It does not automatically remove or replace another container runtime.
2. Installs only missing `python3`, `xauth` and `xdg-utils` host helpers and starts
   the Docker service if necessary. `sudo` may request your password for these steps.
3. Checks storage, then builds `beluga-float:harmonic` for your user UID/GID.
4. Installs Harmonic and all simulation dependencies inside that image, compiles
   `libbeluga-buoyancy.so`, and runs the unit/serial-shim/tooling tests.

The first build downloads several gigabytes and may take some time. Re-running
setup uses the existing installation and build cache. Docker-group access is
used when available; otherwise launchers use `sudo docker`. You can optionally
configure non-root Docker access using Docker's official post-install guide.

The scripts follow the official [Docker Ubuntu installation guide](https://docs.docker.com/engine/install/ubuntu/)
and [Gazebo Harmonic installation guide](https://gazebosim.org/docs/harmonic/install_ubuntu/).

## 4. Start the simulation

```bash
./beluga_sim/docker/run.sh --open
```

Gazebo opens on the desktop. The launcher opens the host browser at
**http://127.0.0.1:8765**. Beluga begins at the water surface, paused, with the
syringe empty. Click **Start two profiles** for the reference mission.

The world contains the imported float, water surface, floor and depth markers.
The task records the 2 m hold for 30 continuous seconds, descent to 4 m and
measurements during ascent, twice. Depth is referenced to the float's **top**.
The dashboard shows pressure, temperature, light, syringe travel, mission
progress, graphs and surface-received packets.

The ordinary reference simulation supports 1×, 5× and 10× speed. This remains an
upright **one-degree-of-freedom heave training model**, not a full six-axis
hydrodynamic or electrical hardware simulation. Sensor fields are synthetic.

Other start options:

```bash
# Physics + browser dashboard, without the native Gazebo window
./beluga_sim/docker/run.sh --headless --open

# Software rendering when a GPU/display driver is unavailable
./beluga_sim/docker/run.sh --software-rendering --open

# No USB devices/helper; application runs non-root from container startup
./beluga_sim/docker/run.sh --no-usb --open

# Different ports if another local Beluga instance is already running
./beluga_sim/docker/run.sh --port=8766 --udp-port=9899 --open
```

Only one container named `beluga-float` is started. Stop it before changing start
options. A native Beluga server already using 8765/9898 must be stopped in its
original terminal, or use different ports. The launcher never terminates unrelated
ROV, Gazebo or desktop processes to resolve a conflict.

## 5. Stop, inspect logs and reset

```bash
./beluga_sim/docker/logs.sh
./beluga_sim/docker/stop.sh
```

`logs.sh` follows container output; Ctrl+C leaves the simulation running.
`stop.sh` stops/removes only the named Beluga container, retaining your image,
calibration and output. Use the dashboard **Reset** button to reset Gazebo to
the surface without rebuilding or restarting Docker.

## 6. ESP32 USB hardware-in-the-loop

In HITL, the **real ESP32 runs your control algorithm**. Gazebo supplies virtual
sensors over USB, then applies the board's returned motor command to the simulated
syringe. The supplied adapter does not drive a physical motor.

1. In the dashboard, download **ESP32 Task 3 firmware**. Extract the ZIP and open
   `beluga_esp32_hitl.ino` in Arduino IDE with its adjacent `.h`/`.cpp` files.
2. Select your actual ESP32 board and USB port, then upload. Arduino IDE and the
   ESP32 board core are needed only for this optional physical-board upload;
   normal simulation/native Arduino tests do not require them.
3. Close Arduino IDE's Serial Monitor so Beluga can use the USB serial connection.
4. Connect the board by USB. Espressif USB devices are discovered automatically.
   Generic CP210x/CH340 bridges require selecting the port and clicking **Connect**
   once. A successful board with a unique USB serial number is remembered.
5. After a successful Beluga firmware handshake, the dashboard selects **ESP32 USB
   HITL**, sets **1× speed**, and stays paused. Press **Start / Resume**.
6. Use the dashboard serial monitor for the board's real output. The supplied
   Task 3 controller accepts `status` while running.

USB support is enabled by default. A small root helper creates only USB-serial
character nodes (majors 166/188) in the container's private `/dev` as they appear.
Beluga and user sketches then run as your normal UID. This does not use
`--privileged`, mount the host's whole `/dev`, or mount the Docker socket.
Unplugging stops the virtual motor and pauses Gazebo. Reconnection stays paused;
there is no automatic fallback to the PC controller. Stale/replayed/wrong-session
commands are rejected. **Reset** starts a fresh hardware session.

Use rootful Linux Docker Engine for USB hotplug. Rootless installations can use
`--no-usb` for software-only simulation. Physical USB operation still needs
verification on the actual board: protocol tests use a Linux serial shim, not
an ESP32-target build or a physical ESP32.

### Optional Wi-Fi bench link

The older ESP32 Wi-Fi/UDP controller remains available:

```bash
./beluga_sim/docker/run.sh --wifi --open
```

This exposes UDP 9898 on the host LAN; select **ESP32 Wi-Fi bench link** and use
`beluga_sim/firmware/beluga_esp32/beluga_esp32.ino`. Configure its Wi-Fi credentials
and PC LAN IP yourself. Default operation keeps UDP on localhost. The link is
for a dry controller on the bench; it does not simulate Wi-Fi working underwater.

## 7. Arduino code editor and serial monitor

The browser's code panel supports two workflows:

- **Run on PC** compiles `setup()` / `loop()` with native g++ and the provided
  Arduino API subset. The simulation needs no ESP32 for this workflow.
- **Export for ESP32** downloads your editor code with the USB HITL adapter.
  Upload that project to the real board using Arduino IDE, then connect HITL.

Virtual hardware API: `Beluga.depth()`, `pressurePa()`, `temperatureC()`,
`lightLux()`, `travelMeters()`, `empty()`, `full()`, `timeSeconds()` and
`motor(-1…1)`. Positive motor draws water inside; negative expels it. Use
`Beluga.takeCommand()` for portable serial-monitor input and ordinary
`Serial.print/println` for output. Native execution is not an ESP32 CPU/peripheral
emulator. The editor's depth-hold example is separate from the downloadable full
Task 3 firmware. Compile only code you trust.

## 8. Calibration, saved files and updates

Edit `beluga_sim/config.json` on the host. The file is mounted read-only into
the container; stop/start Beluga to apply changed values. Set your company number
and measured dry mass, syringe bore/travel, screw lead, RPM and displacement.
The supplied values are documented assumptions, not a hardware certification.

Generated worlds, Gazebo logs, remembered USB identity and compiled sketches
remain under **`beluga_sim/output/`** on your device. CSV exports are downloaded
by your host browser. Container removal does not erase these files.

To update the simulator after a repository change:

```bash
./beluga_sim/docker/stop.sh
git pull --ff-only origin Float
./beluga_sim/docker/setup.sh
./beluga_sim/docker/run.sh --open
```

Local calibration edits may need merging when pulling. Source changes require
an image rebuild; configuration changes do not. No app auto-update or unrelated
ROV release process is needed on this branch.

## 9. Graphics options

Intel/AMD render devices under `/dev/dri` are passed through automatically when
available, with their group IDs. On Wayland, launch from a normal desktop terminal
with `DISPLAY` and `XAUTHORITY` set; the viewer uses XWayland.

For an NVIDIA host whose driver and
[NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html)
are already configured:

```bash
./beluga_sim/docker/run.sh --nvidia --open
```

The installer does not replace graphics drivers or reconfigure a shared Docker
runtime automatically. If GPU rendering fails, stop the container and try
`--software-rendering`, or use `--headless` and the browser view.

## 10. Verification and troubleshooting

```bash
# Tests inside the built image, including actual Gazebo + serial-shim HITL
./beluga_sim/docker/test.sh

# Inspect planned commands without installing/building/running containers
./beluga_sim/docker/setup.sh --dry-run
./beluga_sim/docker/run.sh --headless --dry-run
```

GitHub Actions on **Float** also builds the image and runs the container checks.
See `.github/workflows/float.yml`. The root Dockerfile points to the same canonical
file used by the scripts, so a manual `docker build -t beluga-float:harmonic .`
from the repository root also works (the scripts additionally match host UID/GID).

| Problem | Action |
| --- | --- |
| Insufficient disk space | Free at least 8 GiB / preferably 12 GiB, or relocate Docker storage. No automatic prune is performed. `--allow-low-space` is an explicit setup override for advanced use. |
| Docker permission denied | Run setup so it can use `sudo docker`, or configure Docker-group access and log out/in. |
| Existing Docker/containerd conflict | Follow Docker's installation guide; setup does not remove another runtime or user images. |
| Container already exists | Run `stop.sh`, then restart with the desired flags. |
| Port is busy | Stop the old native/container instance or choose alternate HTTP/UDP ports. |
| DISPLAY or XAUTHORITY missing | Use a desktop terminal and the correct existing X11 cookie file; otherwise `--headless`. The launcher never uses unrestricted `xhost +`. |
| NVIDIA device driver error | Configure host NVIDIA Container Toolkit, or use `--software-rendering`. |
| ESP32 is not listed | Use a data-capable USB cable, rootful Docker, and start without `--no-usb`. Try USB unplug/replug. |
| ESP32 listed but handshake fails | Upload the supplied USB HITL firmware, choose the correct port/board and close other serial monitors. |
| Float does not move after a disconnect | Reconnect the board and press Resume; there is deliberately no automatic restart. |

The initial development machine had too little free storage for a fresh Ubuntu
image build. The source tests and the Gazebo/USB-shim integration passed in a
cached Harmonic container; a fresh minimal-image build remains covered by CI and
must pass before treating this as a verified clean-device installation.

For task rules, CAD dimensions, physical assumptions, calibration and protocol
limitations, read the [Beluga technical guide](beluga_sim/README.md).
