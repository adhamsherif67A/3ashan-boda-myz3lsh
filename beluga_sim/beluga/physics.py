import math
import random


def clamp(value, low, high):
    return max(low, min(high, value))


class FloatPhysics:
    """Upright 1-DOF heave, positive depth/velocity down; SI throughout.

    Water intake changes onboard mass at fixed external displacement.
    External bladder changes displacement at constant mass. No thruster force.
    Mesh material volume is deliberately not used as sealed displacement.
    """
    def __init__(self, config):
        self.c = config
        self.height = config['top_z_m'] - config['bottom_z_m']
        self.capacity = math.pi * (config['syringe_inner_diameter_m']/2)**2 * config['plunger_travel_m']
        if config['engine_type'] not in ('water_intake', 'external_bladder'):
            raise ValueError('Unknown engine_type')
        for key in ('mass_dry_kg', 'water_density_kg_m3', 'gravity_m_s2',
                    'external_displacement_m3', 'syringe_inner_diameter_m',
                    'plunger_travel_m', 'screw_lead_m_per_rev', 'motor_max_rpm', 'pool_depth_m'):
            if not math.isfinite(config[key]) or config[key] <= 0:
                raise ValueError(f'{key} must be finite and positive')
        self.reset()

    def reset(self):
        self.fill = 0.0 if self.c['engine_type'] == 'water_intake' else 1.0
        self.velocity = 0.0
        self.time = 0.0
        self.motor = 0.0
        self.contact = False
        self.rng = random.Random(2027)
        mass, volume = self.mass_volume()
        self.depth = -self.height * (1 - mass/(self.c['water_density_kg_m3']*volume))
        if self.depth >= 0:
            raise ValueError('Surface launch requires positive buoyancy at the initial actuator position')
        rho = self.c['water_density_kg_m3']
        lo_mass, lo_volume = self.mass_volume(0)
        hi_mass, hi_volume = self.mass_volume(1)
        if (lo_mass-rho*lo_volume)*(hi_mass-rho*hi_volume) >= 0:
            raise ValueError('Engine cannot cross neutral buoyancy; adjust displacement, mass or piston capacity')

    def mass_volume(self, fill=None):
        fill = self.fill if fill is None else fill
        if self.c['engine_type'] == 'water_intake':
            return (self.c['mass_dry_kg'] + self.c['water_density_kg_m3']*self.capacity*fill,
                    self.c['external_displacement_m3'])
        return self.c['mass_dry_kg'], self.c['bladder_base_displacement_m3'] + self.capacity*fill

    def step(self, dt, motor):
        if not 0 < dt <= .05 or not math.isfinite(motor):
            raise ValueError('Invalid integration step or actuator command')
        self.motor = clamp(motor, -1, 1)
        if (self.fill <= 0 and self.motor < 0) or (self.fill >= 1 and self.motor > 0):
            self.motor = 0  # virtual end-stop switch; no continuous stalled shaft
        self.fill = clamp(self.fill + self.motor*(self.c['screw_lead_m_per_rev']*self.c['motor_max_rpm']/60)/self.c['plunger_travel_m']*dt, 0, 1)
        mass, volume = self.mass_volume()
        fraction = clamp(1+self.depth/self.height, 0, 1)
        buoyancy = self.c['water_density_kg_m3']*self.c['gravity_m_s2']*volume*fraction
        drag = .5*self.c['water_density_kg_m3']*self.c['drag_coefficient']*self.c['reference_area_m2']*self.velocity*abs(self.velocity)
        self.force_down = mass*self.c['gravity_m_s2']-buoyancy-drag
        effective_mass = mass*(1+self.c['added_mass_fraction'])
        self.velocity += self.force_down/effective_mass*dt
        self.depth += self.velocity*dt
        self.contact = self.depth+self.height >= self.c['pool_depth_m']
        if self.contact:
            self.depth = self.c['pool_depth_m']-self.height
            self.velocity = min(self.velocity, 0)
        self.time += dt

    def readings(self):
        c = self.c
        sensor_depth = max(0, self.depth+c['pressure_sensor_offset_m'])
        gauge = max(0, c['water_density_kg_m3']*c['gravity_m_s2']*sensor_depth + self.rng.gauss(0,c['pressure_noise_pa']))
        measured_top = gauge/(c['water_density_kg_m3']*c['gravity_m_s2'])-c['pressure_sensor_offset_m']
        temperature = c['surface_temperature_c']-c['temperature_gradient_c_m']*max(0,self.depth)
        light = c['surface_light_lux']*math.exp(-c['light_attenuation_per_m']*max(0,self.depth))
        return dict(company=c['company_number'], time_s=round(self.time,3),
                    pressure_pa=round(gauge,2), pressure_kpa=round(gauge/1000,4),
                    sensor_depth_m=round(gauge/(c['water_density_kg_m3']*c['gravity_m_s2']),4),
                    depth_top_m=round(measured_top,4),
                    temperature_c=round(temperature+self.rng.gauss(0,c['temperature_noise_c']),3),
                    light_lux=round(max(0,light+self.rng.gauss(0,c['light_noise_lux'])),2))

    def motor_for_depth(self, target, measured_depth=None):
        depth = self.depth if measured_depth is None else measured_depth
        c = self.c
        speed = clamp(.25*(target-depth), -c['maximum_vertical_speed_m_s'], c['maximum_vertical_speed_m_s'])
        mass, _ = self.mass_volume()
        drag = .5*c['water_density_kg_m3']*c['drag_coefficient']*c['reference_area_m2']*self.velocity*abs(self.velocity)
        force = mass*(1+c['added_mass_fraction'])*.5*(speed-self.velocity)+drag
        if c['engine_type'] == 'water_intake':
            target_fill = (c['water_density_kg_m3']*c['external_displacement_m3']-c['mass_dry_kg']+force/c['gravity_m_s2'])/(c['water_density_kg_m3']*self.capacity)
        else:
            target_fill = ((c['mass_dry_kg']-force/c['gravity_m_s2'])/c['water_density_kg_m3']-c['bladder_base_displacement_m3'])/self.capacity
        return clamp((clamp(target_fill,0,1)-self.fill)*10, -1, 1)
