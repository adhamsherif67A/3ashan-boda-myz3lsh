// Offline WebGL renderer. Original CAD triangles; no CDN or graphics library.
window.startWorld=async function(config){
 const canvas=document.getElementById('world'),gl=canvas.getContext('webgl',{alpha:false,antialias:true});
 if(!gl)throw Error('WebGL is unavailable. Enable browser hardware acceleration; physics and CSV endpoints still work.');
 function shader(type,source){let s=gl.createShader(type);gl.shaderSource(s,source);gl.compileShader(s);if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(s));return s}
 let p=gl.createProgram();gl.attachShader(p,shader(gl.VERTEX_SHADER,`attribute vec3 aPosition;attribute vec3 aNormal;uniform mat4 uProjection,uView,uModel;varying float vLight;void main(){vec3 n=normalize(mat3(uModel)*aNormal);vLight=.5+.5*abs(dot(n,normalize(vec3(.4,-.6,1.))));gl_Position=uProjection*uView*uModel*vec4(aPosition,1.);}`));gl.attachShader(p,shader(gl.FRAGMENT_SHADER,`precision mediump float;uniform vec4 uColor;varying float vLight;void main(){gl_FragColor=vec4(uColor.rgb*vLight,uColor.a);}`));gl.linkProgram(p);if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(p));gl.useProgram(p);
 const pos=gl.getAttribLocation(p,'aPosition'),nor=gl.getAttribLocation(p,'aNormal'),U={};for(const name of ['uProjection','uView','uModel','uColor'])U[name]=gl.getUniformLocation(p,name);
 const I=()=>[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1];
 function mul(a,b){let c=new Array(16).fill(0);for(let j=0;j<4;j++)for(let i=0;i<4;i++)for(let k=0;k<4;k++)c[j*4+i]+=a[k*4+i]*b[j*4+k];return c}
 function trans(x,y,z){let a=I();a[12]=x;a[13]=y;a[14]=z;return a}
 function rotate(x,y,z){let cx=Math.cos(x),sx=Math.sin(x),cy=Math.cos(y),sy=Math.sin(y),cz=Math.cos(z),sz=Math.sin(z);return mul([cz,sz,0,0,-sz,cz,0,0,0,0,1,0,0,0,0,1],mul([cy,0,-sy,0,0,1,0,0,sy,0,cy,0,0,0,0,1],[1,0,0,0,0,cx,sx,0,0,-sx,cx,0,0,0,0,1]))}
 function perspective(fov,aspect,n,f){let t=1/Math.tan(fov/2);return [t/aspect,0,0,0,0,t,0,0,0,0,(f+n)/(n-f),-1,0,0,2*f*n/(n-f),0]}
 const sub=(a,b)=>a.map((x,i)=>x-b[i]),dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0),cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]],unit=a=>{let l=Math.hypot(...a);return a.map(x=>x/l)};
 function lookAt(eye,target){let z=unit(sub(eye,target)),x=unit(cross([0,0,1],z)),y=cross(z,x);return [x[0],y[0],z[0],0,x[1],y[1],z[1],0,x[2],y[2],z[2],0,-dot(x,eye),-dot(y,eye),-dot(z,eye),1]}
 function mesh(data,color,mode=gl.TRIANGLES){let b=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,b);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(data),gl.STATIC_DRAW);return {b,n:data.length/6,color,mode}}
 function draw(m,model=I()){gl.bindBuffer(gl.ARRAY_BUFFER,m.b);gl.enableVertexAttribArray(pos);gl.enableVertexAttribArray(nor);gl.vertexAttribPointer(pos,3,gl.FLOAT,false,24,0);gl.vertexAttribPointer(nor,3,gl.FLOAT,false,24,12);gl.uniformMatrix4fv(U.uModel,false,new Float32Array(model));gl.uniform4fv(U.uColor,m.color);gl.drawArrays(m.mode,0,m.n)}
 const solid=[];function quad(a,b,c,d,color){let n=unit(cross(sub(b,a),sub(c,a))),data=[];for(let v of [a,b,c,a,c,d])data.push(...v,...n);solid.push(mesh(data,color))}
 const depth=config.pool_depth_m;
 quad([-2,-2,-depth],[2,-2,-depth],[2,2,-depth],[-2,2,-depth],[.65,.82,.86,1]);
 quad([-2,2,-depth],[2,2,-depth],[2,2,0],[-2,2,0],[.56,.77,.84,.25]);
 quad([-2,-2,-depth],[-2,2,-depth],[-2,2,0],[-2,-2,0],[.56,.77,.84,.18]);
 const lines=[];function line(a,b){lines.push(...a,0,0,1,...b,0,0,1)}
 for(let x=-2;x<=2.001;x+=.25){line([x,-2,-depth+.002],[x,2,-depth+.002]);line([-2,x,-depth+.002],[2,x,-depth+.002])}
 line([.6,0,0],[.6,0,-depth]);for(let d=0;d<=depth;d+=.5)line([.5,0,-d],[.8,0,-d]);
 const grid=mesh(lines,[.35,.61,.7,.5],gl.LINES),levelMeshes=[];
 for(let d=0;d<=config.turn_depth_m+.001;d+=config.sample_spacing_m){let pts=[];for(let i=0;i<80;i++){let t=i/80*Math.PI*2,t2=(i+1)/80*Math.PI*2;pts.push(.42*Math.cos(t),.42*Math.sin(t),-d,0,0,1,.42*Math.cos(t2),.42*Math.sin(t2),-d,0,0,1)}levelMeshes.push(mesh(pts,d===config.hold_depth_m?[.03,.62,.49,.8]:d===config.turn_depth_m?[.85,.55,.15,.85]:[.22,.61,.72,.36],gl.LINES))}
 const surfaceData=[];for(let v of [[-2,-2,0],[2,-2,0],[2,2,0],[-2,-2,0],[2,2,0],[-2,2,0]])surfaceData.push(...v,0,0,1);const surface=mesh(surfaceData,[.22,.66,.84,.09]);
 const model=await (await fetch('/assets/model.json')).json();
 const models=await Promise.all(model.links.map(async link=>{const raw=await(await fetch('/assets/meshes/'+encodeURIComponent(link.mesh))).arrayBuffer(),v=new DataView(raw),count=v.getUint32(80,true),data=new Float32Array(count*18);for(let i=0;i<count;i++){let at=84+i*50,n=[v.getFloat32(at,true),v.getFloat32(at+4,true),v.getFloat32(at+8,true)];for(let j=0;j<3;j++){let offset=i*18+j*6;data[offset]=v.getFloat32(at+12+j*12,true);data[offset+1]=v.getFloat32(at+16+j*12,true);data[offset+2]=v.getFloat32(at+20+j*12,true);data.set(n,offset+3)}}return {...link,mesh:mesh(data,link.rgba)}}));
 let yaw=-1.1,pitch=.18,distance=7.6,follow=false,drag=null,lastFrame=0;
 canvas.onpointerdown=e=>{drag=[e.clientX,e.clientY];canvas.setPointerCapture(e.pointerId)};
 canvas.onpointermove=e=>{if(drag){yaw+=(e.clientX-drag[0])*.006;pitch=Math.max(-.8,Math.min(1.15,pitch+(e.clientY-drag[1])*.004));drag=[e.clientX,e.clientY]}};canvas.onpointerup=()=>drag=null;
 canvas.addEventListener('wheel',e=>{e.preventDefault();distance=Math.max(.55,Math.min(12,distance*Math.exp(e.deltaY*.001)))},{passive:false});
 document.getElementById('follow').onclick=()=>{follow=!follow;distance=follow?1.2:7.6;document.getElementById('follow').textContent=follow?'Whole water column':'Follow float'};
 const labelLayer=document.getElementById('labels'),labels=[];
 for(let d=0;d<=config.turn_depth_m+.001;d+=config.sample_spacing_m){let element=document.createElement('span');element.className='depth-label'+(d===config.hold_depth_m?' hold-level':d===config.turn_depth_m?' turn-level':'');element.textContent=d===0?'SURFACE · 0 m':d===config.hold_depth_m?`${d.toFixed(1)} m · HOLD ±0.33 m`:d===config.turn_depth_m?`${d.toFixed(1)} m · TURN`:`${d.toFixed(1)} m`;labelLayer.append(element);labels.push({d,element})}
 function project(matrix,v){let x=matrix[0]*v[0]+matrix[4]*v[1]+matrix[8]*v[2]+matrix[12],y=matrix[1]*v[0]+matrix[5]*v[1]+matrix[9]*v[2]+matrix[13],w=matrix[3]*v[0]+matrix[7]*v[1]+matrix[11]*v[2]+matrix[15];return [x/w,y/w,w]}
 function frame(now){requestAnimationFrame(frame);if(now-lastFrame<32)return;lastFrame=now;let width=canvas.clientWidth,height=canvas.clientHeight,dpr=Math.min(devicePixelRatio||1,1.7);if(canvas.width!==Math.round(width*dpr)||canvas.height!==Math.round(height*dpr)){canvas.width=Math.round(width*dpr);canvas.height=Math.round(height*dpr)}gl.viewport(0,0,canvas.width,canvas.height);gl.clearColor(.86,.94,.97,1);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);gl.enable(gl.DEPTH_TEST);gl.enable(gl.BLEND);gl.blendFunc(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA);
 const state=window.belugaState||{depth_top_m:-.01,slider_m:0,shaft_turns:0},target=[0,0,follow?-state.depth_top_m-.24:-2.25],eye=[Math.cos(yaw)*Math.cos(pitch)*distance,Math.sin(yaw)*Math.cos(pitch)*distance,target[2]+Math.sin(pitch)*distance],view=lookAt(eye,target),proj=perspective(.72,width/height,.02,40),vp=mul(proj,view);
 gl.uniformMatrix4fv(U.uProjection,false,new Float32Array(proj));gl.uniformMatrix4fv(U.uView,false,new Float32Array(view));gl.depthMask(true);for(const m of solid)draw(m);draw(grid);for(const m of levelMeshes)draw(m);
 const transforms={base_link:trans(0,0,-state.depth_top_m-model.top_z_m)};
 for(const joint of model.joints){let local=mul(trans(...joint.xyz),rotate(...joint.rpy));if(joint.type==='prismatic')local=mul(local,trans(...joint.axis.map(x=>x*state.slider_m)));if(joint.type==='continuous')local=mul(local,rotate(0,0,state.shaft_turns*Math.PI*2));transforms[joint.child]=mul(transforms[joint.parent],local)}
 for(const link of models.filter(m=>m.rgba[3]>=1))draw(link.mesh,transforms[link.name]);gl.depthMask(false);for(const link of models.filter(m=>m.rgba[3]<1))draw(link.mesh,transforms[link.name]);draw(surface);gl.depthMask(true);
 for(const {d,element} of labels){let [x,y,w]=project(vp,[.78,0,-d]);element.style.display=w>0&&Math.abs(x)<1.1&&Math.abs(y)<.9?'block':'none';element.style.left=((x*.5+.5)*width)+'px';element.style.top=((-y*.5+.5)*height)+'px'}
 }
 requestAnimationFrame(frame);
};
