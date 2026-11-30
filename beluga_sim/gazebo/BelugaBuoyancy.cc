// Standalone Gazebo Harmonic system. No ROS or autopilot dependency.
#include <algorithm>
#include <chrono>
#include <cmath>
#include <mutex>
#include <random>
#include <gz/sim/System.hh>
#include <gz/sim/Model.hh>
#include <gz/sim/Link.hh>
#include <gz/sim/Joint.hh>
#include <gz/transport/Node.hh>
#include <gz/msgs/double.pb.h>
#include <gz/msgs/double_v.pb.h>
#include <gz/plugin/Register.hh>

namespace beluga {
class Buoyancy : public gz::sim::System,
                 public gz::sim::ISystemConfigure,
                 public gz::sim::ISystemPreUpdate,
                 public gz::sim::ISystemPostUpdate,
                 public gz::sim::ISystemReset {
 public:
  void Configure(const gz::sim::Entity &entity,
      const std::shared_ptr<const sdf::Element> &sdf,
      gz::sim::EntityComponentManager &ecm, gz::sim::EventManager &) override {
    const gz::sim::Model model(entity);
    link = gz::sim::Link(model.LinkByName(ecm,"base_link"));
    slider = gz::sim::Joint(model.JointByName(ecm,"slider_joint"));
    motor = gz::sim::Joint(model.JointByName(ecm,"motor_joint"));
    link.EnableVelocityChecks(ecm);
    auto get=[&](const char *name,double fallback){return sdf->Get<double>(name,fallback).first;};
    dry=get("dry_mass",6.324634171);rho=get("density",998);gravity=get("gravity",9.80665);
    volume=get("displacement",.006455);capacity=get("capacity",.000235619);
    travel=get("travel",.12);lead=get("screw_lead",.002);rpm=get("rpm",300);
    top=get("top_z",.31445199);bottom=get("bottom_z",-.175548);
    pool=get("pool_depth",5.18);offset=get("sensor_offset",.40420199);
    drag=get("drag",.85);area=get("area",.0254469);added=get("added_mass",.3);
    surfaceTemp=get("temperature",24);gradient=get("temperature_gradient",.22);
    surfaceLight=get("light",1800);attenuation=get("attenuation",.45);
    pNoise=get("pressure_noise",12);tNoise=get("temperature_noise",.02);lNoise=get("light_noise",1);
    telemetry=node.Advertise<gz::msgs::Double_V>("/beluga/state");
    node.Subscribe("/beluga/motor_cmd",&Buoyancy::Command,this);
  }

  void Command(const gz::msgs::Double &msg) {
    std::lock_guard<std::mutex> lock(mutex);
    command=std::isfinite(msg.data())?std::clamp(msg.data(),-1.,1.):0.;
    received=std::chrono::steady_clock::now();
  }

  void PreUpdate(const gz::sim::UpdateInfo &info,gz::sim::EntityComponentManager &ecm) override {
    if(info.paused)return;
    const double dt=std::chrono::duration<double>(info.dt).count();
    double input=0;
    {
      std::lock_guard<std::mutex> lock(mutex);
      if(std::chrono::steady_clock::now()-received<std::chrono::seconds(1))input=command;
    }
    if((fill<=0 && input<0)||(fill>=1 && input>0))input=0;
    applied=input;fill=std::clamp(fill+input*rpm/60.*lead/travel*dt,0.,1.);
    if(slider.Valid(ecm))slider.ResetPosition(ecm,{fill*travel});
    if(motor.Valid(ecm))motor.ResetPosition(ecm,{fill*travel/lead*2.*M_PI});
    const auto pose=link.WorldPose(ecm);
    const auto velocity=link.WorldLinearVelocity(ecm);
    if(!pose || !velocity)return;
    const double depth=-(pose->Pos().Z()+top),down=-velocity->Z();
    const double fraction=std::clamp(1.+depth/(top-bottom),0.,1.);
    const double wet=dry+rho*capacity*fill;
    // Gazebo retains the CAD dry inertia. This equivalent force accounts for
    // changing intake mass plus added-water inertia in the constrained heave DOF.
    const double netUp=rho*volume*fraction*gravity-wet*gravity+
        .5*rho*drag*area*down*std::abs(down);
    const double force=dry*gravity+dry*netUp/(wet*(1.+added));
    link.AddWorldWrench(ecm,{0,0,force},{0,0,0});
  }

  void PostUpdate(const gz::sim::UpdateInfo &info,const gz::sim::EntityComponentManager &ecm) override {
    const auto now=std::chrono::steady_clock::now();
    const double seconds=std::chrono::duration<double>(info.simTime).count();
    if(info.paused ? now-lastPublish<std::chrono::milliseconds(200)
                   : seconds-lastSimPublish<.019999)return;
    lastPublish=now;lastSimPublish=seconds;
    const auto pose=link.WorldPose(ecm);const auto velocity=link.WorldLinearVelocity(ecm);
    if(!pose)return;
    const double depth=-(pose->Pos().Z()+top),v=velocity?-velocity->Z():0.;
    const double sensor=std::max(0.,depth+offset);
    std::normal_distribution<double> normal(0.,1.);
    const double pressure=std::max(0.,rho*gravity*sensor+normal(rng)*pNoise);
    const double temperature=surfaceTemp-gradient*std::max(0.,depth)+normal(rng)*tNoise;
    const double light=std::max(0.,surfaceLight*std::exp(-attenuation*std::max(0.,depth))+normal(rng)*lNoise);
    gz::msgs::Double_V msg;
    for(double value:{std::chrono::duration<double>(info.simTime).count(),depth,v,fill,applied,
          depth+top-bottom>=pool-.001?1.:0.,pressure,temperature,light})msg.add_data(value);
    telemetry.Publish(msg);
  }

  void Reset(const gz::sim::UpdateInfo &,gz::sim::EntityComponentManager &) override { Clear(); }
  void Clear(){std::lock_guard<std::mutex> lock(mutex);fill=applied=command=0;received={};lastPublish={};lastSimPublish=-1;rng.seed(2027);}

 private:
  gz::sim::Link link;
  gz::sim::Joint slider,motor;
  double dry=0,rho=998,gravity=9.80665,volume=0,capacity=0,travel=.12,lead=.002,rpm=300;
  double top=.31445,bottom=-.17555,pool=5.18,offset=.4042,drag=.85,area=.02545,added=.3;
  double surfaceTemp=24,gradient=.22,surfaceLight=1800,attenuation=.45,pNoise=12,tNoise=.02,lNoise=1;
  double fill=0,applied=0,command=0;
  double lastSimPublish=-1;
  std::mutex mutex;
  std::mt19937 rng{2027};
  std::chrono::steady_clock::time_point received{},lastPublish{};
  gz::transport::Node::Publisher telemetry;
  gz::transport::Node node;
};
}
GZ_ADD_PLUGIN(beluga::Buoyancy,gz::sim::System,beluga::Buoyancy::ISystemConfigure,
             beluga::Buoyancy::ISystemPreUpdate,beluga::Buoyancy::ISystemPostUpdate,
             beluga::Buoyancy::ISystemReset)
