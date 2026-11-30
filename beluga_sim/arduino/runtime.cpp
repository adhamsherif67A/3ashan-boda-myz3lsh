#include "Beluga.h"
#include <atomic>
#include <condition_variable>
#include <mutex>
#include <thread>
#include <iomanip>
namespace {
std::mutex lock,output; std::condition_variable changed;
double clockS=0,pressure=0,temp=24,light=0,travel=0,rho=998,gravity=9.80665,offset=.4042;
bool minLimit=true,maxLimit=false,ended=false; uint64_t sequence=0;
std::string serialInput; std::atomic<double> motorCommand{0};
int direction=1;
void emit(){std::lock_guard<std::mutex> guard(output);std::cerr<<"@BELUGA_MOTOR "<<motorCommand.load()<<std::endl;}
void input(){
 std::string line;
 while(std::getline(std::cin,line)){
  std::istringstream stream(line); char type;stream>>type;
  {std::lock_guard<std::mutex> guard(lock);
   if(type=='C')stream>>rho>>gravity>>offset;
   if(type=='S'){stream>>clockS>>pressure>>temp>>light>>travel>>minLimit>>maxLimit;++sequence;}
   if(type=='I')serialInput+=line.substr(2)+"\n";
  }
  changed.notify_all();if(type=='S')emit();
 }
 {std::lock_guard<std::mutex> guard(lock);ended=true;}changed.notify_all();
}
}
SerialPort Serial;BelugaDevice Beluga;
unsigned long millis(){std::lock_guard<std::mutex> guard(lock);return clockS*1000;}
unsigned long micros(){return millis()*1000;}
void delay(unsigned long ms){std::unique_lock<std::mutex> guard(lock);double target=clockS+ms/1000.;changed.wait(guard,[&]{return ended||clockS>=target;});}
void delayMicroseconds(unsigned int us){delay((us+999)/1000);}
int SerialPort::available(){std::lock_guard<std::mutex> guard(lock);return serialInput.size();}
int SerialPort::read(){std::lock_guard<std::mutex> guard(lock);if(serialInput.empty())return -1;int c=(unsigned char)serialInput[0];serialInput.erase(0,1);return c;}
String SerialPort::readStringUntil(char c){std::lock_guard<std::mutex> guard(lock);size_t n=serialInput.find(c);String out=serialInput.substr(0,n);serialInput.erase(0,n==String::npos?serialInput.size():n+1);return out;}
#define SENSOR(method,value) double BelugaDevice::method() const {std::lock_guard<std::mutex> guard(lock);return value;}
String BelugaDevice::takeCommand(){return Serial.available()?Serial.readStringUntil('\n'):String();}
SENSOR(timeSeconds,clockS)
SENSOR(pressurePa,pressure) SENSOR(depth,pressure/(rho*gravity)-offset)
SENSOR(temperatureC,temp) SENSOR(lightLux,light) SENSOR(travelMeters,travel)
bool BelugaDevice::empty() const {std::lock_guard<std::mutex> guard(lock);return minLimit;}
bool BelugaDevice::full() const {std::lock_guard<std::mutex> guard(lock);return maxLimit;}
void BelugaDevice::motor(double v){motorCommand=std::isfinite(v)?std::clamp(v,-1.,1.):0;emit();}
// Optional generic driver mapping: direction pin 26, PWM pin 25 (0..255),
// empty/full limit inputs 32/33. Real wiring remains firmware-specific.
void pinMode(int,int){}
void digitalWrite(int pin,int value){if(pin==26)direction=value?1:-1;}
int digitalRead(int pin){return pin==32?Beluga.empty():pin==33?Beluga.full():0;}
int analogRead(int){return std::clamp(int(Beluga.pressurePa()/60000*4095),0,4095);}
void analogWrite(int pin,int value){if(pin==25)Beluga.motor(direction*std::clamp(value,0,255)/255.);}
void setup();void loop();
int main(){
 std::thread reader(input);
 {std::unique_lock<std::mutex> guard(lock);changed.wait(guard,[]{return ended||sequence>0;});}
 setup();uint64_t previous=0;
 while(true){
  {std::unique_lock<std::mutex> guard(lock);changed.wait(guard,[&]{return ended||sequence!=previous;});if(ended)break;previous=sequence;}
  loop();
 }
 Beluga.motor(0);reader.join();
}
