#include <math.h>
// Match engine calibration to config.json. Sensor pressure conversion is
// delivered automatically, but mass/actuator/controller constants are yours.
constexpr float RHO=998, G=9.80665, DRY_MASS_KG=6.32463417f;
constexpr float TRAVEL_M=.12f, CAPACITY_M3=3.14159265f*.05f*.05f*.25f*TRAVEL_M;
constexpr float SEALED_VOLUME_M3=DRY_MASS_KG/RHO+CAPACITY_M3*.5f;
enum Stage { DESCEND_HOLD,HOLD,DESCEND_TURN,ASCEND,SURFACE,DONE };
Stage stage=DESCEND_HOLD;
int profile=1;
float previousTime=-1,previousDepth=0,velocity=0,holdStart=-1,surfacedAt=0,lastReport=-1;
float bound(float x,float lo,float hi){return fmaxf(lo,fminf(hi,x));}
void setup(){
 stage=DESCEND_HOLD;profile=1;holdStart=-1;previousTime=-1;velocity=0;lastReport=-1;
 Serial.println("ESP32 USB HITL ready: controller runs here; Gazebo supplies sensors.");
}
void loop(){
 float now=Beluga.timeSeconds(),depth=Beluga.depth();
 String command=Beluga.takeCommand();
 if(command=="status")Serial.printf("profile=%d stage=%d top=%.3f m\n",profile,(int)stage,depth);
 if(previousTime>=0 && now<=previousTime){Beluga.motor(0);return;}
 if(previousTime>=0){
  float dt=now-previousTime,estimate=bound((depth-previousDepth)/dt,-.5f,.5f);
  velocity+=(dt/(.3f+dt))*(estimate-velocity);
 }
 previousTime=now;previousDepth=depth;
 if(stage==DESCEND_HOLD || stage==HOLD){
  if(fabsf(depth-2)<=.33f){if(holdStart<0)holdStart=now;stage=HOLD;if(now-holdStart>=30)stage=DESCEND_TURN;}
  else {holdStart=-1;stage=DESCEND_HOLD;}
 }else if(stage==DESCEND_TURN && depth>=4)stage=ASCEND;
 else if(stage==ASCEND && depth<=0 && velocity<=0){stage=SURFACE;surfacedAt=now;}
 else if(stage==SURFACE && now-surfacedAt>=2){if(profile++<2){stage=DESCEND_HOLD;holdStart=-1;}else stage=DONE;}
 float target=(stage==DESCEND_HOLD||stage==HOLD)?2:(stage==DESCEND_TURN?4.05f:-.03f);
 float desiredVelocity=bound(.25f*(target-depth),-.12f,.12f);
 float fill=bound(Beluga.travelMeters()/TRAVEL_M,0,1),mass=DRY_MASS_KG+RHO*CAPACITY_M3*fill;
 float drag=.5f*RHO*.85f*(3.14159265f*.09f*.09f)*velocity*fabsf(velocity);
 float force=mass*1.3f*.5f*(desiredVelocity-velocity)+drag;
 float desiredFill=(RHO*SEALED_VOLUME_M3-DRY_MASS_KG+force/G)/(RHO*CAPACITY_M3);
 float motor=bound((bound(desiredFill,0,1)-fill)*10,-1,1);
 if(stage==DONE)motor=-1;
 Beluga.motor(motor);
 if(now-lastReport>=.5f){
  Serial.printf("t=%.2f top=%.3f m profile=%d stage=%d motor=%.3f\n",now,depth,profile,(int)stage,motor);lastReport=now;
 }
}
