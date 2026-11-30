#pragma once
#include "Arduino.h"
// Units: metres, seconds, pascals (gauge), degrees C, lux.
// Motor positive: draw water into syringe. Negative: expel it.
struct BelugaDevice {
 String takeCommand();
 double timeSeconds() const;
 double pressurePa() const; double depth() const; double temperatureC() const;
 double lightLux() const; double travelMeters() const; bool empty() const; bool full() const;
 void motor(double command);
};
extern BelugaDevice Beluga;
