/* USB hardware-in-the-loop. Select an ESP32 board in Arduino IDE.
 * This runs your controller on the ESP32 and drives only the Gazebo motor.
 */
#include "Beluga.h"
#define setup user_setup
#define loop user_loop
#include "controller.h"
#undef setup
#undef loop

void setup(){Beluga.begin();user_setup();}
void loop(){
 Beluga.update();
 if(Beluga.resetOccurred())user_setup();
 if(Beluga.newSensor()){
  if(Beluga.running())user_loop();
  else Beluga.motor(0);
  Beluga.flush();
 }
 delay(1);
}
