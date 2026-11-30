const $=id=>document.getElementById(id);
let state=null,config=null,lastPackets=-1;
async function act(action,value){try{const r=await fetch('/api/action',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action,value})});const x=await r.json();if(!r.ok)throw Error(x.error)}catch(e){alert(e.message)}}
$('gazebo').onclick=()=>act('gazebo');
$('start').onclick=()=>act('start');$('pause').onclick=()=>act('pause');$('reset').onclick=()=>act('reset');
$('speed').onchange=e=>act('speed',Number(e.target.value));
$('controller').onchange=e=>{act('control',e.target.value);$('motor').disabled=e.target.value!=='manual';$('motor').value=0};
$('motor').oninput=e=>act('motor',Number(e.target.value));
function metric(id,value,unit,precision){$(id).innerHTML=`${Number(value).toFixed(precision)} <i>${unit}</i>`}
function chart(id,rows,xKey,yKey,xlabel,ylabel,depthVertical=false){
 const canvas=$(id),w=canvas.clientWidth,h=canvas.clientHeight,dpr=devicePixelRatio||1;canvas.width=w*dpr;canvas.height=h*dpr;
 const ctx=canvas.getContext('2d');ctx.scale(dpr,dpr);ctx.clearRect(0,0,w,h);const pad={l:46,r:16,t:15,b:35};
 const data=rows.filter(r=>Number.isFinite(r[xKey])&&Number.isFinite(r[yKey]));
 let x0=0,x1=1,y0=0,y1=config?.pool_depth_m||5.18;
 if(data.length){x0=Math.min(...data.map(r=>r[xKey]));x1=Math.max(...data.map(r=>r[xKey]));if(x1-x0<.05){x0-=.5;x1+=.5}if(!depthVertical)y1=config?.pool_depth_m||5.18}
 const X=x=>pad.l+(x-x0)/(x1-x0)*(w-pad.l-pad.r),Y=y=>pad.t+(y-y0)/(y1-y0)*(h-pad.t-pad.b);
 ctx.font='10px system-ui';ctx.strokeStyle='#e1ebf0';ctx.fillStyle='#78919e';
 for(let i=0;i<=4;i++){let y=y0+(y1-y0)*i/4;ctx.beginPath();ctx.moveTo(pad.l,Y(y));ctx.lineTo(w-pad.r,Y(y));ctx.stroke();ctx.fillText(y.toFixed(1),8,Y(y)+3)}
 for(let i=0;i<=3;i++){let x=x0+(x1-x0)*i/3;ctx.fillText(x.toFixed(1),X(x)-8,h-pad.b+17)}
 ctx.fillStyle='#627e8d';ctx.fillText(xlabel,Math.max(pad.l,w/2-35),h-2);ctx.fillText(ylabel,3,10);
 for(const profile of [0,1,2]){const group=data.filter(r=>(r.profile||0)===profile);ctx.strokeStyle=profile===2?'#d39040':'#078493';ctx.fillStyle=ctx.strokeStyle;ctx.lineWidth=1.8;ctx.beginPath();group.forEach((r,i)=>{if(i===0)ctx.moveTo(X(r[xKey]),Y(r[yKey]));else ctx.lineTo(X(r[xKey]),Y(r[yKey]))});ctx.stroke();if(depthVertical)for(const r of group){ctx.beginPath();ctx.arc(X(r[xKey]),Y(r[yKey]),3,0,Math.PI*2);ctx.fill()}}
 if(!data.length){ctx.fillStyle='#8ba0aa';ctx.fillText('Waiting for surfaced profile data',pad.l+8,h/2)}
}
function refresh(s){
 state=s;window.belugaState=s;
 $('connection').textContent=s.physics_backend.toUpperCase();$('connection').className='pill';
 $('phase').textContent=s.phase.replaceAll('_',' ');$('profile').textContent=`${s.profile} / 2`;
 metric('depth',s.depth_top_m,'m',3);metric('time',s.time_s,'s',1);metric('sensor',s.reading.sensor_depth_m,'m',3);metric('pressure',s.reading.pressure_kpa,'kPa',2);metric('temperature',s.reading.temperature_c,'°C',2);metric('light',s.reading.light_lux,'lux',0);
 $('controller').value=s.control;$('speed').value=String(s.speed);$('speed').disabled=s.control==='hitl';$('motor').disabled=s.control!=='manual';
 $('hold').value=s.hold_s;$('hold-text').textContent=`${s.hold_s.toFixed(1)} / 30 s`;$('fill').value=s.fill;
 $('volume').textContent=`${s.syringe_ml.toFixed(1)} / ${s.capacity_ml.toFixed(1)} mL`;$('stroke').textContent=`Plunger ${(s.slider_m*1000).toFixed(1)} mm · ${s.shaft_turns.toFixed(1)} turns`;$('mass').textContent=`Mass ${s.mass_kg.toFixed(3)} kg`;
 $('score').textContent=`${s.score.telemetry_points} / 55`;
 $('evidence').textContent=s.score.profiles.map(p=>`Profile ${p.profile}: ${p.points}/25 · hold ${p.hold_verified?'verified':'pending'} · ascent ${p.readings_verified?'verified':'pending'}${p.bottom_penalty?' · bottom penalty':''}`).join(' | ')||'Surface deployment, two profiles, seven hold packets and nine ascent levels per profile.';
 $('start').textContent=s.running?'Running…':s.phase==='READY'?'Start two profiles':s.phase==='COMPLETE'?'Task complete':'Resume';$('start').disabled=s.running||s.phase==='COMPLETE';
 $('link-status').textContent=s.control==='hitl'?(s.hitl.connected?'USB ESP32 HITL · real board controller · 1× speed':'USB ESP32 offline · simulation paused') : s.control==='esp32'?(s.esp32_connected?'ESP32 bench controller connected · virtual sensors at 10 Hz':'Waiting for ESP32 · stale commands stop the motor; syringe position stays fixed'):s.control==='manual'?'Positive motor draws water in; negative motor expels water.':'Local reference controller · motor speed and screw lead limit syringe motion.';
 if(lastPackets!==s.receiver.length){lastPackets=s.receiver.length;$('packet-count').textContent=`${s.receiver.length} packets`;
 $('packets').replaceChildren(...s.receiver.map(r=>{let tr=document.createElement('tr');for(const text of [`${r.profile} · ${r.kind}`,r.company,r.time_s.toFixed(2),r.depth_top_m.toFixed(3),r.sensor_depth_m.toFixed(3),r.pressure_kpa.toFixed(3),r.temperature_c.toFixed(2),r.light_lux.toFixed(1)]){let td=document.createElement('td');td.textContent=text;tr.append(td)}return tr}));}
 $('events').replaceChildren(...s.events.slice().reverse().map(e=>{let d=document.createElement('div'),t=document.createElement('time');t.textContent=`${e.time_s.toFixed(1)} s`;d.append(t,document.createTextNode(e.text));return d}));
 chart('depth-chart',s.trace,'time_s','depth_top_m','Float time · s','Depth · m');
 const ascent=s.receiver.filter(r=>r.kind==='ascent');chart('temperature-chart',ascent,'temperature_c','depth_top_m','Temperature · °C','Depth · m',true);chart('light-chart',ascent,'light_lux','depth_top_m','Illuminance · lux','Depth · m',true);
}
async function poll(){try{const r=await fetch('/api/state');refresh(await r.json())}catch(e){$('connection').textContent='SIMULATOR OFFLINE';$('connection').className='pill bad'}setTimeout(poll,200)}
fetch('/api/config').then(r=>r.json()).then(c=>{config=c;window.belugaConfig=c;return window.startWorld(c)}).catch(e=>{$('gl-error').hidden=false;$('gl-error').textContent=e.message});poll();

let editorLoaded=false;
async function sketchRequest(path,body){const r=await fetch('/api/sketch/'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});const x=await r.json();if(!r.ok)throw Error(x.error);return x;}
$('sketch-run').onclick=async()=>{const button=$('sketch-run');button.disabled=true;$('sketch-status').textContent='Compiling…';try{const x=await sketchRequest('run',{source:$('sketch-source').value});$('compiler').textContent=x.diagnostics||'Build succeeded.';if(x.status==='running'){$('controller').value='sketch';$('motor').disabled=true;}}catch(e){$('compiler').textContent=e.message}finally{button.disabled=false}};
$('sketch-stop').onclick=()=>sketchRequest('stop',{}).catch(e=>alert(e.message));
$('serial-form').onsubmit=async e=>{e.preventDefault();try{await (state?.control==='hitl'?hitlRequest('serial',{text:$('serial-input').value}):sketchRequest('serial',{text:$('serial-input').value}));$('serial-input').value=''}catch(e){alert(e.message)}};
$('sketch-source').onkeydown=e=>{if(e.key==='Tab'){e.preventDefault();const t=e.target,a=t.selectionStart,b=t.selectionEnd;t.setRangeText('  ',a,b,'end')}};
$('sketch-save').onclick=()=>{const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([$ ('sketch-source').value],{type:'text/plain'}));a.download='beluga.ino';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)};
$('sketch-load').onchange=async e=>{const f=e.target.files[0];if(f){if(f.size>65536)return alert('Maximum sketch size is 64 KiB');$('sketch-source').value=await f.text()}};
async function pollSketch(){try{const x=await(await fetch('/api/sketch')).json();if(!editorLoaded){$('sketch-source').value=x.source;editorLoaded=true}$('sketch-status').textContent=x.status;if(state?.control!=='hitl'){$('serial-output').textContent=x.serial;$('serial-label').textContent='Serial monitor · PC sketch';}$('serial-output').scrollTop=$('serial-output').scrollHeight;if(x.diagnostics)$('compiler').textContent=x.diagnostics;}catch(e){}setTimeout(pollSketch,500)}pollSketch();

async function hitlRequest(path,body){const r=await fetch('/api/hitl/'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});if(!r.ok)throw Error((await r.json()).error);return r;}
$('hitl-auto').onchange=e=>hitlRequest('auto',{enabled:e.target.checked}).catch(e=>alert(e.message));
$('hitl-connect').onclick=()=>hitlRequest('connect',{port:$('hitl-port').value}).catch(e=>alert(e.message));
$('hitl-disconnect').onclick=()=>hitlRequest('disconnect',{}).catch(e=>alert(e.message));
$('hitl-export').onclick=async()=>{try{const r=await hitlRequest('export',{source:$('sketch-source').value}),a=document.createElement('a');a.href=URL.createObjectURL(await r.blob());a.download='beluga_esp32_hitl.zip';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)}catch(e){alert(e.message)}};
let lastPorts='';
async function pollHitl(){try{const x=await(await fetch('/api/hitl')).json();$('hitl-status').textContent=x.status;$('hitl-auto').checked=x.auto;const key=JSON.stringify(x.ports);if(key!==lastPorts){const previous=$('hitl-port').value;lastPorts=key;$('hitl-port').replaceChildren(...x.ports.map(p=>{const o=document.createElement('option');o.value=p.device;o.textContent=p.device+' · '+p.description;return o}));if(!x.ports.length){const o=document.createElement('option');o.value='';o.textContent='No serial ports found';$('hitl-port').append(o)}else if(x.ports.some(p=>p.device===previous))$('hitl-port').value=previous;}$('hitl-connect').disabled=x.connected||!x.ports.length;if(state?.control==='hitl'){$('serial-output').textContent=x.serial;$('serial-label').textContent='Serial monitor · ESP32 USB · 115200 baud';}}catch(e){}setTimeout(pollHitl,700)}pollHitl();
