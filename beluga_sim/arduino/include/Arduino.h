#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <sstream>
#include <string>
#include <iostream>
using String=std::string;
using byte=uint8_t;
constexpr int INPUT=0, OUTPUT=1, INPUT_PULLUP=2, HIGH=1, LOW=0;
unsigned long millis();
unsigned long micros();
void delay(unsigned long ms);
void delayMicroseconds(unsigned int us);
void pinMode(int,int);
void digitalWrite(int,int);
int digitalRead(int);
int analogRead(int);
void analogWrite(int,int);
struct SerialPort {
 void begin(unsigned long) {}
 operator bool() const {return true;}
 int available(); int read(); String readStringUntil(char);
 template<class T> void print(const T &v) {std::cout<<v<<std::flush;}
 void print(double v,int digits) {std::ostringstream s;s.setf(std::ios::fixed);s.precision(digits);s<<v;print(s.str());}
 void println() {print("\n");}
 template<class T> void println(const T &v) {print(v);println();}
 void println(double v,int digits) {print(v,digits);println();}
};
extern SerialPort Serial;
template<class T> T constrain(T value,T low,T high){return std::clamp(value,low,high);}
inline long map(long v,long a,long b,long c,long d){return c+(v-a)*(d-c)/(b-a);}
