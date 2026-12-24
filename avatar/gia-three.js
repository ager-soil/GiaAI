/* Gia — fully particle-built holographic avatar. Local Three.js only. */
(function () {
"use strict";
const THREE=window.THREE, root=document.getElementById("avatar-root"), fallback=document.getElementById("avatar-fallback");
if(!THREE||!root){if(fallback)fallback.hidden=false;return;}
let renderer;
try{renderer=new THREE.WebGLRenderer({alpha:true,antialias:false,powerPreference:"low-power",stencil:false,depth:true});}
catch(e){if(fallback)fallback.hidden=false;console.error("Gia WebGL unavailable",e);return;}
renderer.setPixelRatio(Math.min(window.devicePixelRatio||1,1.0));
renderer.setSize(root.clientWidth||600,root.clientHeight||600,false);
renderer.setClearColor(0x00030a,0);renderer.outputEncoding=THREE.sRGBEncoding;root.appendChild(renderer.domElement);
const scene=new THREE.Scene(),camera=new THREE.PerspectiveCamera(34,1,.1,40);camera.position.set(0,.08,12.6);camera.lookAt(0,.08,0);
const cyan=0x42e8ff,ice=0xd5fbff,teal=0x35f5d0,blue=0x147fc4,green=0x56ffc2;
const character=new THREE.Group();character.scale.setScalar(0.88);character.position.y=0.08;scene.add(character);
const bodyGroup=new THREE.Group(),headGroup=new THREE.Group(),hairGroup=new THREE.Group();
character.add(bodyGroup,headGroup);headGroup.add(hairGroup);headGroup.position.set(0,1.12,.12);hairGroup.position.set(0,0,-.12);
function rng(seed){let x=seed>>>0;return()=>((x=(x*1664525+1013904223)>>>0)/4294967296);}
function points(pos,col,size,opacity){const g=new THREE.BufferGeometry();g.setAttribute("position",new THREE.Float32BufferAttribute(pos,3));if(col)g.setAttribute("color",new THREE.Float32BufferAttribute(col,3));const m=new THREE.PointsMaterial({size,vertexColors:!!col,color:0x65eaff,transparent:true,opacity,blending:THREE.AdditiveBlending,depthWrite:false,sizeAttenuation:true});return {object:new THREE.Points(g,m),geometry:g,material:m};}
function ellipsoid(parent,n,rx,ry,rz,cx,cy,cz,seed,a,b,size,volume){const r=rng(seed),p=[],v=[],ca=new THREE.Color(a),cb=new THREE.Color(b);for(let i=0;i<n;i++){const z=r()*2-1,t=r()*Math.PI*2,q=Math.sqrt(1-z*z),rad=volume?Math.cbrt(r()):.92+r()*.08;p.push(cx+Math.cos(t)*q*rx*rad,cy+Math.sin(t)*q*ry*rad,cz+z*rz*rad);const c=ca.clone().lerp(cb,r()*.65);v.push(c.r,c.g,c.b);}const cloud=points(p,v,size,.8);parent.add(cloud.object);return cloud;}
function curve(parent,coords,n,radius,seed,a,b,size){const r=rng(seed),curve=new THREE.CatmullRomCurve3(coords.map(p=>new THREE.Vector3(...p))),p=[],v=[],ca=new THREE.Color(a),cb=new THREE.Color(b);for(let i=0;i<n;i++){const t=r(),q=curve.getPoint(t),ang=r()*Math.PI*2,rad=(r()-.5)*radius;p.push(q.x+Math.cos(ang)*rad,q.y+Math.sin(ang)*rad,q.z+(r()-.5)*radius);const c=ca.clone().lerp(cb,r()*.6);v.push(c.r,c.g,c.b);}const cloud=points(p,v,size,.84);parent.add(cloud.object);return cloud.object;}

// Connected holographic strokes are batched into LineSegments to avoid
// creating one Three.js object per strand or facial contour.
function connectedPaths(parent,paths,divisions,opacity){
  const positions=[],colors=[];
  for(const item of paths){
    const points=item.points;
    if(!points||points.length<2)continue;
    const pathCurve=new THREE.CatmullRomCurve3(points.map(p=>new THREE.Vector3(...p)));
    const sampled=pathCurve.getPoints(divisions);
    const ca=new THREE.Color(item.a||0x45dff5),cb=new THREE.Color(item.b||0x8ffff0);
    for(let i=0;i<sampled.length-1;i++){
      const p=sampled[i],q=sampled[i+1],t=i/Math.max(1,sampled.length-1);
      const c1=ca.clone().lerp(cb,t),c2=ca.clone().lerp(cb,(i+1)/Math.max(1,sampled.length-1));
      positions.push(p.x,p.y,p.z,q.x,q.y,q.z);
      colors.push(c1.r,c1.g,c1.b,c2.r,c2.g,c2.b);
    }
  }
  if(!positions.length)return null;
  const geometry=new THREE.BufferGeometry();
  geometry.setAttribute("position",new THREE.Float32BufferAttribute(positions,3));
  geometry.setAttribute("color",new THREE.Float32BufferAttribute(colors,3));
  const material=new THREE.LineBasicMaterial({
    vertexColors:true,transparent:true,opacity,
    blending:THREE.AdditiveBlending,depthWrite:false
  });
  const lines=new THREE.LineSegments(geometry,material);
  parent.add(lines);
  return lines;
}
function createFaceWire(parent){
  const positions=[],colors=[],step=.041;
  const lowX=-.55,highX=.55,lowY=-.79,highY=.75;
  const ca=new THREE.Color(0x168fc8),cb=new THREE.Color(0x9afaff);
  function depth(x,y){
    const base=.33+.13*Math.sqrt(Math.max(0,1-(x/.68)**2))*Math.sqrt(Math.max(0,1-(y/1.02)**2));
    const cheeks=.055*Math.exp(-(((Math.abs(x)-.29)/.16)**2)-(((y+.17)/.23)**2));
    const nose=.13*Math.exp(-((x/.095)**2)-(((y+.08)/.31)**2));
    const sockets=-.045*Math.exp(-(((Math.abs(x)-.28)/.13)**2)-(((y-.12)/.105)**2));
    return base+cheeks+nose+sockets+.024;
  }
  function segment(x1,y1,x2,y2){
    const z1=depth(x1,y1),z2=depth(x2,y2);
    positions.push(x1,y1,z1,x2,y2,z2);
    const light1=.42+.28*(y1-lowY)/(highY-lowY),light2=.42+.28*(y2-lowY)/(highY-lowY);
    const c1=ca.clone().lerp(cb,light1),c2=ca.clone().lerp(cb,light2);
    colors.push(c1.r,c1.g,c1.b,c2.r,c2.g,c2.b);
  }
  const nx=Math.floor((highX-lowX)/step),ny=Math.floor((highY-lowY)/step);
  for(let iy=0;iy<=ny;iy++){
    const y=lowY+iy*step;
    for(let ix=0;ix<=nx;ix++){
      const x=lowX+ix*step;
      if(!inside(x,y))continue;
      const right=x+step,up=y+step;
      if(right<=highX&&inside(right,y))segment(x,y,right,y);
      if(up<=highY&&inside(x,up))segment(x,y,x,up);
      if(right<=highX&&up<=highY&&inside(right,y)&&inside(x,up)&&inside(right,up)&&((ix+iy)%2===0)){
        segment(x,y,right,up);
      }
    }
  }
  const geometry=new THREE.BufferGeometry();
  geometry.setAttribute("position",new THREE.Float32BufferAttribute(positions,3));
  geometry.setAttribute("color",new THREE.Float32BufferAttribute(colors,3));
  const material=new THREE.LineBasicMaterial({
    vertexColors:true,transparent:true,opacity:.14,
    blending:THREE.AdditiveBlending,depthWrite:false
  });
  const mesh=new THREE.LineSegments(geometry,material);
  parent.add(mesh);
  return mesh;
}

// Particle bust, shoulders and neck — no solid meshes.
ellipsoid(bodyGroup,11200,1.02,1.48,.43,0,-1.72,0,1001,0x0c7397,0x48f2e5,.013,false);
ellipsoid(bodyGroup,5600,1.24,.42,.39,0,-.91,.02,1002,0x168fd0,0x68ffe0,.013,false);
ellipsoid(bodyGroup,2400,.25,.48,.25,0,-.19,.08,1003,0x27b9dc,0x9afaff,.012,false);
curve(bodyGroup,[[-1.15,-1.02,.12],[-1.08,-1.62,.14],[-.82,-2.25,.16],[0,-3,.18],[.82,-2.25,.16],[1.15,-1.02,.12]],900,.025,1004,cyan,teal,.02);
curve(bodyGroup,[[-1,-1.25,.18],[-.5,-1.12,.2],[0,-1.25,.22],[.58,-1.48,.2],[1,-1.55,.16]],460,.02,1005,green,cyan,.016);
// Face silhouette sampled as a curved 3D particle field.
const outline=[[.277,.78],[.027,.745],[-.164,.391],[-.382,.064],[-.55,-.177],[-.514,-.436],[-.3,-.636],[-.1,-.741],[.082,-.786],[.236,-.714],[.377,-.518],[.473,-.273],[.532,.005],[.555,.345],[.491,.627]];
function inside(x,y){let ok=false;for(let i=0,j=outline.length-1;i<outline.length;j=i++){const a=outline[i],b=outline[j];if(((a[1]>y)!==(b[1]>y))&&x<(b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0])ok=!ok;}return ok;}
const fr=rng(0x51a7c3),fp=[],fc=[],fcol=new THREE.Color();let tries=0;
while(fp.length/3<23000&&tries<260000){tries++;const x=-.57+fr()*1.14,y=-.82+fr()*1.78;if(!inside(x,y))continue;const base=.33+.13*Math.sqrt(Math.max(0,1-(x/.68)**2))*Math.sqrt(Math.max(0,1-(y/1.02)**2));const cheeks=.055*Math.exp(-(((Math.abs(x)-.29)/.16)**2)-(((y+.17)/.23)**2));const nose=.13*Math.exp(-((x/.095)**2)-(((y+.08)/.31)**2));const sockets=-.045*Math.exp(-(((Math.abs(x)-.28)/.13)**2)-(((y-.12)/.105)**2));const z=base+cheeks+nose+sockets;fp.push(x+(fr()-.5)*.012,y+(fr()-.5)*.012,z+(fr()-.5)*.025);fcol.setHSL(y>.35?.53:(fr()>.8?.44:.52),.9,.54+fr()*.22);fc.push(fcol.r,fcol.g,fcol.b);}
const face=points(fp,fc,.0105,.82);headGroup.add(face.object);const faceParticleMaterial=face.material,faceParticles=face.object;
createFaceWire(headGroup);
const features=new THREE.Group();headGroup.add(features);
curve(features,[[-.51,.28,.49],[-.37,.33,.53],[-.22,.29,.53]],180,.025,2001,ice,cyan,.018);
curve(features,[[.22,.29,.53],[.37,.33,.53],[.51,.28,.49]],180,.025,2002,ice,cyan,.018);
const eyeL=curve(features,[[-.49,.13,.53],[-.36,.10,.56],[-.22,.13,.53]],260,.018,2003,ice,teal,.021);
const eyeR=curve(features,[[.22,.13,.53],[.36,.10,.56],[.49,.13,.53]],260,.018,2004,ice,teal,.021);
ellipsoid(features,180,.055,.055,.035,-.355,.115,.565,2011,0x2cdbed,ice,.019,true);
ellipsoid(features,95,.055,.055,.035,.355,.115,.565,2012,0x2cdbed,ice,.019,true);
ellipsoid(features,72,.018,.026,.016,-.355,.115,.59,2013,0xe5ffff,ice,.014,true);
ellipsoid(features,36,.018,.026,.016,.355,.115,.59,2014,0xe5ffff,ice,.014,true);
curve(features,[[.02,.12,.54],[.01,-.04,.58],[.06,-.18,.57],[.02,-.23,.55]],300,.022,2005,cyan,ice,.016);
const mouth=curve(features,[[-.18,-.36,.55],[-.08,-.34,.58],[.02,-.36,.59],[.12,-.34,.58],[.20,-.36,.55]],320,.025,2006,ice,teal,.022);
curve(features,[[-.17,-.385,.55],[-.08,-.43,.57],[.02,-.44,.58],[.12,-.43,.57],[.19,-.385,.55]],190,.016,2015,teal,blue,.015);
curve(features,[[-.48,-.38,.48],[-.3,-.58,.5],[.02,-.66,.51],[.34,-.57,.5],[.48,-.38,.48]],360,.018,2007,cyan,blue,.014);
const rim=outline.map(p=>[p[0],p[1],.49]);rim.push(rim[0]);curve(features,rim,1000,.012,2008,cyan,teal,.016);

connectedPaths(features,[
  {points:rim,a:0x29d7ee,b:0x83fff0},
  {points:[[-.51,.28,.505],[-.37,.33,.55],[-.22,.29,.55]],a:0x8ffaff,b:0x39dff0},
  {points:[[.22,.29,.55],[.37,.33,.55],[.51,.28,.505]],a:0x8ffaff,b:0x39dff0},
  {points:[[-.49,.13,.56],[-.36,.10,.575],[-.22,.13,.56]],a:0xb8ffff,b:0x36e8e0},
  {points:[[.22,.13,.56],[.36,.10,.575],[.49,.13,.56]],a:0xb8ffff,b:0x36e8e0},
  {points:[[.02,.12,.565],[.01,-.04,.60],[.06,-.18,.59],[.02,-.23,.57]],a:0x39dff0,b:0xb9ffff},
  {points:[[-.18,-.36,.575],[-.08,-.34,.60],[.02,-.36,.61],[.12,-.34,.60],[.20,-.36,.575]],a:0xc5ffff,b:0x38f0ce},
  {points:[[-.17,-.385,.575],[-.08,-.43,.59],[.02,-.44,.60],[.12,-.43,.59],[.19,-.385,.575]],a:0x27e8d0,b:0x168fe8},
  {points:[[-.48,-.38,.51],[-.3,-.58,.53],[.02,-.66,.54],[.34,-.57,.53],[.48,-.38,.51]],a:0x35e7ef,b:0x168fe8}
],48,.78);

// Hair is made from particles too: scalp, bun, long locks and animated filaments.
ellipsoid(hairGroup,10500,.98,.94,.62,-.04,.67,-.18,3001,0x0876c5,0x42f2df,.014,true);
ellipsoid(hairGroup,2800,.42,.31,.3,-.57,1.28,-.2,3002,0x168fe0,0x64f9d5,.014,true);
const locks=[
[[-.55,.86,-.15],[-.95,.38,-.05],[-1.22,-.2,.02],[-1.32,-.92,.08],[-.95,-1.38,.08]],
[[-.72,.78,-.12],[-1.1,.28,-.02],[-1.45,-.2,.03],[-1.42,-.82,.08],[-1.02,-1.12,.1]],
[[-.5,.96,-.2],[-.75,.35,-.18],[-.88,-.32,-.08],[-.74,-1.12,.05],[-.35,-1.55,.1]],
[[-.42,1,-.16],[-.28,.45,-.08],[-.38,-.15,-.02],[-.22,-.86,.08],[.12,-1.35,.1]],
[[-.38,1.08,-.22],[-.05,.58,-.12],[.25,.12,-.08],[.5,-.52,.02],[.72,-1.12,.1]],
[[.12,1.15,-.22],[.5,.7,-.14],[.88,.2,-.08],[1.02,-.42,.04],[.8,-.98,.1]],
[[.45,.98,-.18],[.86,.5,-.12],[1.18,.05,-.02],[1.25,-.48,.08],[.95,-.84,.1]],
[[.58,.85,-.2],[.88,.42,-.15],[1.12,.05,-.06],[1.38,-.4,.04],[1.12,-.76,.1]],
[[-.7,1.12,-.22],[-.9,1.55,-.16],[-.45,1.82,-.1],[.08,1.78,-.04],[.48,1.35,.04]],
[[-.3,1.38,-.24],[.02,1.8,-.2],[.48,1.86,-.12],[.82,1.48,-.06],[.92,1,.04]],
[[.18,1.28,-.24],[.58,1.65,-.18],[.95,1.58,-.1],[1.12,1.08,-.02],[1.04,.68,.08]]
];locks.forEach((c,i)=>curve(hairGroup,c,720,.052,3100+i,i%3===0?green:blue,teal,.013));
connectedPaths(hairGroup,locks.map((c,i)=>({
  points:c,a:i%3===0?0x45ff9a:0x1689e8,b:0x54f5d0
})),56,.42);

const strandCount=180,samples=18,strandPos=new Float32Array(strandCount*samples*3),strandCol=new Float32Array(strandPos.length),strandDefs=[];
for(let i=0;i<strandCount;i++){const side=i<50?-1:1,t=(i%50)/49,c=new THREE.Color(i%4===0?green:blue);strandDefs.push({x0:side*(.28+t*.55),y0:1.18-t*.42,x1:side*(.72+t*.72),y1:-.68-t*.72,bend:side*(.18+Math.sin(i*1.71)*.18),z:-.1+(i%7)*.035,phase:i*1.618,sway:.025+(i%5)*.009});for(let j=0;j<samples;j++){const k=(i*samples+j)*3;strandCol[k]=c.r;strandCol[k+1]=c.g;strandCol[k+2]=c.b;}}
const strandCloud=points(strandPos,strandCol,.009,.58);hairGroup.add(strandCloud.object);
// A restrained halo of fine particles gives the figure depth without a solid glow shell.
{
  const r=rng(0x71a9d3),p=[],c=[],ca=new THREE.Color(0x1a9dc9),cb=new THREE.Color(0x55ffe0);
  for(let i=0;i<1150;i++){
    const a=r()*Math.PI*2,rad=.92+r()*.58,y=(r()-.5)*2.7;
    p.push(Math.cos(a)*rad,y+.35,Math.sin(a)*.32-.72);
    const q=ca.clone().lerp(cb,r()*.5);c.push(q.r,q.g,q.b);
  }
  const halo=points(p,c,.0085,.23);character.add(halo.object);
}
const orbitGroup=new THREE.Group();character.add(orbitGroup);
function ring(radius,tube,color,opacity){const g=new THREE.TorusGeometry(radius,tube,4,96),m=new THREE.MeshBasicMaterial({color,transparent:true,opacity,blending:THREE.AdditiveBlending,depthWrite:false});return new THREE.Mesh(g,m);}
const ringA=ring(1.72,.006,0x29d7ee,.3),ringB=ring(1.92,.004,0x35f3a5,.22);ringA.rotation.x=1.18;ringB.rotation.x=1.42;ringA.position.y=ringB.position.y=-.55;orbitGroup.add(ringA,ringB);
const ambient=ellipsoid(character,420,1.72,1.58,.2,0,-.4,-.38,4001,cyan,teal,.011,false);
const state={mode:"idle",emotion:"neutral",music:false,musicLevel:0,beat:false,speechLevel:0,pointerX:0,pointerY:0};
window.setGiaState=v=>{if(["idle","listening","thinking","speaking"].includes(v))state.mode=v;};
window.setGiaEmotion=v=>{if(["neutral","happy","curious","confused","empathetic","excited"].includes(v))state.emotion=v;};
window.setGiaMusic=(active,level,beat)=>{state.music=!!active;state.musicLevel=Math.max(0,Math.min(1,Number(level)||0));state.beat=!!beat;};
window.setGiaSpeechLevel=v=>{state.speechLevel=Math.max(0,Math.min(1,Number(v)||0));};
root.addEventListener("pointermove",e=>{const r=root.getBoundingClientRect();state.pointerX=((e.clientX-r.left)/Math.max(1,r.width)-.5)*2;state.pointerY=((e.clientY-r.top)/Math.max(1,r.height)-.5)*2;},{passive:true});
let width=1,height=1;function resize(){width=Math.max(1,root.clientWidth);height=Math.max(1,root.clientHeight);camera.aspect=width/height;camera.position.z=width/height<.82?14.2:12.6;camera.lookAt(0,.08,0);camera.updateProjectionMatrix();renderer.setSize(width,height,false);}
if(typeof ResizeObserver!=="undefined")new ResizeObserver(resize).observe(root);else window.addEventListener("resize",resize);resize();
const clock=new THREE.Clock();let lastFrame=0,hidden=document.hidden;document.addEventListener("visibilitychange",()=>hidden=document.hidden);
renderer.domElement.addEventListener("webglcontextlost",e=>{e.preventDefault();if(fallback){fallback.hidden=false;fallback.textContent="3D rendering paused — WebGL context was lost.";}},false);
function animate(now){requestAnimationFrame(animate);if(hidden||now-lastFrame<32)return;const dt=Math.min(clock.getDelta(),.05),t=clock.elapsedTime;lastFrame=now;
const listening=state.mode==="listening"?1:0,thinking=state.mode==="thinking"?1:0,speaking=state.mode==="speaking"?1:0,music=state.music?state.musicLevel:0;
bodyGroup.position.y+=(Math.sin(t*1.15)*.018+music*(state.beat ? .02 : .006)-bodyGroup.position.y)*Math.min(1,dt*5);
headGroup.position.y=1.12+Math.sin(t*1.15-.22)*.009+music*.004;
bodyGroup.rotation.z+=(Math.sin(t*.48)*.012+listening*.035-bodyGroup.rotation.z)*Math.min(1,dt*3);
headGroup.rotation.y+=(state.pointerX*.16+thinking*.12-listening*.05-headGroup.rotation.y)*Math.min(1,dt*3);
headGroup.rotation.x+=(-state.pointerY*.08+Math.sin(t*.45)*.018+thinking*.06-headGroup.rotation.x)*Math.min(1,dt*3);
const tilt=state.emotion==="curious"?.09:state.emotion==="empathetic"?-.045:state.emotion==="excited"?.035:0;
headGroup.rotation.z+=(tilt+listening*.018-headGroup.rotation.z)*Math.min(1,dt*2.5);
const speech=Math.max(speaking*.25,state.speechLevel);
mouth.scale.y+=(1+speech*.85-mouth.scale.y)*Math.min(1,dt*14);
mouth.scale.x+=(1+speech*.12-mouth.scale.x)*Math.min(1,dt*10);
eyeL.scale.set(1,state.emotion==="happy"||state.emotion==="excited"?1.12:1,1);
eyeR.scale.copy(eyeL.scale);
faceParticleMaterial.opacity=.76+Math.sin(t*1.8)*.035+listening*.07;
faceParticles.scale.set(1+music*.008,1+music*.012,1);
hairGroup.rotation.z+=(Math.sin(t*.55)*.018+music*.035+(state.beat ? .018 : 0)-hairGroup.rotation.z)*Math.min(1,dt*3);
const attr=strandCloud.geometry.attributes.position.array;
for(let i=0;i<strandDefs.length;i++){const d=strandDefs[i];for(let j=0;j<samples;j++){const q=j/(samples-1),u=1-q,k=(i*samples+j)*3;attr[k]=u*u*u*d.x0+3*u*u*q*(d.x0+d.bend)+3*u*q*q*(d.x1-d.bend)+q*q*q*d.x1+Math.sin(t*1.35+d.phase-q*3.8)*d.sway*(.65+music*1.8)*q*q;attr[k+1]=u*u*u*d.y0+3*u*u*q*(d.y0+.18)+3*u*q*q*(d.y1+.35)+q*q*q*d.y1+Math.cos(t*.9+d.phase-q*3.1)*d.sway*.35*q*q;attr[k+2]=d.z+Math.sin(t*.8+d.phase)*.018*q;}}
strandCloud.geometry.attributes.position.needsUpdate=true;
orbitGroup.rotation.y=Math.sin(t*.16)*.08;ringA.rotation.z+=dt*(.035+music*.18);ringB.rotation.z-=dt*(.025+music*.12);
ambient.object.rotation.y=t*.018;ambient.object.position.y=Math.sin(t*.5)*.035;
renderer.render(scene,camera);}
requestAnimationFrame(animate);
})();