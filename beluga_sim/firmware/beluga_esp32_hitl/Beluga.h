#pragma once
#include <Arduino.h>

// Virtual sensors and motor command over USB. No physical motor GPIO is driven.
class BelugaDevice {
 public:
  void begin();
  void update();
  void flush();
  bool connected() const;
  bool running() const { return enabled && connected(); }
  bool newSensor() const { return fresh; }
  bool resetOccurred();
  String takeCommand();
  double pressurePa() const { return pressure; }
  double depth() const { return pressure/(rho*gravity)-offset; }
  double temperatureC() const { return temperature; }
  double lightLux() const { return light; }
  double travelMeters() const { return travel; }
  bool empty() const { return low; }
  bool full() const { return high; }
  double timeSeconds() const { return clockS; }
  void motor(double value);
 private:
  void line(const char *text);
  char buffer[768]={},session[17]={};
  size_t length=0;
  unsigned long sequence=0,lastSensor=0;
  double pressure=0,temperature=24,light=0,travel=0,clockS=0;
  double rho=998,gravity=9.80665,offset=.40420199,output=0;
  bool enabled=false,fresh=false,changed=false,low=true,high=false;
  String user;
};
extern BelugaDevice Beluga;
