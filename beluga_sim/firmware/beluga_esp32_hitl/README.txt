BELUGA ESP32 USB HITL

1. Extract this folder. Open beluga_esp32_hitl.ino in Arduino IDE.
2. Install/select the Arduino ESP32 board core and your actual ESP32 board/port.
3. Upload once, then CLOSE Arduino IDE Serial Monitor to release the USB port.
4. Start Beluga with ./run_beluga.sh --open.
5. An Espressif USB device auto-connects after the firmware handshake. For
   CP210x/CH340 USB bridges, select the port and click Connect in the dashboard.
6. The dashboard selects ESP32 USB HITL while paused, at 1x. Press Start/Resume.

controller.h is the algorithm. The default download runs Task 3; exporting from
   the editor replaces controller.h with your code. The wrapper calls your setup
   again on a new session/reset and calls loop for each fresh enabled sensor frame.
Use Beluga.pressurePa(), depth(), temperatureC(), lightLux(), travelMeters(),
   empty(), full(), timeSeconds(), motor(-1..1). Use Beluga.takeCommand() for
   serial monitor input; Serial.print/println/printf appear in the dashboard.
The USB protocol owns Serial RX; do not consume it with Serial.read() yourself.
Keep setup/loop responsive: long blocking delays can trigger the 1-second link
   watchdog. millis() on the real ESP32 is real board uptime; timeSeconds() is
   Gazebo time and pauses/resets with the simulation.
Calibration: density/gravity/pressure offset are supplied from config.json.
   Controller-specific mass, syringe travel/volume and displacement constants
   in controller.h must match your measured configuration.
This adapter sends virtual motor commands only. It never drives physical GPIO.
   User-written GPIO code still runs on the actual ESP32.
