/* Beluga ESP32 virtual-sensor bench controller.
 * Arduino ESP32 core only: WiFi + WiFiUDP. No ROS, MAVLink or Pixhawk.
 * This sketch drives the SIMULATED screw, not physical motor pins.
 * Match the calibration below to config.json before connecting.
 */
#include <WiFi.h>
#include <WiFiUdp.h>
#include <math.h>

const char *WIFI_SSID = "CHANGE_ME";
const char *WIFI_PASSWORD = "CHANGE_ME";
IPAddress SIM_IP(192,168,1,100);  // PC address on the same LAN
constexpr uint16_t SIM_PORT = 9898;
constexpr float RHO = 998.0f, G = 9.80665f;
constexpr float SENSOR_BELOW_TOP_M = 0.40420199f;
constexpr float DRY_MASS_KG = 6.32463417f;
constexpr float SYRINGE_BORE_M = 0.05f, TRAVEL_M = 0.12f;
constexpr float CAPACITY_M3 = 3.14159265f*SYRINGE_BORE_M*SYRINGE_BORE_M*.25f*TRAVEL_M;
constexpr float SEALED_VOLUME_M3 = DRY_MASS_KG/RHO + CAPACITY_M3*.5f;
constexpr float HOLD_M = 2.0f, TURN_M = 4.0f, HOLD_BAND_M = .33f;

enum Stage { DESCEND_HOLD, HOLD, DESCEND_TURN, ASCEND, SURFACE, DONE };
Stage stage = DESCEND_HOLD;
WiFiUDP udp;
uint32_t sequence = 0, receivedAt = 0, helloAt = 0;
int profile = 1;
float previousTime = -1, previousDepth = 0, velocity = 0, holdStart = -1, surfacedAt = 0;
float lastTime = -1;

float bound(float x,float lo,float hi) { return fmaxf(lo,fminf(hi,x)); }
void sendMotor(float command) {
    char text[80];
    snprintf(text,sizeof(text),"BELUGA1,CMD,%lu,%.5f\n",(unsigned long)++sequence,command);
    udp.beginPacket(SIM_IP,SIM_PORT);udp.write((uint8_t*)text,strlen(text));udp.endPacket();
}
void resetController() {
    stage=DESCEND_HOLD;profile=1;holdStart=-1;previousTime=-1;velocity=0;
}
void setup() {
    Serial.begin(115200);
    WiFi.begin(WIFI_SSID,WIFI_PASSWORD);
    while(WiFi.status()!=WL_CONNECTED) { delay(250); }
    udp.begin(9899);
    Serial.println("Beluga bench ready. Select ESP32 controller, then start the simulator task.");
}
void loop() {
    if(millis()-helloAt>1000) {
        udp.beginPacket(SIM_IP,SIM_PORT);udp.print("BELUGA1,HELLO");udp.endPacket();helloAt=millis();
    }
    if(udp.parsePacket()) {
        char text[240];int n=udp.read(text,sizeof(text)-1);text[n]='\0';
        float now,pressure,temperature,light,travel;int low,high;
        if(sscanf(text,"BELUGA1,SENSOR,%f,%f,%f,%f,%f,%d,%d",&now,&pressure,&temperature,&light,&travel,&low,&high)==7) {
            receivedAt=millis();
            if(lastTime>=0 && now<lastTime-.1f) resetController();
            lastTime=now;
            // A paused simulator sends repeated timestamps. Do not advance
            // the controller, finite differences or the 30-second hold clock.
            if(previousTime>=0 && now<=previousTime) { sendMotor(0);return; }
            float depth=pressure/(RHO*G)-SENSOR_BELOW_TOP_M;
            if(previousTime>=0) {
                float estimate=(depth-previousDepth)/(now-previousTime);
                velocity=.85f*velocity+.15f*bound(estimate,-.5f,.5f);
            }
            previousTime=now;previousDepth=depth;
            if(stage==DESCEND_HOLD || stage==HOLD) {
                if(fabsf(depth-HOLD_M)<=HOLD_BAND_M) {
                    if(holdStart<0) holdStart=now;
                    stage=HOLD;
                    if(now-holdStart>=30) stage=DESCEND_TURN;
                } else { holdStart=-1;stage=DESCEND_HOLD; }
            } else if(stage==DESCEND_TURN && depth>=TURN_M) stage=ASCEND;
            else if(stage==ASCEND && depth<=0 && velocity<=0) { stage=SURFACE;surfacedAt=now; }
            else if(stage==SURFACE && now-surfacedAt>=2) {
                if(profile++<2) { stage=DESCEND_HOLD;holdStart=-1; }
                else stage=DONE;
            }
            float target=(stage==DESCEND_HOLD || stage==HOLD)?HOLD_M:(stage==DESCEND_TURN?TURN_M+.05f:-.03f);
            float desiredVelocity=bound(.25f*(target-depth),-.12f,.12f);
            float mass=DRY_MASS_KG+RHO*CAPACITY_M3*bound(travel/TRAVEL_M,0,1);
            float drag=.5f*RHO*.85f*(3.14159265f*.09f*.09f)*velocity*fabsf(velocity);
            float force=mass*1.3f*.5f*(desiredVelocity-velocity)+drag;
            float desiredFill=(RHO*SEALED_VOLUME_M3-DRY_MASS_KG+force/G)/(RHO*CAPACITY_M3);
            float motor=bound((bound(desiredFill,0,1)-travel/TRAVEL_M)*10,-1,1);
            if(stage==DONE) motor=-1;  // empty syringe, float at surface
            if((low && motor<0)||(high && motor>0)) motor=0;
            sendMotor(motor);
            Serial.printf("t=%.2f top=%.3f m pressure=%.1f Pa T=%.2f C light=%.1f lux profile=%d state=%d motor=%.3f\n",now,depth,pressure,temperature,light,profile,(int)stage,motor);
        }
    }
    if(receivedAt && millis()-receivedAt>1000) {
        sendMotor(0);receivedAt=0;
        Serial.println("Sensor timeout: motor stopped; syringe position retained.");
    }
    delay(2);
}
