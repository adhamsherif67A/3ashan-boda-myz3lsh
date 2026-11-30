# Beluga — standalone ESP32 buoyancy lab

Beluga is a separate simulator for the team's vertical float and **2027 EXPLORER
Task 3: The Vertical Game**. It uses your supplied SolidWorks URDF/STLs, a
motor-driven power screw and water-intake syringe. It runs in **Gazebo Harmonic** and requires **no Operation MX,
ROS/ROS 2, ArduPilot, Pixhawk or MAVLink**.

![Beluga CAD at surface](preview-detail.png)

## Docker installation (recommended)

From the repository root:

```bash
./beluga_sim/docker/setup.sh
./beluga_sim/docker/run.sh --open
```

This builds a local image containing Gazebo Harmonic, development libraries,
Python transport/serial support and the Arduino runtime. Host Gazebo is not
required. See the [complete Docker installation and USB HITL guide](docker/README.md)
for storage requirements, GPU/display options, ports and updates.

The native installation below remains available for development.

## Run

Use Ubuntu 22.04/24.04, **Gazebo Harmonic**, Python **3.10+**, CMake and g++.
If Harmonic is already installed, install only missing development packages:

```bash
sudo apt update
sudo apt install gz-harmonic libgz-sim8-dev libgz-transport13-dev libgz-plugin2-dev python3-gz-transport13 python3-gz-msgs10 cmake g++ python3-serial
```

These packages require the OSRF Gazebo package repository configured for your
Ubuntu release. No ROS installation or ROS workspace sourcing is needed. The
launcher compiles the C++ system plugin on first use, and rebuilds it only when
its sources change. Build errors are saved in `output/gazebo-build.log`.
The browser dashboard uses a bundled WebGL renderer with no CDN dependency;
its CAD animation mirrors Gazebo telemetry. **Gazebo owns the dynamics**.

```bash
cd beluga_sim
./run_beluga.sh --open
```

Gazebo opens alongside the dashboard at **http://127.0.0.1:8765**.
Use `--headless` to keep the Gazebo physics server without its GUI. The dashboard
**Open Gazebo** button opens/reopens the viewer for this Beluga instance. Each
instance has a private Gazebo transport partition, isolated from the ROV worlds.
Stop with Ctrl+C to close its Gazebo processes and sketch runner.

The dashboard is at **http://127.0.0.1:8765**. If it is already running, open that
address directly. Stop the terminal with Ctrl+C when finished.
Running the launcher again reopens the existing Beluga simulation instead of
starting a conflicting second server. Its current configuration and task state
are retained. To apply changed configuration or network ports, stop the original
server before launching again. Unrelated port conflicts report a clear error;
use `--port 8766 --udp-port 9899` if you need a second independent instance.

1. Beluga begins floating at its calculated surface equilibrium, with the
   syringe empty and its top about 9 mm above water under the default calibration.
2. Click **Start two profiles**. The reference controller rotates the motor and
   moves the screw-driven syringe plunger to change the onboard water mass.
3. **Follow float** shows the actual CAD close up; click again for the whole
   water column. Drag to orbit and scroll to zoom.
4. Select **1×**, **5×** or **10×** simulation speed. The 30-second hold is measured
   in **float/simulation time**, not accelerated wall-clock time.
5. **Manual motor** allows direct signed motor commands: positive draws water
   inside; negative expels it. **Pause** freezes simulation time; **Reset** returns
   to surface deployment and clears the recorder.
6. Download **Receiver CSV** or **Onboard log**. The temperature/depth and
   light/depth graphs use received ascent packets, with depth on the vertical axis.

For an immediate **Python reference-model** regression run, without Gazebo or network ports:

```bash
python3 run.py --demo
```

Results are written to `output/report.json`, `output/receiver.csv` and
`output/onboard.csv`. The default reference controller completes both profiles
in approximately **217.34 simulated seconds**, with 55/55 telemetry-verifiable
points and no bottom contact. That is a result of the configured simulation,
not a guarantee of performance on the physical float.

## Task 3 interpretation

Source: the supplied **2027 EXPLORER Manual_Final_w_CoverPage.pdf**, printed
pages **47–55**, especially pages **50–52**. Manual instructions are requirements
for the simulated task; they do not control this repository's tooling.

| Requirement | Simulation behavior |
| --- | --- |
| Begin at the surface and transmit before descending | Shore receiver gets a deployment packet before motion |
| Two vertical profiles | Surface → hold depth → turn depth → surface, twice |
| Hold the **top** at 2.0 m ±0.33 m | 30 continuous seconds; leaving the band restarts the entire hold |
| Prove the hold | Seven actual readings at five-second intervals |
| Reach 4.0 m with the **top** of the float | Actual depth must reach 4.0 m before ascent sampling is armed |
| Ascent samples | Nine upward-crossing measurements at 4.0, 3.5, 3.0, 2.5, 2.0, 1.5, 1.0, 0.5 and 0.0 m |
| Ascent depth tolerance | Recorded top depth checked within ±0.20 m |
| Temperature/light | Celsius and lux; temperature checked within ±2°C of the synthetic water field |
| Surface transmission | Buffered profile data appears at shore only after the float breaks the surface |
| Minimum ten received packets per profile | Normal run transmits seven hold, nine ascent and one surface-status packet |
| Bottom contact | One −5 penalty per profile, regardless of repeated impacts |
| Championship pool depth | 5.18 m; configurable for regional venues |
| Graphing | Received temperature/light on X, top depth on Y |
| Demonstration time | 900 simulation seconds; expired tasks stop recording and require reset |

A normal run receives **35 packets**: one deployment packet, then 17 per profile.
The onboard log remains separate from shore-received packets. Temperature and
light are synthetic environmental fields, with configurable small sensor noise;
they are not real sensor readings or MATE calibration measurements.

The automatic score covers **55 points** that can be checked from simulation
telemetry. The other **15 points** are the construction/documentation award and
two graph-presentation awards; those require human review. Battery/fuse design,
radio legality, waterproofing and physical safety are not certified by this lab.

## Physics and source model

The confirmed mechanism is **water intake**: motor rotation drives a power screw,
which moves the syringe plunger. Drawing water aboard increases mass at fixed
external displacement, making the float sink. Expelling that water makes it rise.
Increasing an external bladder's volume would instead increase buoyancy; that
alternative is supported by `--backend reference` for experiments; the Gazebo plugin models water intake.

The Gazebo plugin applies buoyancy, intake mass compensation and drag to the CAD body. Gazebo integrates upright vertical motion and floor contacts:

```text
syringe capacity = π × (inner diameter / 2)² × plunger travel
plunger speed   = motor command × maximum RPM / 60 × screw lead
wet mass        = CAD dry mass + water density × syringe water volume
downward force  = weight − submerged buoyancy − quadratic vertical drag
acceleration    = downward force / (wet mass × (1 + added-mass fraction))
```

The motor command is bounded to ±1. Screw travel and speed limit how fast the
water mass can change. Virtual end stops prevent continuous rotation beyond
the configured travel. Zero command holds the screw position; it does not
instantly reset ballast. Surface buoyancy uses a partial-submergence proxy.
The floor contacts the bottom of the complete float, not its top reference.

This is a **1-DOF vertical training model in Gazebo**, constrained upright by a
world-to-body prismatic joint. The plugin compensates forces to represent the
variable water mass and added mass while retaining the CAD dry inertia; collision
impulses use that dry inertia. It is not a general six-axis variable-mass solver. It does not solve
free roll/pitch, lateral currents, structural deformation, flooding failures,
electrical motor torque curves, screw friction or pressure-dependent motor speed.
The plunger actuator is a rate-limited kinematic drive, not a measured motor model.

The supplied CAD contributes:

- Original body, motor, slider and pressure-sensor meshes, without scaling.
- Joint origins, orientations, link colors and total exported mass
  **6.324634171 kg**.
- Body height approximately **490 mm** and the pressure-sensor frame
  **404.202 mm below the top**. Pressure is converted to sensor depth and then
  corrected by this offset to obtain top depth. The actual sensor diaphragm
  location should replace this frame-origin assumption when measured.

`assets/beluga_original.urdf` is preserved verbatim. `assets/model.json` records
mesh hashes, original URDF hash and imported properties. `assets/beluga.urdf`
is a descriptive adaptation with relative mesh paths, nonzero travel/speed and
a screw-to-slider mimic ratio. The original export had zero slider limits.
At startup `beluga/gazebo_backend.py` converts that URDF to
`output/gazebo/beluga_pool.sdf`, using a simple cylindrical hull collision,
original visual meshes and configurable actuator travel. Gazebo's plugin moves
the screw and slider kinematically. The system source is
`gazebo/BelugaBuoyancy.cc`; no ROS parser or autopilot is involved.

The generated world contains a floor at 5.18 m, walls, a visual water surface and
measurement bars every 0.5 m, with the 2 m hold and 4 m turn bars highlighted.
Temperature and light are synthetic fields sampled at the float. Telemetry is
published at 50 Hz **simulation time**, so accelerated runs retain hold timing.
The reference mission uses these plugin readings and the actual Gazebo pose;
the browser does not integrate its own competing physics.

**Dimensional review:** the complete CAD envelope is approximately
179.925 × 180.000 × 490 mm. Page 55 requires height **less than 600 mm** and
diameter/length/width **less than 180 mm**, throughout the mission. The nominal
180 mm CAD width is at the strict boundary and is not automatically compliant.
Verify manufacturing clearance or revise the real design; the simulator has
not silently shrunk the meshes. Documentation, antenna dimensions and physical
measurements still need review.

## Calibration

Edit `config.json`, then restart the server. These important values are
**adjustable assumptions**, because they were absent from the URDF:

| Setting | Initial assumption |
| --- | --- |
| `syringe_inner_diameter_m` | 0.050 m |
| `plunger_travel_m` | 0.120 m |
| `screw_lead_m_per_rev` | 0.002 m per revolution |
| `motor_max_rpm` | 300 RPM at the screw |
| Effective syringe capacity | Approximately 235.6 mL |
| `external_displacement_m3` | Trimmed to neutral buoyancy at half syringe volume |
| Drag / added mass | Approximate values for training |
| Sensor/environment parameters | Synthetic pressure, temperature and illuminance |

Use actual syringe **internal bore**, usable plunger travel, screw **lead**
(not thread pitch for a multi-start screw), measured output-shaft RPM, dry mass
and measured sealed displacement. The CAD meshes are not watertight; their
material volume is **not** a reliable displaced-water volume. The CAD mass may
also differ from the assembled float's measured mass.

For regional depths, change `pool_depth_m`, `hold_depth_m`, `turn_depth_m` and
`sample_spacing_m`. Adjust the reference controller if the calibrated engine
responds very differently. The generated Gazebo URDF and the browser use `config.json` travel directly.

## Arduino code editor and virtual serial monitor

1. Open **Arduino Algorithm Lab** in the dashboard. The provided `.ino` example
   holds a requested depth; the separate **Reference controller** runs the full task.
2. Edit the sketch or **Load .ino**, then **Run on PC**. Compiler errors appear
   below the editor. Successful builds select **Arduino sketch** automatically.
3. Press **Start two profiles** / **Resume** to advance Gazebo. Sketch motor outputs
   drive the rate-limited syringe and pressure/temperature/light come back from
   the plugin. The competition recorder still checks the two-profile task.
4. Read `Serial.print()` / `Serial.println()` in the serial monitor; type `stop`
   or `run` for the provided example. **Stop sketch** stops its motor output;
   ballast remains in the syringe. **Reset** stops the sketch and resets Gazebo.
5. **Save .ino** downloads your editor contents. The last built source is also
   stored in `output/sketch/sketch.cpp` (one automatic include is added).

```cpp
#include <Beluga.h>
void setup() { Serial.begin(115200); }
void loop() {
  Serial.print("Top depth: "); Serial.println(Beluga.depth(), 3);
  Beluga.motor(Beluga.depth() < 2.0 ? 1.0 : -1.0);
  delay(100);
}
```

This short example demonstrates the API, not a stable depth controller.
`Beluga` provides `pressurePa()` (gauge), `depth()` (top depth, pressure corrected
for sensor offset), `temperatureC()`, `lightLux()`, `travelMeters()`, `empty()`,
`full()`, `timeSeconds()`, `takeCommand()` and `motor(-1…1)`. Positive motor draws water in; negative expels it.
`millis()`, `micros()` and `delay()` use simulation time, including pause/speed.
The runner executes at most one loop per 25 ms wall-clock sensor update; use 1×
for algorithm timing work. `delayMicroseconds()` is rounded to milliseconds.

Supported Arduino subset: `String` is `std::string`, `Serial` printing/basic input,
`constrain`, `map`, `pinMode`, `digitalWrite`, `digitalRead`, `analogRead`,
`analogWrite`. Generic optional virtual wiring is direction pin 26, PWM pin 25,
empty/full inputs 32/33; analog input is a 0–60 kPa gauge pressure proxy (12 bit).
This mapping is not a claim about your real wiring. Serial baud is a label,
not a simulated UART bitrate. Input `readStringUntil()` reads currently buffered
text without Arduino's blocking timeout semantics.

**This compiles native C++ with g++, not ESP32 machine code.** It tests control
algorithms against Gazebo, not ESP32 peripherals, interrupts, FreeRTOS, Wi-Fi
libraries, electrical behavior or hard real-time timing. Board-specific libraries
will need adapters or actual ESP32 bench testing. Sketches execute locally as
your user, not in a security sandbox; compile trusted code. Compilation/control
endpoints accept only local same-origin JSON requests.

## USB ESP32 hardware-in-the-loop (HITL)

In USB HITL the **actual ESP32 executes the controller**. Gazebo models water,
pressure, temperature/light, screw motion and buoyancy; sensor frames go to the
board over USB and its motor commands return to the Gazebo plugin. No ROS or
Pixhawk is involved. The physical syringe motor is not driven by the adapter.

1. Install `python3-serial` if missing (`sudo apt install python3-serial`).
2. In the dashboard, download **ESP32 Task 3 firmware**. Extract the ZIP and
   open `beluga_esp32_hitl/beluga_esp32_hitl.ino` in Arduino IDE. Keep `Beluga.h`,
   `Beluga.cpp` and `controller.h` in that same sketch folder.
3. Select your actual ESP32 board/core and USB port, and upload. Close Arduino
   IDE's Serial Monitor so Beluga can own that serial port at 115200 baud.
4. Run `./run_beluga.sh --open`. Espressif USB devices are discovered automatically.
   For generic **CP210x/CH340** USB bridges, select the port in **Hardware in the
   loop · USB** and click **Connect**. Once a board with a unique USB serial number
   completes the Beluga handshake, its identity is remembered for reconnection.
   Other serial hardware is not automatically probed just because it is plugged in.
5. A successful handshake selects **ESP32 USB HITL**, pauses the simulation and
   sets **1× real-time speed**. Press **Start / Resume** when ready. The board
   controls the dive; the PC reference controller does not provide a fallback.
6. The serial monitor shows the board's actual `Serial.print/println/printf`
   output. Type `status` while running the provided Task 3 controller.

If the port reports permission denied on Ubuntu, add your login to `dialout`
(`sudo usermod -aG dialout "$USER"`), then log out and back in. Use the board's
appropriate USB/CDC configuration in Arduino IDE. Connecting an unflashed ESP32
is insufficient: it must run the supplied HITL protocol, not arbitrary firmware.
Native Espressif USB CDC connections assert host DTR/RTS, matching the
[Arduino ESP32 CDC implementation](https://github.com/espressif/arduino-esp32/blob/master/cores/esp32/USBCDC.cpp); USB UART bridges keep those lines deasserted.
The current machine had no visible ESP32 during implementation; firmware/link
behavior was tested using a Linux serial shim, not physical hardware or an
ESP32-target compiler build.

### Run your algorithm on the ESP32

Edit the code panel, then **Export for ESP32**. This downloads the same Arduino
project with your code in `controller.h`, alongside the USB adapter and wrapper.
Upload it in Arduino IDE. **Run on PC** still runs native C++ on the PC; it does
not flash the board or run your code on the ESP32.

The portable virtual-hardware methods are `Beluga.pressurePa()`, `depth()`,
`temperatureC()`, `lightLux()`, `travelMeters()`, `empty()`, `full()`,
`timeSeconds()`, `takeCommand()` and `motor(-1…1)`. The wrapper manages the serial
protocol, calls your `setup()` on connection/reset, and executes your `loop()`
for fresh enabled sensor frames at **20 Hz**. It leaves the algorithm paused
when Gazebo is paused. Keep loop/setup responsive; blocking for a second can
trigger the link watchdog. Use `Beluga.timeSeconds()` for mission timing, since
real-board `millis()` continues while Gazebo is paused. Use `Beluga.takeCommand()`
for monitor input: the adapter owns `Serial` RX. Ordinary `Serial` prints are
forwarded to the dashboard.

Density, gravity and pressure-to-top offset are supplied from `config.json`.
Controller-specific mass, volume and motion constants still need calibration
in your algorithm. The provided complete Task 3 controller uses the default
configuration; exporting the editor's depth-hold example does not turn it into
that complete two-profile controller.

### Disconnect, reset and link protection

- Link loss or a one-second command timeout stops the virtual motor and pauses
  Gazebo, preserving the current syringe volume. It never switches to a software
  controller automatically. Start is blocked until the board reconnects.
- Reconnection selects HITL **paused**; it never resumes a dive automatically.
- Reset returns Gazebo to the surface and rotates the USB session token, resetting
  the supplied board controller and rejecting pre-reset commands.
- Sequence numbers, echoed sensor sequence IDs, age checks and finite-value
  limits reject replayed, delayed, wrong-session and invalid commands.
- HITL locks the simulation to 1×. The supplied adapter emits virtual motor
  commands only; user-written GPIO code still executes on the physical board.

## Optional ESP32 Wi-Fi bench connection

The reference controller works without hardware. To run control logic on a real
ESP32 while simulating the water and sensors on the PC:

```bash
./run_beluga.sh --udp-host 0.0.0.0 --open
```

1. Open `firmware/beluga_esp32/beluga_esp32.ino` in Arduino IDE with the ESP32
   board core. It uses built-in `WiFi` and `WiFiUDP`; no ArduinoJson is needed.
2. Set the Wi-Fi credentials and PC LAN address. Keep its mass, pressure offset,
   syringe bore/travel and displacement constants consistent with `config.json`.
3. Upload it to the ESP32, select **ESP32 Wi-Fi bench link** in the dashboard, and
   click **Start two profiles**. Use **1×** for hardware timing tests.
4. The ESP32 receives virtual sensors, computes the two-profile control sequence,
   and sends motor commands. The simulator integrates their effect on the screw
   and buoyancy. A one-second command timeout stops the simulated motor and
   retains the syringe position. Replay and nonfinite commands are rejected.

Default UDP is localhost-only. `--udp-host 0.0.0.0` permits a bench ESP32 on the
LAN; UDP is not authenticated, so use a trusted local network. Do not connect
this example to real motor pins as if it were complete competition firmware.
It intentionally controls only the virtual mechanism. Real sensor drivers,
motor/limit-switch drivers, onboard data storage and surface radio transmission
remain hardware-integration work.

### Bench protocol, ASCII UDP

ESP32 registers its endpoint:

```text
BELUGA1,HELLO
```

PC → ESP32, 10 Hz:

```text
BELUGA1,SENSOR,float_time_s,gauge_pressure_pa,temperature_c,light_lux,plunger_travel_m,empty_limit,full_limit
```

ESP32 → PC:

```text
BELUGA1,CMD,monotonically_increasing_sequence,motor_command_minus1_to_plus1
```

**The Wi-Fi/UDP bench link does not represent Wi-Fi working underwater.** It
connects a dry ESP32 on the bench to simulated sensors. The simulator's separate
Task-3 recorder buffers dive data and makes shore packets available only at the
surface. The ESP32 sketch is a controller example; the task recorder/shore
receiver are simulation-side reference implementations, not onboard firmware.

## Verification

```bash
python3 -m unittest discover -s tests -v
python3 tests/check_transport.py
python3 run.py --demo
# Against a dedicated Gazebo instance (resets its mission):
python3 tests/check_gazebo.py http://127.0.0.1:8766
# Self-contained Gazebo + firmware serial-shim HITL check:
python3 tests/check_gazebo_hitl.py
```

Tests cover surface equilibrium, pressure/top-depth offset, screw-driven mass
change, complete two-profile evidence, restarting an interrupted hold, the
single-per-profile bottom penalty, calibration errors and the alternate bladder
sign. The loopback integration checks HTTP and the actual ESP32 UDP protocol,
including stale, replayed and nonfinite commands. The Gazebo integration check verifies both profiles (55/55), actual hull/floor
contact, expulsion ascent, reset, compile errors, sketch motor outputs, virtual
sensors, serial input/output and cross-origin request rejection. An isolated
Chromium test also exercised the real WebGL view and UI buttons through both complete profiles
and verified receiver rows, graphs and task result.

![Complete reference task](preview-complete.png)

![Arduino editor and serial monitor](preview-code.png)

## Source layout

- `gazebo/BelugaBuoyancy.cc`: native system plugin (screw, intake mass, buoyancy, drag and virtual sensors).
- `beluga/gazebo_backend.py`: URDF/world generation, Gazebo transport and owned processes.
- `arduino/include/`: documented Arduino subset and `Beluga` virtual hardware API.
- `arduino/runtime.cpp`: simulation-clock sketch runtime.
- `beluga/sketch.py`: native compiler, runner and virtual serial bridge.
- `beluga/hitl.py`: ESP32 discovery, USB protocol, watchdog and reconnection.
- `firmware/beluga_esp32_hitl/`: real-board USB HITL adapter and Task 3 controller.
- `web/`: dashboard, editor, serial monitor and telemetry CAD view.

Generated worlds, binaries and logs are kept in `output/` and `build/`. Use the
browser's mission buttons to start/stop the task recorder; Gazebo's own play
button controls physics only. Gazebo reset returns the float to its initial
surface position and clears the mission when its clock rolls back.
