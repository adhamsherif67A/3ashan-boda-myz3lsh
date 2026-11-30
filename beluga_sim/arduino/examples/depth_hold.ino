#include <Beluga.h>

// Native Arduino algorithm example. Start at the surface, then hold 2 m.
// The included reference controller still runs the complete Task 3 sequence.
const double TARGET = 2.0;
unsigned long lastReport = 0;
bool enabled = true;
double previousDepth = 0, velocity = 0;
unsigned long previousTime = 0;

void setup() {
  Serial.begin(115200);
  enabled = true; previousTime = 0; previousDepth = 0; velocity = 0; lastReport = 0;
  Serial.println("Beluga ready. Type stop or run in the serial monitor.");
}

void loop() {
  String command = Beluga.takeCommand();
  if (command.length()) {
    if (command == "stop") enabled = false;
    if (command == "run") enabled = true;
    Serial.println(command);
  }
  // Pressure-derived velocity damping. Constants below match config.json defaults;
  // calibrate them to the real syringe and assembled float before bench testing.
  unsigned long now = (unsigned long)(Beluga.timeSeconds()*1000);
  double depth = Beluga.depth();
  double dt = (now-previousTime) / 1000.0;
  if (previousTime && dt > 0) {
    double measuredVelocity = (depth-previousDepth) / dt;
    double alpha = dt / (0.3+dt);
    velocity += alpha * (measuredVelocity-velocity);
  }
  previousTime = now; previousDepth = depth;
  double desiredVelocity = constrain(0.25 * (TARGET-depth), -0.12, 0.12);
  double force = 6.4422 * 1.3 * 0.5 * (desiredVelocity-velocity)
               + 0.5 * 998 * 0.85 * 0.0254469 * velocity * fabs(velocity);
  double targetFill = constrain(0.5 + force / (9.80665 * 998 * 0.000235619), 0.0, 1.0);
  double currentFill = Beluga.travelMeters() / 0.12;
  Beluga.motor(enabled ? constrain(8.0 * (targetFill-currentFill), -1.0, 1.0) : 0);
  if (millis() - lastReport >= 500) {
    lastReport = millis();
    Serial.print("depth="); Serial.print(Beluga.depth(), 3);
    Serial.print(" m, temperature="); Serial.println(Beluga.temperatureC(), 2);
  }
  delay(20);
}
