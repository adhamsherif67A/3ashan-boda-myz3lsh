"""Gazebo transport/process integration, without ROS."""
import math
import os
from pathlib import Path
import signal
import subprocess
import threading
import time
import uuid
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]


def build_plugin():
    library=ROOT/'build/gazebo/libbeluga-buoyancy.so'
    sources=[ROOT/'gazebo/BelugaBuoyancy.cc',ROOT/'gazebo/CMakeLists.txt']
    if library.exists() and all(p.stat().st_mtime<=library.stat().st_mtime for p in sources):return
    env=dict(os.environ,CCACHE_DISABLE='1')
    (ROOT/'output').mkdir(exist_ok=True)
    with (ROOT/'output/gazebo-build.log').open('w') as log:
        subprocess.run(['cmake','-S',str(ROOT/'gazebo'),'-B',str(ROOT/'build/gazebo'),'-DCMAKE_BUILD_TYPE=Release'],env=env,stdout=log,stderr=log,check=True)
        subprocess.run(['cmake','--build',str(ROOT/'build/gazebo'),'-j2'],env=env,stdout=log,stderr=log,check=True)


def generate_world(config):
    folder=ROOT/'output/gazebo';folder.mkdir(parents=True,exist_ok=True)
    robot=ET.parse(ROOT/'assets/beluga.urdf').getroot()
    for element in robot.iter():
        for key in ('name','link'):
            if element.get(key):element.set(key,element.get(key).replace(' ','_'))
    for link in robot.findall('link'):
        for collision in list(link.findall('collision')):link.remove(collision)
        for visual in link.findall('visual'):
            material=visual.find('material')
            if material is not None:material.set('name','beluga_'+link.get('name'))
    for mesh in robot.findall('.//mesh'):
        mesh.set('filename',str((ROOT/'assets'/mesh.get('filename')).resolve()))
    slider=robot.find("joint[@name='slider_joint']")
    for mimic in list(slider.findall('mimic')):slider.remove(mimic)
    slider.find('limit').set('effort','200')  # unused: plugin commands kinematic screw position
    slider.find('limit').set('upper',str(config['plunger_travel_m']))
    slider.find('limit').set('velocity',str(config['screw_lead_m_per_rev']*config['motor_max_rpm']/60))
    height=config['top_z_m']-config['bottom_z_m'];center=(config['top_z_m']+config['bottom_z_m'])/2
    base=robot.find("link[@name='base_link']")
    collision=ET.SubElement(base,'collision',name='hull_contact')
    ET.SubElement(collision,'origin',xyz=f'0 0 {center}')
    ET.SubElement(ET.SubElement(collision,'geometry'),'cylinder',radius='.09',length=str(height))
    urdf=folder/'beluga.urdf';ET.ElementTree(robot).write(urdf)
    model=ET.fromstring(subprocess.check_output(['gz','sdf','-p',str(urdf)],stderr=subprocess.DEVNULL)).find('model')
    model.set('name','beluga')
    rho=config['water_density_kg_m3'];volume=config['external_displacement_m3'];mass=config['mass_dry_kg']
    initial_depth=-height*(1-mass/(rho*volume))
    ET.SubElement(model,'pose').text=f'0 0 {-config["top_z_m"]-initial_depth} 0 0 0'
    # Task-3 training constrains the float upright; Gazebo solves heave and
    # floor contact. Internal screw links retain the original CAD geometry.
    joint=ET.SubElement(model,'joint',name='world_heave',type='prismatic')
    ET.SubElement(joint,'parent').text='world';ET.SubElement(joint,'child').text='base_link'
    ET.SubElement(joint,'pose',relative_to='base_link').text='0 0 0 0 0 0'
    axis=ET.SubElement(joint,'axis');ET.SubElement(axis,'xyz').text='0 0 1'
    limits=ET.SubElement(axis,'limit');ET.SubElement(limits,'lower').text='-10';ET.SubElement(limits,'upper').text='2'
    plugin=ET.SubElement(model,'plugin',filename='libbeluga-buoyancy.so',name='beluga::Buoyancy')
    mapping={'dry_mass':'mass_dry_kg','density':'water_density_kg_m3','gravity':'gravity_m_s2','displacement':'external_displacement_m3','travel':'plunger_travel_m','screw_lead':'screw_lead_m_per_rev','rpm':'motor_max_rpm','top_z':'top_z_m','bottom_z':'bottom_z_m','pool_depth':'pool_depth_m','sensor_offset':'pressure_sensor_offset_m','drag':'drag_coefficient','area':'reference_area_m2','added_mass':'added_mass_fraction','temperature':'surface_temperature_c','temperature_gradient':'temperature_gradient_c_m','light':'surface_light_lux','attenuation':'light_attenuation_per_m','pressure_noise':'pressure_noise_pa','temperature_noise':'temperature_noise_c','light_noise':'light_noise_lux'}
    for key,source in mapping.items():ET.SubElement(plugin,key).text=str(config[source])
    ET.SubElement(plugin,'capacity').text=str(math.pi*(config['syringe_inner_diameter_m']/2)**2*config['plunger_travel_m'])
    world=ET.fromstring('''<sdf version="1.9"><world name="beluga_pool">
      <gravity>0 0 -9.80665</gravity><physics name="physics" type="ignored"><max_step_size>0.002</max_step_size><real_time_factor>1</real_time_factor></physics>
      <plugin filename="gz-sim-physics-system" name="gz::sim::systems::Physics"/>
      <plugin filename="gz-sim-user-commands-system" name="gz::sim::systems::UserCommands"/>
      <plugin filename="gz-sim-scene-broadcaster-system" name="gz::sim::systems::SceneBroadcaster"/>
      <scene><grid>false</grid><ambient>0.8 0.8 0.8 1</ambient><background>0.65 0.85 0.93 1</background><shadows>false</shadows></scene>
      <light name="pool_light" type="directional"><pose>0 0 5 0 0 0</pose><diffuse>0.9 0.9 0.9 1</diffuse><direction>0.2 -0.4 -1</direction></light>
    </world></sdf>''')
    w=world.find('world');w.find('gravity').text=f'0 0 {-config["gravity_m_s2"]}'
    def box(name,pose,size,color,contact=True):
        item=ET.fromstring(f'<model name="{name}"><static>true</static><pose>{pose}</pose><link name="body"><visual name="visual"><geometry><box><size>{size}</size></box></geometry><material><ambient>{color}</ambient><diffuse>{color}</diffuse></material></visual></link></model>')
        if contact:
            coll=ET.SubElement(item.find('link'),'collision',name='contact');geo=ET.SubElement(coll,'geometry');ET.SubElement(ET.SubElement(geo,'box'),'size').text=size
        w.append(item)
    depth=config['pool_depth_m']
    box('floor',f'0 0 {-depth-.05} 0 0 0','4 4 .1','.5 .75 .83 1')
    box('back_wall',f'0 2.05 {-depth/2} 0 0 0',f'4 .1 {depth}','.55 .8 .88 .45')
    box('side_wall',f'-2.05 0 {-depth/2} 0 0 0',f'.1 4 {depth}','.55 .8 .88 .35')
    box('water_surface','0 0 0 0 0 0','4 4 .002','.1 .5 .75 .12',False)
    for i in range(round(config['turn_depth_m']/config['sample_spacing_m'])+1):
        d=i*config['sample_spacing_m'];color='.05 .7 .45 1' if abs(d-config['hold_depth_m'])<.001 else '.9 .6 .1 1' if abs(d-config['turn_depth_m'])<.001 else '.2 .6 .8 .55'
        box(f'depth_{d:.1f}m',f'.7 0 {-d} 0 0 0','1.3 .015 .015',color,False)
    w.append(model)
    # Ogre uses visual transparency; material alpha alone is not sufficient.
    for visual in w.findall('.//visual'):
        diffuse=visual.find('material/diffuse')
        if diffuse is not None:
            rgba=[float(x) for x in diffuse.text.split()]
            if len(rgba)==4:
                ET.SubElement(visual,'transparency').text=str(1-rgba[3])
                for color in visual.findall('material/*'):
                    if color.tag in ('diffuse','ambient'):color.text=' '.join(color.text.split()[:3])+ ' 1'
    ET.indent(world);path=folder/'beluga_pool.sdf';ET.ElementTree(world).write(path)
    return path


class GazeboBackend:
    def __init__(self, sim, gui=True):
        if sim.config['engine_type']!='water_intake':raise ValueError('Gazebo backend currently models Beluga water intake only')
        build_plugin();self.sim=sim;self.gui=None;self.process=None;self.ready=threading.Event()
        self.control_lock=threading.RLock()
        self.reset_complete=threading.Event()
        os.environ['GZ_PARTITION']='beluga-'+uuid.uuid4().hex
        self.env=dict(os.environ)
        self.env['GZ_SIM_SYSTEM_PLUGIN_PATH']=str(ROOT/'build/gazebo')+':'+self.env.get('GZ_SIM_SYSTEM_PLUGIN_PATH','')
        self.env['GZ_SIM_RESOURCE_PATH']=str(ROOT/'assets')+':'+self.env.get('GZ_SIM_RESOURCE_PATH','')
        from gz.transport13 import Node
        from gz.msgs10.double_pb2 import Double
        from gz.msgs10.double_v_pb2 import Double_V
        self.Double=Double;self.node=Node();self.publisher=self.node.advertise('/beluga/motor_cmd',Double)
        self.node.subscribe(Double_V,'/beluga/state',self.receive)
        path=generate_world(sim.config)
        self.log=(ROOT/'output/gazebo.log').open('w')
        self.process=subprocess.Popen(['gz','sim','-s',str(path)],env=self.env,stdout=self.log,stderr=self.log,start_new_session=True)
        if not self.ready.wait(25):
            self.close();raise RuntimeError('Gazebo did not publish state; see output/gazebo.log')
        if gui and self.env.get('DISPLAY'):self.open_gui()

    def receive(self,msg):
        values=list(msg.data)
        if len(values)!=9 or not all(math.isfinite(v) for v in values):return
        t,depth,velocity,fill,motor,contact,pressure,temp,light=values
        with self.sim.lock:
            m=self.sim.model
            if t<m.time-.1:
                self.sim.task.reset();self.sim.running=False
            m.time=t;m.depth=depth;m.velocity=velocity;m.fill=fill;m.motor=motor;m.contact=bool(contact)
            c=self.sim.config;sensor=pressure/(c['water_density_kg_m3']*c['gravity_m_s2'])
            self.sim.latest=dict(company=c['company_number'],time_s=round(t,3),pressure_pa=round(pressure,2),pressure_kpa=round(pressure/1000,4),sensor_depth_m=round(sensor,4),depth_top_m=round(sensor-c['pressure_sensor_offset_m'],4),temperature_c=round(temp,3),light_lux=round(light,2))
            # Return the single Gazebo sensor snapshot to every recorder/reader.
            m.readings=lambda:dict(self.sim.latest)
            if self.sim.running:
                self.sim.task.update(m)
                if self.sim.task.phase in ('COMPLETE','TIME_EXPIRED'):self.sim.running=False
        self.ready.set()
        if t==0 and fill==0:self.reset_complete.set()

    def command(self,value):self.publisher.publish(self.Double(data=float(value)))

    def service(self,name,kind,request):
        with self.control_lock:
            result=subprocess.run(['gz','service','-s',f'/world/beluga_pool/{name}','--reqtype',kind,
                '--reptype','gz.msgs.Boolean','--timeout','5000','--req',request],env=self.env,capture_output=True,text=True,timeout=8)
            if result.returncode or 'data: true' not in result.stdout:raise RuntimeError(f'Gazebo {name} failed: {result.stdout} {result.stderr}')

    def pause(self,paused):self.service('control','gz.msgs.WorldControl','pause: '+str(paused).lower())
    def reset(self):
        # WorldControl replies acknowledge queueing, not completed reset. A
        # concurrent pause request can replace a queued reset, so hold other
        # control requests until the zero-time physics snapshot arrives.
        with self.control_lock:
            self.command(0);self.reset_complete.clear()
            self.service('control','gz.msgs.WorldControl','pause: true reset: {all: true}')
            if not self.reset_complete.wait(5):raise RuntimeError('Gazebo reset did not reach its initial state')
    def speed(self,value):self.service('set_physics','gz.msgs.Physics',f'real_time_factor: {value}')

    def open_gui(self):
        if self.gui and self.gui.poll() is None:return
        template=Path('/usr/share/gz/gz-sim8/gui/gui.config').read_text()
        template=template.replace('<camera_pose>-6 0 6 0 0.5 0</camera_pose>','<camera_pose>3 -8 0.3 0 0.3 1.93</camera_pose>').replace('name="quick_start" show_again="true"','name="quick_start" show_again="false"')
        root=ET.fromstring('<config>'+template.replace('<?xml version="1.0"?>','')+'</config>')
        for plugin in list(root.findall('plugin')):
            if plugin.get('filename') in ('ComponentInspector','EntityTree','Shapes','Lights','TransformControl','CopyPaste'):
                root.remove(plugin)
        root.find('window/width').text='1280';root.find('window/height').text='900'
        gui_config=ROOT/'output/gazebo/gui.config'
        gui_config.write_text('\n'.join(ET.tostring(child,encoding='unicode') for child in root))
        self.gui=subprocess.Popen(['gz','sim','-g','--gui-config',str(gui_config)],env=self.env,stdout=self.log,stderr=self.log,start_new_session=True)

    def close(self):
        for process in (self.gui,self.process):
            if process and process.poll() is None:
                os.killpg(process.pid,signal.SIGINT)
                try:process.wait(timeout=4)
                except subprocess.TimeoutExpired:os.killpg(process.pid,signal.SIGKILL);process.wait()
        if hasattr(self,'log'):self.log.close()
