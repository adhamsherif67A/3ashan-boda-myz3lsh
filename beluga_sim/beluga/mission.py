import math


class Task3:
    """Task-3 recorder/judge and reference mission sequencer.

    Sampling uses measured sensor data, top-depth correction and float time.
    Shore packets become available only at the surface. Internal bench sensor
    streaming is separate from competition surface transmission.
    """
    def __init__(self, config):
        self.c = config
        self.reset()

    def reset(self):
        self.phase = 'READY'
        self.profile = 0
        self.profiles = []
        self.receiver = []
        self.trace = []
        self.events = []
        self.last_record = -1
        self.deployment_transmitted = False
        self.hold_start = None
        self.surface_arrival = None
        self.previous_reading = None
        self.started_at = None

    def event(self, time, text):
        self.events.append(dict(time_s=round(time,2), text=text))

    def start(self, model):
        if self.phase != 'READY':
            raise ValueError('Reset before starting a new two-profile task')
        if model.depth > 0:
            raise ValueError('Deployment packet must be sent at the surface')
        packet = model.readings()
        packet.update(profile=0, kind='deployment')
        self.receiver.append(packet)
        self.deployment_transmitted = True
        self.started_at = model.time
        self.event(model.time, 'Deployment packet received at shore')
        self.new_profile(model.time)

    def new_profile(self, now):
        self.profile += 1
        self.profiles.append(dict(number=self.profile, hold=[], ascent=[], bottom_contact=False,
                                  reached_turn=False, surfaced=False, transmitted=False, packets=[]))
        self.phase = 'DESCEND_HOLD'
        self.hold_start = None
        self.previous_reading = None
        self.event(now, f'Profile {self.profile}: descend to hold depth')

    def target(self, model):
        if self.phase in ('DESCEND_HOLD','HOLD'):
            return self.c['hold_depth_m']
        if self.phase == 'DESCEND_TURN':
            return self.c['turn_depth_m']+.05
        return -.03

    def update(self, model):
        reading = model.readings()
        if model.time-self.last_record >= .1-1e-8:
            self.trace.append(dict(reading, phase=self.phase, profile=self.profile,
                                   fill=model.fill, velocity_m_s=model.velocity))
            self.last_record = model.time
        if self.phase in ('READY','COMPLETE','TIME_EXPIRED'):
            return
        if model.time-self.started_at >= self.c.get('mission_time_limit_s',900):
            self.phase='TIME_EXPIRED'
            self.event(model.time,'15-minute product demonstration time expired')
            return
        p = self.profiles[-1]
        if model.contact and not p['bottom_contact']:
            p['bottom_contact'] = True
            self.event(model.time, f'Profile {self.profile}: bottom contact, −5 points')
        d = reading['depth_top_m']
        if self.phase in ('DESCEND_HOLD','HOLD'):
            if abs(d-self.c['hold_depth_m']) <= self.c['hold_tolerance_m']:
                if self.hold_start is None:
                    self.hold_start = model.time
                    self.phase = 'HOLD'
                    self.event(model.time, 'Continuous 30-second hold started')
                elapsed = model.time-self.hold_start
                while len(p['hold']) < 7 and elapsed >= 5*len(p['hold'])-1e-8:
                    p['hold'].append(dict(reading, kind='hold', profile=self.profile))
                if elapsed >= self.c['hold_seconds']-1e-8:
                    self.phase = 'DESCEND_TURN'
                    self.event(model.time, 'Hold complete: seven packets, five seconds apart')
            elif self.hold_start is not None:
                self.hold_start = None
                p['hold'].clear()
                self.phase = 'DESCEND_HOLD'
                self.event(model.time, 'Left hold band: restart the full 30 seconds')
        elif self.phase == 'DESCEND_TURN':
            if d >= self.c['turn_depth_m'] and model.depth >= self.c['turn_depth_m']:
                p['reached_turn'] = True
                self.phase = 'ASCEND'
                self.event(model.time, 'Turn depth reached; ascent sampling armed')
        elif self.phase == 'ASCEND':
            # Wait for an actual upward crossing; do not fake a 4 m sample at
            # the commanded turnaround while the float is still descending.
            previous = self.previous_reading
            level = self.c['turn_depth_m']-len(p['ascent'])*self.c['sample_spacing_m']
            if previous and level >= -.00001 and model.velocity < 0 and previous['depth_top_m'] >= level >= d:
                sample = dict(reading, kind='ascent', profile=self.profile, sample_depth_m=round(level,3))
                p['ascent'].append(sample)
            if model.depth <= 0 and model.velocity <= 0:
                # A surface packet uses the actual sensor measurement and top
                # offset, not a fabricated zero depth.
                if len(p['ascent']) == round(self.c['turn_depth_m']/self.c['sample_spacing_m']):
                    if abs(d) <= self.c['sample_tolerance_m']:
                        p['ascent'].append(dict(reading,kind='ascent',profile=self.profile,sample_depth_m=0.0))
                p['surfaced'] = True
                p['packets'] = p['hold']+p['ascent']+[dict(reading,kind='surface',profile=self.profile)]
                p['transmitted'] = len(p['packets']) >= 10
                self.receiver.extend(p['packets'])
                self.phase = 'SURFACE_TRANSMIT'
                self.surface_arrival = model.time
                self.event(model.time, f'Profile {self.profile}: transmitted {len(p["packets"])} stored packets at surface')
            self.previous_reading = reading
        elif self.phase == 'SURFACE_TRANSMIT' and model.time-self.surface_arrival >= 2:
            if self.profile < 2:
                self.new_profile(model.time)
            else:
                self.phase = 'COMPLETE'
                self.event(model.time, 'Both profiles complete; CSV and receiver graphs ready')

    def score(self):
        # Design-document and graph presentation credit require human review;
        # telemetry alone cannot establish those 15 points.
        score = 5 if self.deployment_transmitted else 0
        details = []
        for p in self.profiles:
            profile_score = 10 if p['reached_turn'] and p['surfaced'] else 0
            profile_score += 5 if p['transmitted'] else 0
            hold_ok = len(p['hold']) == 7 and p['hold'][-1]['time_s']-p['hold'][0]['time_s'] >= 29.99
            hold_ok = hold_ok and all(abs(b['time_s']-a['time_s']-5) <= .05 for a,b in zip(p['hold'],p['hold'][1:]))
            hold_ok = hold_ok and all(abs(x['depth_top_m']-self.c['hold_depth_m']) <= self.c['hold_tolerance_m'] for x in p['hold'])
            if p['transmitted'] and hold_ok:
                profile_score += 5
            levels = round(self.c['turn_depth_m']/self.c['sample_spacing_m'])+1
            readings_ok = len(p['ascent']) == levels
            for x in p['ascent']:
                expected_t = self.c['surface_temperature_c']-self.c['temperature_gradient_c_m']*max(0,x['depth_top_m'])
                readings_ok = readings_ok and abs(x['depth_top_m']-x['sample_depth_m']) <= self.c['sample_tolerance_m'] and abs(x['temperature_c']-expected_t) <= 2 and math.isfinite(x['light_lux'])
            if p['transmitted'] and readings_ok:
                profile_score += 5
            if p['bottom_contact']:
                profile_score -= 5
            score += profile_score
            details.append(dict(profile=p['number'], points=profile_score, hold_verified=hold_ok,
                                readings_verified=readings_ok, bottom_penalty=p['bottom_contact']))
        return dict(telemetry_points=score, telemetry_maximum=55, human_review_points=15,
                    competition_maximum=70, profiles=details)
