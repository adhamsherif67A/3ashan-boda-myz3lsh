#pragma once
// Linux serial shim for testing the firmware protocol; not an ESP32 emulator.
#include <iostream>
#include <chrono>
#include <cmath>
#include <cstdarg>
#include <cstdio>
#include <string>
#include <thread>
#include <poll.h>
#include <unistd.h>
using String=std::string;
inline unsigned long millis(){static auto start=std::chrono::steady_clock::now();return std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now()-start).count()+1;}
inline void delay(unsigned long ms){std::this_thread::sleep_for(std::chrono::milliseconds(ms));}
struct TestSerial {
 void begin(unsigned long){}
 int available(){pollfd fd{0,POLLIN,0};return poll(&fd,1,0)>0;}
 int read(){unsigned char value;return ::read(0,&value,1)==1?value:-1;}
 template<class T>void print(const T &v){std::cout<<v<<std::flush;}
 void print(double v,int digits){printf("%.*f",digits,v);}
 void println(){printf("\n");}
 template<class T>void println(const T &v){print(v);println();}
 void println(double v,int digits){print(v,digits);println();}
 int printf(const char *format,...){va_list args;va_start(args,format);int result=vprintf(format,args);va_end(args);return result;}
};
#include <iostream>
extern TestSerial Serial;
template<class T>T constrain(T v,T a,T b){return fmax(a,fmin(b,v));}
