#include "Beluga.h"
#include <math.h>
#include <stdio.h>
#include <string.h>
BelugaDevice Beluga;
void BelugaDevice::begin(){Serial.begin(115200);}
bool BelugaDevice::connected() const {return session[0] && lastSensor && millis()-lastSensor<1000;}
bool BelugaDevice::resetOccurred(){bool value=changed;changed=false;return value;}
String BelugaDevice::takeCommand(){String value=user;user="";return value;}
void BelugaDevice::motor(double value){output=isfinite(value)?fmax(-1.,fmin(1.,value)):0;}
void BelugaDevice::line(const char *text){
 char token[17]={};
 if(sscanf(text,"BELUGA2,PING,%16[0-9a-f]",token)==1 && strlen(token)==16){
  if(strcmp(session,token)){
   strcpy(session,token);sequence=0;clockS=0;output=0;enabled=false;lastSensor=0;changed=true;user="";
  }
  Serial.printf("\nBELUGA2,READY,%s,ESP32,2\n",session);return;
 }
 double r,g,o;
 if(sscanf(text,"BELUGA2,CONFIG,%16[0-9a-f],%lf,%lf,%lf",token,&r,&g,&o)==4 && !strcmp(session,token)){
  if(isfinite(r)&&isfinite(g)&&isfinite(o)&&r>0&&g>0){rho=r;gravity=g;offset=o;}
  return;
 }
 unsigned long seq;double t,p,temp,lux,pos;int lo,hi,run;
 if(sscanf(text,"BELUGA2,SENSOR,%16[0-9a-f],%lu,%lf,%lf,%lf,%lf,%lf,%d,%d,%d",token,&seq,&t,&p,&temp,&lux,&pos,&lo,&hi,&run)==10 && !strcmp(session,token)){
  if(seq<=sequence || !isfinite(t)||!isfinite(p)||!isfinite(temp)||!isfinite(lux)||!isfinite(pos))return;
  sequence=seq;clockS=t;pressure=p;temperature=temp;light=lux;travel=pos;low=lo;high=hi;enabled=run;
  lastSensor=millis();fresh=true;return;
 }
 char prefix[64];snprintf(prefix,sizeof(prefix),"BELUGA2,USER,%s,",session);
 if(session[0] && !strncmp(text,prefix,strlen(prefix)))user=String(text+strlen(prefix));
}
void BelugaDevice::update(){
 fresh=false;
 while(Serial.available()){
  int c=Serial.read();if(c<0)break;
  if(c=='\n'){buffer[length]=0;line(buffer);length=0;}
  else if(c!='\r'){
   if(length+1<sizeof(buffer))buffer[length++]=(char)c;
   else {length=0;enabled=false;output=0;}
  }
 }
 if(!connected()){enabled=false;output=0;}
}
void BelugaDevice::flush(){
 if(!fresh)return;
 double value=running()?output:0;
 if((low&&value<0)||(high&&value>0))value=0;
 Serial.printf("\nBELUGA2,CMD,%s,%lu,%.6f\n",session,sequence,value);
 fresh=false;
}
