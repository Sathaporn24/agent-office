import * as THREE from 'three';
import {A,AT_DESK,HAIRS,ISO_POLAR,ISO_YAW,M4,addInst,addSpot,addZonePills,adopt,block,boxFitPoints,buildNav,buildWaypoints,flushInstanced,glb,hash,nearestWp,need,office,fillRoomPills,poolKey,roleOf,roomSlots,sharedMat,single,toWorld} from './core.js';

const {ACCSOCK,ACCT,DESKS,EMISSIVE_STRENGTH,OBST,SP,T,deskById,chars,renderer,hemi,warmFill,moon,pointLights,target,camDir,bloomPass,vignettePass,shared}=office;

/* ---------- Hell theme: room assembled from the assets/hell modules ---------- */
const canvasTex=(w,h,draw)=>{const c=document.createElement('canvas');c.width=w;c.height=h;draw(c.getContext('2d'),w,h);
  const t=new THREE.CanvasTexture(c);t.colorSpace=THREE.SRGBColorSpace;t.anisotropy=8;return t};
// Seeded noise so the same room looks the same on every load.
const rng=s=>()=>{s=s+0x6D2B79F5|0;let t=Math.imul(s^s>>>15,1|s);t=t+Math.imul(t^t>>>7,61|t)^t;return((t^t>>>14)>>>0)/4294967296};
const THAI='"IBM Plex Sans Thai"';
const lavaU={uTime:{value:0},uGain:{value:1}};
const lavaMat=new THREE.ShaderMaterial({name:'LAVA_flow',uniforms:lavaU,
  vertexShader:`varying vec2 vW;void main(){vec4 p=vec4(position,1.);
  #ifdef USE_INSTANCING
  p=instanceMatrix*p;
  #endif
  vec4 w=modelMatrix*p;vW=w.xz;gl_Position=projectionMatrix*viewMatrix*w;}`,
  fragmentShader:`uniform float uTime,uGain;varying vec2 vW;
  float h(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
  float n(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+1.),f.x),f.y);}
  float fbm(vec2 p){float v=0.,a=.5;for(int i=0;i<4;i++){v+=a*n(p);p*=2.1;a*=.5;}return v;}
  void main(){vec2 p=vW*1.6;float t=uTime*.18;
    float q=fbm(p+vec2(t,-t*.6));float r=fbm(p*1.7+q*2.2-vec2(t*.4,t));
    float crust=smoothstep(.42,.62,r);
    vec3 hot=mix(vec3(1.,.36,.08),vec3(1.,.78,.25),smoothstep(.2,.0,abs(r-.45)));
    gl_FragColor=vec4(mix(hot,vec3(.22,.05,.03),crust)*uGain*.7,1.);
    #include <colorspace_fragment>
  }`});
const EMBER=new THREE.Color('#ff3b1f');
const emberMat=new THREE.MeshBasicMaterial({name:'EMBER_glow',color:EMBER.clone()});
const runeMat=new THREE.MeshBasicMaterial({name:'RUNE_circle',color:'#ff7a3a',transparent:true,opacity:.5,depthWrite:false,blending:THREE.AdditiveBlending,polygonOffset:true,polygonOffsetFactor:-2,polygonOffsetUnits:-2});
const signBlank=new THREE.MeshBasicMaterial({name:'SIGN_blank',color:'#1b0b0a'});
const HELL_SPECIAL={LAVA_flow:()=>lavaMat,EMBER_glow:()=>emberMat,RUNE_circle:()=>runeMat};
// The baked albedos are near-black basalt; lift the big surfaces so the floor and walls read like warm worn stone.
const HELL_LIFT={H_cracked_stone:1.7,H_basalt:1.65,H_basalt_dark:1.6,H_obsidian:1.2};
const HELL_ACC=['yama_crown','yama_robe','yama_face','eyebags','hair_messy_a','hair_messy_b','hair_messy_c','tie_loose','badge_damned','shirt_torn'];
const HELL=office.HELL={flames:[],cages:[],souls:[],altar:null,tridents:[],roomPills:[],dispatchRooms:new Set(),backlog:null,backlogKey:'',runeFlash:0,dispatching:false,heat:.4};
const hellOf=new Map();

// Cloth fills the whole UV square (the mesh already has the torn hem), so only the text needs fitting.
function bannerTex(lines,w,h){
  const R=rng(hash(lines.join('|')));
  return canvasTex(w,h,g=>{
    g.fillStyle='#6e0f0c';g.fillRect(0,0,w,h);
    for(let i=0;i<w*h/350;i++){g.fillStyle=`rgba(0,0,0,${R()*.18})`;g.fillRect(R()*w,R()*h,2+R()*10,1+R()*3)}
    g.fillStyle='rgba(0,0,0,.35)';g.fillRect(0,0,w,h*.05);
    let size=h*.8/(lines.length*1.18);
    g.font=`600 ${size}px ${THAI}`;
    const widest=Math.max(...lines.map(t=>g.measureText(t).width));if(widest>w*.88)size*=w*.88/widest;
    g.font=`600 ${size}px ${THAI}`;g.textAlign='center';g.textBaseline='middle';
    const step=size*1.18, y0=h*.46-(lines.length-1)*step/2;
    lines.forEach((t,i)=>{g.lineWidth=size*.12;g.strokeStyle='#1a0504';g.strokeText(t,w/2,y0+i*step);
      g.fillStyle='#ffd9a8';g.shadowColor='#ff5a1f';g.shadowBlur=18;g.fillText(t,w/2,y0+i*step);g.shadowBlur=0});
  });
}
function plateDraw(g,w,h,lines,ink='#ffb37a'){
  g.fillStyle='#1b0b0a';g.fillRect(0,0,w,h);g.strokeStyle='#8a3a22';g.lineWidth=h*.06;g.strokeRect(h*.05,h*.05,w-h*.1,h-h*.1);
  const size=h*.72/(lines.length*1.2);g.font=`600 ${size}px ${THAI}`;g.textAlign='center';g.textBaseline='middle';
  lines.forEach((t,i)=>{g.fillStyle=Array.isArray(ink)?ink[i]:ink;g.shadowColor='#ff5a1f';g.shadowBlur=14;g.fillText(t,w/2,h/2+(i-(lines.length-1)/2)*size*1.2+size*.05)});
  g.shadowBlur=0;
}
const signTex=(lines,w=512,h=140)=>canvasTex(w,h,(g)=>plateDraw(g,w,h,lines));
// Light glyphs on black, so the desk's status colour (emissive) tints the code like the modern screens.
function hellScreenTex(){
  const R=rng(99);
  return canvasTex(256,160,(g,w,h)=>{g.fillStyle='#000';g.fillRect(0,0,w,h);
    for(let y=14;y<h-24;y+=11){let x=12+(y%3)*10;while(x<w-20){const l=8+R()*40;g.fillStyle=R()<.2?'#ffffff':R()<.5?'#9a9a9a':'#5a5a5a';g.fillRect(x,y,l,5);x+=l+6}}
    g.fillStyle='#fff';g.font='bold 18px monospace';g.fillText('ERROR ×99',w-118,h-8)});
}
function underTex(W,D){
  const R=rng(5);
  return canvasTex(512,512*D/W|0,(g,w,h)=>{g.fillStyle='#160606';g.fillRect(0,0,w,h);
    const blob=(x,y,r,a)=>{const gr=g.createRadialGradient(x,y,0,x,y,r);gr.addColorStop(0,`rgba(255,90,31,${a})`);gr.addColorStop(1,'rgba(255,90,31,0)');g.fillStyle=gr;g.fillRect(0,0,w,h)};
    // hotter towards the lava along the front and right edges
    for(let i=0;i<26;i++)blob(w*(.5+R()*.5),h*(.55+R()*.45),30+R()*60,.75);
    for(let i=0;i<10;i++)blob(R()*w,R()*h,16+R()*30,.45);
  });
}
const flameTex=canvasTex(64,128,(g)=>{const gr=g.createRadialGradient(32,92,2,32,80,58);
  gr.addColorStop(0,'rgba(255,240,180,1)');gr.addColorStop(.25,'rgba(255,170,60,.95)');gr.addColorStop(.6,'rgba(255,70,20,.55)');gr.addColorStop(1,'rgba(120,10,0,0)');
  g.fillStyle=gr;g.beginPath();g.moveTo(32,4);g.bezierCurveTo(56,50,60,90,32,124);g.bezierCurveTo(4,90,8,50,32,4);g.fill()});
const soulTex=canvasTex(64,96,(g)=>{const gr=g.createRadialGradient(32,40,2,32,44,40);
  gr.addColorStop(0,'rgba(220,245,255,1)');gr.addColorStop(.4,'rgba(120,200,255,.7)');gr.addColorStop(1,'rgba(60,120,255,0)');
  g.fillStyle=gr;g.beginPath();g.ellipse(32,40,26,32,0,0,Math.PI*2);g.fill();g.fillRect(24,60,16,30)});
function flame(x,y,z,s=1){
  const sp=new THREE.Sprite(new THREE.SpriteMaterial({map:flameTex,blending:THREE.AdditiveBlending,depthWrite:false,transparent:true}));
  sp.position.set(x,y+.22*s,z);sp.scale.set(.35*s,.6*s,1);office.world.add(sp);HELL.flames.push({sp,s,ph:(hash(x+','+z)%628)/100});
}
function spawnSoul(ch){
  const sp=new THREE.Sprite(new THREE.SpriteMaterial({map:soulTex,blending:THREE.AdditiveBlending,depthWrite:false,transparent:true}));
  sp.position.copy(ch.g.position).y+=1.3;sp.scale.set(.45,.68,1);office.world.add(sp);HELL.souls.push({sp,t0:performance.now(),y0:sp.position.y});
}
// A module with a per-object part (screen, door, beam, rune, sign) is cloned; everything else is instanced.
function needsOwn(tpl){let u=false;tpl.traverse(o=>{if(o.userData.sign||/^(screen|door|beam|rune)$/.test(o.name))u=true});return u}
const NOT_SOLID=/chain_1m|banner|board_|torch_wall|altar_summon|symbol_|wall_banner/;
// Thin glowing fissures across the floor: one jagged ribbon each, all merged into a single mesh plus a soft additive halo.
function addCracks(list){
  const core={p:[],i:[]},halo={p:[],i:[]};
  const ribbon=(B,pts,w,y)=>{
    pts.forEach((p,k)=>{const a=pts[Math.max(0,k-1)],b=pts[Math.min(pts.length-1,k+1)];let tx=b[0]-a[0],tz=b[1]-a[1];const L=Math.hypot(tx,tz)||1;tx/=L;tz/=L;
      const hw=w*.5*Math.max(.15,p[2]),v=B.p.length/3;B.p.push(p[0]-tz*hw,y,p[1]+tx*hw,p[0]+tz*hw,y,p[1]-tx*hw);
      if(k)B.i.push(v-2,v-1,v,v-1,v+1,v)});
  };
  for(const [x,z,len,ang,w=.12] of list){
    const R=rng(hash(x+','+z)),n=Math.max(3,Math.round(len/.3)),dx=Math.cos(ang),dz=Math.sin(ang),pts=[];
    for(let k=0;k<=n;k++){const t=k/n,j=k&&k<n?(R()-.5)*.32:0;pts.push([x+dx*len*(t-.5)-dz*j,z+dz*len*(t-.5)+dx*j,Math.sin(Math.PI*t)])}
    ribbon(core,pts,w,.03);ribbon(halo,pts,w*3.4,.026);
  }
  const mk=(B,mat)=>{const g=new THREE.BufferGeometry();g.setAttribute('position',new THREE.Float32BufferAttribute(B.p,3));g.setIndex(B.i);office.world.add(new THREE.Mesh(g,mat))};
  if(!core.p.length)return;
  mk(halo,new THREE.MeshBasicMaterial({color:'#ff5a1f',transparent:true,opacity:.3,blending:THREE.AdditiveBlending,depthWrite:false,side:THREE.DoubleSide}));
  mk(core,lavaMat);
}
// Glass-walled room (the endless meeting): obsidian posts and rails, faint red glass, a gap left for the door.
function glassRoom(g){
  const h=g.h||2.4, post=sharedMat('H_obsidian');
  const glass=new THREE.MeshStandardMaterial({color:'#ff8a5a',transparent:true,opacity:.13,roughness:.05,metalness:.1,depthWrite:false,side:THREE.DoubleSide});
  const box=(w,hh,d,x,y,z,rot,m)=>{const o=new THREE.Mesh(new THREE.BoxGeometry(w,hh,d),m);o.position.set(x,y,z);o.rotation.y=rot;office.world.add(o)};
  const sides=[[g.x0,g.z0,g.x1,g.z0],[g.x1,g.z0,g.x1,g.z1],[g.x0,g.z1,g.x1,g.z1],[g.x0,g.z0,g.x0,g.z1]];
  sides.forEach(([ax,az,bx,bz],si)=>{
    if((g.skip||[]).includes(si))return;
    const L=Math.hypot(bx-ax,bz-az),rot=ax===bx?Math.PI/2:0,ux=(bx-ax)/L,uz=(bz-az)/L;
    let segs=[[0,L]];if(g.door&&g.door.side===si){const m=g.door.at*L,hw=(g.door.w||1.2)/2;segs=[[0,m-hw],[m+hw,L]]}
    for(const [s0,s1] of segs){if(s1-s0<.05)continue;const mx=ax+ux*(s0+s1)/2,mz=az+uz*(s0+s1)/2,len=s1-s0;
      box(len,h-.12,.03,mx,h/2,mz,rot,glass);box(len,.08,.08,mx,h,mz,rot,post);box(len,.08,.08,mx,.04,mz,rot,post);
      OBST.push({x:mx,z:mz,rot,x0:-len/2-.15,x1:len/2+.15,z0:-.3,z1:.3});
      for(const e of [s0,s1]){const px=ax+ux*e,pz=az+uz*e;box(.12,h+.06,.12,px,(h+.06)/2,pz,0,post)}}
  });
}
// Each zone gets its own floor (inlaid stone, rusted grating, a red runner) with a raised trim, so the work floor reads as separate areas.
function zoneFloor(a){
  const w=a.x1-a.x0,d=a.z1-a.z0,g=new THREE.PlaneGeometry(w,d),uv=g.attributes.uv;
  for(let i=0;i<uv.count;i++)uv.setXY(i,uv.getX(i)*w,uv.getY(i)*d);
  const m=new THREE.Mesh(g,sharedMat(a.mat));m.rotation.x=-Math.PI/2;m.position.set((a.x0+a.x1)/2,.04,(a.z0+a.z1)/2);m.receiveShadow=true;office.world.add(m);
  if(!a.trim)return;
  const t=sharedMat(a.trim),bar=(bw,bd,x,z)=>{const o=new THREE.Mesh(new THREE.BoxGeometry(bw,.07,bd),t);o.position.set(x,.035,z);o.receiveShadow=true;office.world.add(o)};
  bar(w+.12,.12,(a.x0+a.x1)/2,a.z0);bar(w+.12,.12,(a.x0+a.x1)/2,a.z1);bar(.12,d,a.x0,(a.z0+a.z1)/2);bar(.12,d,a.x1,(a.z0+a.z1)/2);
}
function placeItem(model,pos,rot=0,scale=1,rx=0){
  const tpl=T[model];if(!tpl)return null;
  const [x,y,z]=pos;
  const obj=needsOwn(tpl)?single(model,x,y,z,rot,scale,rx):(addInst(model,x,y,z,rot,scale,rx),null);
  if(y<.5&&!rx&&!NOT_SOLID.test(model))block(model,x,z,rot,scale);
  tpl.updateMatrixWorld(true);
  const M=M4(x,y,z,rot,scale,rx), v=new THREE.Vector3(), s=Array.isArray(scale)?scale[1]:scale;
  tpl.traverse(o=>{if(/^FLAME_/.test(o.name)){v.setFromMatrixPosition(o.matrixWorld).applyMatrix4(M);flame(v.x,v.y,v.z,s)}});
  return obj;
}
function setSign(obj,tex){
  obj?.traverse(o=>{if(!o.userData.sign)return;tex.flipY=false;
    o.material=new THREE.MeshStandardMaterial({map:tex,emissive:'#ffffff',emissiveMap:tex,emissiveIntensity:.3,roughness:.95,side:THREE.DoubleSide})});
}
let hellScreen=null;
function hellScreens(root,list){
  root?.traverse(o=>{if(!o.isMesh||!(o.name==='screen'||(o.material?.name||'').startsWith('M_screen')))return;
    const m=new THREE.MeshStandardMaterial({color:'#050202',roughness:.3,emissive:'#0e1522',emissiveMap:hellScreen,emissiveIntensity:.14});
    o.material=m;list.push(m)});
}
function drawBacklog(c){
  const b=HELL.backlog;if(!b)return;
  const key=c.join(',');if(key===HELL.backlogKey)return;HELL.backlogKey=key;
  const g=b.canvas.getContext('2d'),w=b.canvas.width,h=b.canvas.height;
  plateDraw(g,w,h,['งานกรรมค้าง',`ทำอยู่ ${c[0]} · รอคิว ${c[1]}`,`ติดโควตา ${c[2]}`],['#ffb37a','#ffd9a8',c[2]?'#ff5a3a':'#ffd9a8']);
  b.tex.needsUpdate=true;need();
}
function hellDesk(d){
  const [x,y,z]=d.pos, rot=d.rot||0, h=hash(d.id), screens=[];
  const at=(lx,lz)=>toWorld(x,z,rot,lx,lz);
  addInst('hell/furniture/desk_obsidian',x,y,z,rot);
  const [cx,cz]=at(0,.62);addInst('hell/furniture/chair_spiked',cx,y,cz,rot+Math.PI);
  // CRT sits to one side so the seated soul's face stays visible from the iso camera.
  const [mx,mz]=at(.44,-.1);hellScreens(single('hell/furniture/monitor_crt_hell',mx,y+.75,mz,rot-.35),screens);
  const [kx,kz]=at(-.05,.17);addInst('hell/furniture/keyboard_bone',kx,y+.75,kz,rot);
  if(h%3){const [px,pz]=at(-.56,-.08);addInst('hell/furniture/paper_stack',px,y+.75,pz,rot+((h>>3)%7-3)*.1)}
  if(h%2){const [ux,uz]=at(-.28,.2);addInst('hell/furniture/mug_skull',ux,y+.75,uz,rot+.3)}
  block('hell/furniture/desk_obsidian',x,z,rot);block('hell/furniture/chair_spiked',cx,cz,rot,1,.12);
  const spot=addSpot(d.role==='dev'?'desk':'judge',{id:d.id,role:d.role,room:d.room,x:cx,y,z:cz,rot:rot+Math.PI,wp:d.wp,screens,owner:null,sit:true});
  DESKS.push(spot);deskById.set(d.id,spot);
}
function initHellCamera(layout){
  const rm=layout.room, W=rm.width, D=rm.depth;
  office.wholePts=[];
  office.fitPts=[[0,-1.1,0],[W,-1.1,0],[0,-1.1,D],[W,-1.1,D],[0,rm.height,0],[W,rm.height,0],[0,rm.height,D]];
  const t=layout.camera?.target||[W/2,1.35,D/2];
  target.set(t[0],t[1],t[2]);camDir.set(1,1,1).normalize();office.baseAzimuth=ISO_YAW;office.basePolar=ISO_POLAR;
  warmFill.target.position.copy(target);moon.target.position.copy(target);
}
// The hall is generated, not drawn: one walled room per team (two per row, at most MAX_HELL_ROOMS) and a shared wing on the
// right with the meeting room, the Rate Limit cages, the summoning altar and the survival cauldrons, so the floor grows with the team count.
const ROOM_W=12, CORR=2, WING=11, MAX_HELL_ROOMS=8;
const ROOM_ACCENT=['#d9a21b','#e0452a','#3fa7c9','#a35bd6','#7fb453','#d97eaa','#bf823f','#706fda'];
function hellLayout(n){
  n=Math.max(1,Math.min(MAX_HELL_ROOMS,n|0));
  const P=Math.PI,H=P/2, cols=n===1?1:2, rows=Math.ceil(n/cols), RD=rows===1?14:12, X=cols*ROOM_W+WING, Z=rows*RD+(rows-1)*CORR, x0=cols*ROOM_W;
  const items=[],desks=[],spots=[],cages=[],areas=[],lights=[],zones=[],banners=[],boards=[],thrones=[],cauldrons=[],rooms=[];
  const it=(model,x,z,rot=0,y=0,extra={})=>items.push({model,pos:[x,y,z],rot,...extra});
  const spot=(pool,room,x,z,rot=0,anim='idle',y=0,extra={})=>spots.push({id:pool+(room??'')+'_'+spots.length,pool,room,pos:[x,y,z],rot,anim,...extra});
  const area=(ax,az,bx,bz,mat,trim)=>areas.push({x0:ax,z0:az,x1:bx,z1:bz,mat,trim});
  // prio 0 lamps are lit first when the quality level caps the light count: one per room, then the cauldrons.
  const light=(x,y,z,color,intensity,distance,prio=2)=>lights.push({pos:[x,y,z],color,intensity,distance,prio});
  // Shoulder-high partitions built from 1 m wall pieces, leaving door gaps.
  const wall=(axis,at,from,to,gaps=[],h=.35)=>{
    for(let a=from;a<to-.01;){
      let b=Math.min(to,a+1);const g=gaps.find(([g0,g1])=>a<g1-.01&&b>g0+.01);
      if(g){if(a<g[0]-.01)b=g[0];else{a=g[1];continue}}
      const len=b-a,m=(a+b)/2,model='hell/env/wall_volcanic_1m_'+'abc'[items.length%3];
      items.push(axis==='x'?{model,pos:[m,0,at],rot:0,scale:[len,h,1]}:{model,pos:[at,0,m],rot:H,scale:[len,h,1]});a=b;
    }
  };
  const SLOGAN=[['อยู่กันแบบครอบครัว'],['deadline คือเมื่อวาน'],['ทำงานจนกว่าจะเสร็จ!!!'],['แก้รอบสุดท้าย (ครั้งที่ 99)']];
  for(let r=0;r<n;r++){
    const c=r%cols,row=Math.floor(r/cols),ox=c*ROOM_W,oz=row*(RD+CORR),acc='R_room'+r;
    const at=(m,x,z,rot=0,y=0,extra)=>it(m,ox+x,oz+z,rot,y,extra), sp=(pool,x,z,rot,anim,y,extra)=>spot(pool,r,ox+x,oz+z,rot,anim,y,extra);
    rooms.push({x0:ox,z0:oz,x1:ox+ROOM_W,z1:oz+RD});
    // Yama's dais against the back of the room, the judgement line in front of it.
    at('hell/env/dais_2tier',6,1.95);at('hell/env/stairs_dais',6,3.45);
    thrones.push({room:r,pos:[ox+6,.6,oz+1.15],rot:0,desk:[ox+6,.6,oz+2.6]});
    [4.6,3.8,3.0,2.2].forEach(x=>sp('queue',x,4.4,P,'wait'));
    at('hell/furniture/chair_spiked',8.9,4.4,0);sp('lead2',8.9,4.4,0,'sit_idle');
    // Desk pods pushed front to front; the left pod of the back row seats review and research.
    const pod=(xs,z,judge)=>xs.forEach((x,k)=>{for(const [dz,rot,role] of [[0,P,'qa'],[.8,0,'research']])
      desks.push({id:'d'+r+'_'+desks.length,role:judge&&k===0?role:'dev',room:r,pos:[ox+x,0,oz+z+dz],rot})});
    pod([1.6,3.25,4.9],6.0);pod([7.1,8.75,10.4],6.0);pod([1.6,3.25,4.9],9.4,true);
    // Break nook: stone stools and a spot to stare at the wall.
    [[7.6,9.6,.4],[8.8,9.3,0],[10.0,9.6,-.4]].forEach(([x,z,rot])=>sp('rest',x,z,rot,'sit_idle',0,{rock:true}));
    [[7.6,11.0],[8.8,11.2],[10.0,11.0]].forEach(([x,z])=>sp('rest',x,z,P,'idle'));
    [[11.2,5.0],[11.3,8.4],[6.0,8.2],[.9,8.2]].forEach(([x,z])=>sp('extra',x,z,-H,'idle'));
    at('hell/props/skull_pile',11.2,11.3,-.6);at('hell/props/torch_stand',.9,4.4);at('hell/props/torch_stand',11.2,1.0);
    if(row===0){at('hell/props/torch_wall',2.6,.3,0,2.3);at('hell/props/torch_wall',9.4,.3,0,2.3);
      banners.push({model:'hell/props/banner_torn_l',pos:[ox+6,3.4,oz+.36],rot:0,lines:SLOGAN[r%SLOGAN.length]})}
    area(ox+.5,oz+5.05,ox+11.5,oz+7.75,'H_basalt_dark',acc);area(ox+.5,oz+8.45,ox+5.9,oz+11.6,'H_obsidian',acc);
    area(ox+6.9,oz+8.7,ox+10.9,oz+11.7,'H_basalt',null);area(ox+1.6,oz+4.05,ox+5.2,oz+4.75,'H_cloth_red','H_gold_trim');
    light(ox+6,3.4,oz+4.2,'#ff6a2a',6,10,0);light(ox+6,2.8,oz+8,'#ff7a3a',6,12,1);
    zones.push({room:r,label:'',pos:[ox+6,3.6,oz+2.2]});
    // Partitions: between the two columns, along the corridor, and towards the shared wing.
    const gap=[[oz+4.0,oz+5.3]];
    if(c===0&&cols===2)wall('z',ROOM_W,oz,oz+RD,gap);
    if(c===cols-1)wall('z',x0,oz,oz+RD,gap);
    const corridorDoor=[[ox+10.7,ox+11.9]];
    if(row>0)wall('x',oz,ox,ox+ROOM_W,corridorDoor);
    if(row<rows-1)wall('x',oz+RD,ox,ox+ROOM_W,corridorDoor);
  }
  // Shared wing: endless meeting behind glass, the server furnaces, the cages, the altar and the cauldrons.
  const glass={x0:x0+.6,z0:.35,x1:x0+5.8,z1:4.3,h:2.4,skip:[0],door:{side:2,at:.75,w:1.1}};
  it('hell/furniture/altar_meeting',x0+3.2,2.3);
  for(const x of [2.1,3.2,4.3]){it('hell/furniture/chair_spiked',x0+x,1.25,0);it('hell/furniture/chair_spiked',x0+x,3.35,P)}
  it('hell/furniture/chair_spiked',x0+1.1,2.3,H);it('hell/furniture/chair_spiked',x0+5.3,2.3,-H);
  area(x0+.6,.4,x0+5.8,4.25,'H_obsidian',null);
  banners.push({model:'hell/props/banner_torn_m',pos:[x0+3.2,2.9,.36],rot:0,lines:['ประชุมอีกนิดเดียว']});
  for(const x of [7.0,8.0,9.0])it('hell/furniture/furnace_server',x0+x,.9,0);
  it('hell/furniture/storage_cage_shelf',x0+10.3,.55);area(x0+6.4,.4,x0+10.9,1.9,'H_iron_rust','H_basalt_dark');
  const cageRows=rows>1?[6.3,10.3]:[6.3];
  for(const cz of cageRows)[6.6,8.0,9.4].forEach(x=>{cages.push({id:'c'+cages.length,pos:[x0+x,0,cz],rot:0});it('hell/props/gallows_post',x0+x,cz-1.9)});
  area(x0+5.8,4.9,x0+10.8,cageRows.at(-1)+1.1,'H_iron_rust','H_basalt_dark');
  const altar=[x0+2.4,6.6];
  const cauldronZ=rows>1?[14.2,21.6]:[10.9];
  for(const zc of cauldronZ){
    const C=[x0+6.3,zc];cauldrons.push({pos:[C[0],0,C[1]]});
    [[-1.95,0,H],[0,-1.95,0],[1.95,0,-H],[0,1.95,P]].forEach(([dx,dz,rot])=>spot('rock',null,C[0]+dx,C[1]+dz,rot,'sit_idle',0,{rock:true}));
    for(let i=0;i<6;i++){const a=i/6*2*P+.3;spot('soak',null,+(C[0]+Math.sin(a)*.9).toFixed(2),+(C[1]+Math.cos(a)*.9).toFixed(2),+a.toFixed(3),'idle',.45)}
    area(C[0]-2.6,C[1]-2.6,C[0]+2.6,C[1]+2.6,'H_basalt','H_copper');
    it('hell/props/torch_stand',C[0]-2.3,C[1]-2.3);light(C[0],2.2,C[1],'#ff8a30',7,9,1);
  }
  // Loiterers when every room and cauldron is full: along the corridor and down the wing.
  const ex=[[x0+1.3,9.6],[x0+1.3,11.2],[x0+3.4,9.7],[x0+9.9,Z-1.2],[x0+1.5,Z-1.2],[x0+3.2,Z-1.6]];
  if(rows>1){
    for(let row=1;row<rows;row++){
      for(let x=2;x<x0-1;x+=2.5)ex.push([x,row*(RD+CORR)-CORR/2]);
    }
    ex.push([x0+1.4,16],[x0+1.4,19],[x0+10,16],[x0+10,19]);
  }
  for(const [x,z] of ex)spot('extra',null,x,z,0,'idle');
  it('hell/props/spike_rock',x0+10.2,Z-.9,-.7);it('hell/props/skull_pile',x0+.9,Z-.6,.5);
  for(let z=3;z<Z-1;z+=4)it('hell/props/torch_wall',.3,z,H,2.3);
  boards.push({model:'hell/props/board_backlog',pos:[2.2,1.6,.36],rot:0,kind:'backlog'},{model:'hell/props/board_deadline',pos:[9.8,1.6,.36],rot:0,kind:'deadline'});
  light(x0+3.2,2.6,2.3,'#ff5a2a',5,8);light(x0+8,2.8,cageRows.at(-1)+.3,'#ff4518',5,9);light(altar[0],1.8,altar[1],'#ff5018',5,8);
  zones.push({label:'ห้องประชุมไม่รู้จบ',pos:[x0+3.2,3.0,2.3]},{label:'คุก Rate Limit',pos:[x0+8,3.4,6.3]},{label:'แท่นอัญเชิญ (คิวงาน)',pos:[altar[0],1.8,altar[1]]},
    {label:'เซิร์ฟเวอร์นรก',pos:[x0+8,3.0,1.0]},{label:'มุมเอาตัวรอด',pos:[x0+6.3,2.8,cauldronZ[0]]});
  // Lava seeps through the slabs all over the hall.
  const R=rng(n*7919+13),cracks=[];
  for(let k=0,m=Math.round(X*Z/13);k<m;k++)cracks.push([.8+R()*(X-1.6),.8+R()*(Z-1.6),.8+R()*1.8,R()*P,.07+R()*.07]);
  return {theme:'hell',n,rooms,room:{width:X+1,depth:Z+1,height:5.5},walls:{backSkip:[]},camera:{target:[X/2,1.35,Z/2]},
    thrones,desks,spots,cages,cauldrons,altar:{pos:[altar[0],0,altar[1]]},items,areas,glass:[glass],cracks,banners,boards,zones,lights};
}
async function buildHell(n){
  const json=f=>fetch(A+f).then(r=>{if(!r.ok)throw new Error(f+' '+r.status);return r.json()});
  const [hm,cm]=await Promise.all([json('hell/materials.json'),json('hell/characters/manifest.json')]);
  const lay=hellLayout(n);
  Object.assign(office.MATS,hm,{C_eyebag:{color:'#5B4660',roughness:.9,metalness:0}});
  // Each team's room trims its floors in its own colour, the same colour as its name pill.
  ROOM_ACCENT.forEach((c,i)=>{office.MATS['R_room'+i]={color:c,roughness:.5,metalness:.4,emissive:c};EMISSIVE_STRENGTH['R_room'+i]=.45});
  for(const it of cm.items||[]){const m=/acc_(\w+)\.glb$/.exec(it.file);if(m)ACCSOCK['h:'+m[1]]=it.socket}
  const fonts=document.fonts?document.fonts.load(`600 64px ${THAI}`).catch(()=>{}):null;
  const FL=['a','b','c','d'].map(k=>'hell/env/floor_basalt_1x1_'+k), WL=['a','b','c'].map(k=>'hell/env/wall_volcanic_1m_'+k);
  const models=new Set([...FL,...WL,'hell/env/floor_edge_lava','hell/env/floor_edge_lava_corner','hell/env/chain_1m',
    'hell/furniture/desk_obsidian','hell/furniture/chair_spiked','hell/furniture/monitor_crt_hell','hell/furniture/keyboard_bone',
    'hell/furniture/paper_stack','hell/furniture/mug_skull','hell/furniture/throne_yama','hell/furniture/desk_yama',
    'hell/props/cage_hanging','hell/props/cauldron_copper','hell/props/cauldron_rock','hell/props/altar_summon',
    'hell/characters/acc_yama_trident_free']);
  for(const k of ['items','banners','boards'])for(const it of lay[k]||[])models.add(it.model);
  const list=[...models];
  const [gs,accs]=await Promise.all([Promise.all(list.map(glb)),Promise.all(HELL_ACC.map(n=>ACCT['h:'+n]?null:glb('hell/characters/acc_'+n))),fonts]);
  HELL_ACC.forEach((n,i)=>{if(accs[i])ACCT['h:'+n]=accs[i].scene});
  list.forEach((n,i)=>{T[n]=adopt(gs[i].scene)});
  initHellCamera(lay);
  hellScreen=hellScreenTex();hellScreen.flipY=false;
  const rm=lay.room, W=rm.width, D=rm.depth;
  // Floor slabs, the lava trench along the open front (+Z) and right (+X) edges, and the glow seen through slab gaps.
  for(let x=0;x<W-1;x++)for(let z=0;z<D-1;z++){const h=hash(x+','+z);addInst(FL[h%4],x+.5,0,z+.5,((h>>4)%4)*Math.PI/2)}
  for(let x=0;x<W-1;x++)addInst('hell/env/floor_edge_lava',x+.5,0,D-.5,0);
  for(let z=0;z<D-1;z++)addInst('hell/env/floor_edge_lava',W-.5,0,z+.5,Math.PI/2);
  addInst('hell/env/floor_edge_lava_corner',W-.5,0,D-.5,0);
  const under=new THREE.Mesh(new THREE.PlaneGeometry(W-1,D-1),new THREE.MeshBasicMaterial({map:underTex(W-1,D-1)}));
  under.rotation.x=-Math.PI/2;under.position.set((W-1)/2,-.2,(D-1)/2);office.world.add(under);
  const skip=lay.walls?.backSkip||[];
  for(let x=0;x<W;x++){const cx=x+.5;if(skip.some(([a,b])=>cx>a&&cx<b))continue;addInst(WL[hash('b'+x)%3],cx,0,0,0)}
  for(let z=0;z<D;z++)addInst(WL[hash('l'+z)%3],0,0,z+.5,Math.PI/2);
  for(const a of lay.areas||[])zoneFloor(a);
  for(const it of lay.items||[])placeItem(it.model,it.pos,it.rot||0,it.scale??1,it.rx||0);
  for(const g of lay.glass||[])glassRoom(g);
  addCracks(lay.cracks||[]);
  for(const b of lay.banners||[]){
    const sz=/_l$/.test(b.model)?[1400,311]:/_m$/.test(b.model)?[1000,400]:[700,570];
    setSign(placeItem(b.model,b.pos,b.rot||0),bannerTex(b.lines||[],sz[0],sz[1]));
  }
  for(const b of lay.boards||[]){
    const o=placeItem(b.model,b.pos,b.rot||0);
    if(b.kind==='backlog'){const tex=canvasTex(600,400,()=>{});HELL.backlog={canvas:tex.image,tex};HELL.backlogKey='';drawBacklog([0,0,0]);setSign(o,tex)}
    else setSign(o,signTex(['DEADLINE','เมื่อวาน'],600,400));
  }
  // Each room's Yama: throne on the dais, his desk facing him, the trident standing at his right hand.
  for(const th of lay.thrones){
    const tr=th.rot||0;placeItem('hell/furniture/throne_yama',th.pos,tr);
    const [sx,sz]=toWorld(th.pos[0],th.pos[2],tr,0,.08);
    const throne=addSpot('throne',{id:'throne'+th.room,room:th.room,x:sx,y:th.pos[1],z:sz,rot:tr,screens:[],owner:null,sit:true});
    DESKS.push(throne);
    hellScreens(placeItem('hell/furniture/desk_yama',th.desk,Math.PI+tr),throne.screens);
    const [tx,tz]=toWorld(th.pos[0],th.pos[2],tr,-.98,.22);
    const t=single('hell/characters/acc_yama_trident_free',tx,th.pos[1],tz,tr);t.userData.y0=th.pos[1];t.userData.room=th.room;HELL.tridents.push(t);
  }
  for(const d of lay.desks||[])hellDesk(d);
  for(const s of lay.spots||[]){
    const sp=addSpot(s.pool,{id:s.id,room:s.room,x:s.pos[0],y:s.pos[1]||0,z:s.pos[2],rot:s.rot||0,anim:s.anim||'idle',sit:/^sit/.test(s.anim||'')});
    if(s.rock){addInst('hell/props/cauldron_rock',sp.x,0,sp.z,sp.rot);block('hell/props/cauldron_rock',sp.x,sp.z,sp.rot,1,.1)}
  }
  for(const c of lay.cages||[]){
    const o=placeItem('hell/props/cage_hanging',c.pos,c.rot||0);if(!o)continue;
    // The plate ships parented to the door, so it swings sideways whenever the door opens; hang it on the cage above the doorway instead.
    const plate=o.getObjectByName('SIGN_ratelimit');
    // Swung round the cage axis to face the iso camera, because the doors face the walkway, away from the camera.
    if(plate){o.updateMatrixWorld(true);const piv=new THREE.Object3D();o.add(piv);piv.attach(plate);plate.position.y+=.3;plate.position.z+=.02;piv.rotation.y=ISO_YAW-(c.rot||0)}
    setSign(o,signTex(['RATE LIMIT']));
    // Chain from the cage roof up to the gallows hook (~4.5 m); the lower links hide inside the roof ring when the cage rises.
    addInst('hell/env/chain_1m',c.pos[0],2.75,c.pos[2]);addInst('hell/env/chain_1m',c.pos[0],3.75,c.pos[2],0,[1,.8,1]);
    const spot=addSpot('cage',{id:c.id,pool:'cage',x:c.pos[0],y:.05,z:c.pos[2],rot:c.rot||0,anim:'wait',wp:c.wp,cage:o});
    const door=o.getObjectByName('door');
    HELL.cages.push({o,door,door0:door?door.rotation.y:0,spot,y0:c.pos[1]||0});
  }
  for(const c of lay.cauldrons)placeItem('hell/props/cauldron_copper',c.pos,0);
  if(lay.altar){HELL.altar=placeItem('hell/props/altar_summon',lay.altar.pos,0)}
  flushInstanced();
  addZonePills(lay,(el,room)=>{
    el.classList.add('room3d');el.style.setProperty('--acc',ROOM_ACCENT[room]);HELL.roomPills[room]=el;
  });
  for(const L of (lay.lights||[]).slice().sort((a,b)=>(a.prio??2)-(b.prio??2))){
    const pl=new THREE.PointLight(L.color,L.intensity,L.distance,1.6);
    pl.position.set(L.pos[0],L.pos[1],L.pos[2]);pl.visible=false;office.world.add(pl);pointLights.push(pl);
  }
  buildNav(lay);
  for(const list of Object.values(SP))for(const s of list)s.wp=nearestWp(lay,s.x,s.z);
  if(lay.altar)lay.altar.wp=nearestWp(lay,lay.altar.pos[0],lay.altar.pos[2]);
  buildWaypoints(lay);
  return lay;
}
// Hell: every lead is Yama (bigger, crowned, robed); everyone else is a worn-out damned office worker, not a demon.
const HELL_TOPS=['#D9D4C5','#CFC8B4','#C4C9C9','#D6CDB8','#BFC4B0'], HELL_SKINS=['#C9B8A6','#BFAE9C','#B8A493','#CBB9A2','#A89482'];
function hellLook(p,h){
  if(p.kind==='lead')return{colors:{C_top:'#7A1010',C_bottom:'#1A0D0D',C_skin:'#4F6B4A',C_hair:'#120C0C',C_eye:'#FFCF6A',C_accent:'#D4A437',C_shoe:'#1A0D0D'},
    acc:['h:yama_crown','h:yama_robe','h:yama_face'],scale:1.22,hunch:0,droop:0};
  return{colors:{C_top:HELL_TOPS[h%HELL_TOPS.length],C_bottom:'#2B2D33',C_skin:HELL_SKINS[(h>>3)%HELL_SKINS.length],C_hair:HAIRS[(h>>6)%HAIRS.length],C_accent:'#8E1B1B',C_eye:'#1A1418',C_shoe:'#1B1B1E'},
    acc:['h:eyebags','h:hair_messy_'+'abc'[(h>>9)%3],'h:tie_loose','h:badge_damned',...((h>>11)%2?['h:shirt_torn']:[])],scale:1,hunch:.08,droop:.08};
}
// Hell: the zone follows the real status (docs/hell-mode.md §4); nothing here invents a state.
const isDispatching=p=>p.kind==='lead'&&p.status==='working'&&/^กำลังแจกงาน/.test(p.doing?.text||'');
const LEAD_RANK={working:0,waiting:1,blocked:2,stale:3};
const leadRank=p=>LEAD_RANK[p.status]??4;
// One Yama per room holds its throne: the room's lead who needs attention most, kept until someone outranks them.
const roomOf=p=>Math.min(p.room||0,(office.layout?.n||1)-1);
function throneHolders(people){
  const out=new Set();
  for(let r=0;r<(office.layout?.n||1);r++){
    const leads=people.filter(p=>p.kind==='lead'&&roomOf(p)===r);if(!leads.length)continue;
    const best=leads.reduce((a,b)=>leadRank(b)<leadRank(a)||(leadRank(b)===leadRank(a)&&(b.lastActivity||0)>(a.lastActivity||0))?b:a);
    const cur=leads.find(p=>/^throne/.test(hellOf.get(p.id)?.pool||''));
    out.add(cur&&leadRank(cur)<=leadRank(best)?cur.id:best.id);
  }
  return out;
}
// Work stays in the team's own room; idle souls rest in their room first, then join the shared cauldrons and the wing.
// hell spots by pool: throne, lead2, desk, judge, queue, cage, soak, rock, extra
function hellPools(p,thrones){
  const R=pool=>poolKey(pool,roomOf(p));
  if(thrones.has(p.id))return[R('throne')];
  if(p.kind==='lead')return AT_DESK.has(p.status)?[R('lead2'),R('desk'),R('extra'),'extra']:[R('rest'),'soak','rock',R('extra'),'extra'];
  if(p.status==='blocked'&&p.label==='LIMIT')return['cage',R('desk'),R('extra'),'extra'];
  if(p.status==='waiting')return[R('queue'),R('extra'),'extra'];
  if(AT_DESK.has(p.status)){const r=roleOf(p);return r==='qa'||r==='research'?[R('judge'),R('desk'),R('extra'),'extra']:[R('desk'),R('judge'),R('extra'),'extra']}
  return[R('rest'),'soak','rock',R('extra'),'extra'];
}
function assignHell(people){
  const ids=new Set(people.map(p=>p.id));
  for(const id of [...hellOf.keys()])if(!ids.has(id))hellOf.delete(id);
  const thrones=throneHolders(people);
  const used=new Set(), want=new Map(people.map(p=>[p.id,hellPools(p,thrones)])), todo=[];
  // Keep whoever is already in their first-choice pool; everyone else picks again in preference order.
  for(const p of people){const c=hellOf.get(p.id);
    if(c&&c.pool===want.get(p.id)[0]&&SP[c.pool]?.[c.i])used.add(c.pool+':'+c.i);else todo.push(p)}
  // The throne holder picks first, so a demoted Yama never keeps the seat ahead of the new one.
  todo.sort((a,b)=>thrones.has(b.id)-thrones.has(a.id));
  for(const p of todo){
    const c=hellOf.get(p.id);let got=null;
    for(const pool of want.get(p.id)){
      const list=SP[pool]||[];if(!list.length)continue;
      if(c&&c.pool===pool&&!used.has(pool+':'+c.i)){got=c;break}
      const s=/^(desk|extra)/.test(pool)?hash(p.id)%list.length:0;
      for(let k=0;k<list.length;k++){const i=(s+k)%list.length;if(!used.has(pool+':'+i)){got={pool,i};break}}
      if(got)break;
    }
    if(got){used.add(got.pool+':'+got.i);hellOf.set(p.id,got)}else hellOf.delete(p.id);
  }
  const out=new Map();
  for(const p of people){
    const a=hellOf.get(p.id);if(!a)continue;const spot=SP[a.pool][a.i];
    let anim=spot.sit?(p.status==='working'?'sit_type':'sit_idle'):spot.anim||'idle';
    if(spot.pool==='throne'&&isDispatching(p))anim='talk';
    out.set(p.id,{spot,key:a.pool+':'+a.i,anim});
  }
  return out;
}
// Yama stands up in front of the throne to hand out work; every other spot is where the person stands or sits.
function spotPos(spot,anim){
  if(spot.pool==='throne'&&!/^sit/.test(anim)){const [x,z]=toWorld(spot.x,spot.z,spot.rot,0,.55);return[x,spot.y||0,z]}
  return[spot.x,spot.y||0,spot.z];
}

function onSync(state,people){
  HELL.dispatching=people.some(isDispatching);
  HELL.dispatchRooms=new Set(people.filter(isDispatching).map(roomOf));
  fillRoomPills(HELL.roomPills,state);
  HELL.heat=people.some(p=>p.status==='working')?1:.4;
  const qs=(state.quests||[]).filter(q=>!q.archived&&!q.oldRound);
  drawBacklog([qs.filter(q=>q.status==='working').length,qs.filter(q=>q.status==='queued').length,qs.filter(q=>q.label==='LIMIT').length]);
}

function hellTick(t,dt){
  const s=t/1000;lavaU.uTime.value=s;
  for(const f of HELL.flames){const k=1+Math.sin(s*13+f.ph)*.08+Math.sin(s*7.3+f.ph*2)*.06;f.sp.scale.set(.35*f.s*k,.6*f.s*(2-k),1)}
  // Furnace cores and torch cups beat faster and brighter while anyone is working.
  const beat=HELL.heat*(.75+.25*Math.sin(s*(HELL.heat>.5?4:1.5)));
  emberMat.color.copy(EMBER).multiplyScalar(.6+1.4*beat);
  runeMat.opacity=HELL.dispatching||t<HELL.runeFlash?.85+.15*Math.sin(s*9):.3+.08*Math.sin(s*1.2);
  for(const tr of HELL.tridents){const ty=tr.userData.y0+(HELL.dispatchRooms.has(tr.userData.room)?.35+.05*Math.sin(s*6):0);tr.position.y+=(ty-tr.position.y)*Math.min(1,dt*5)}
  for(const c of HELL.cages){
    let inside=false;for(const ch of chars.values())if(ch.spot===c.spot&&!ch.path.length){inside=true;break}
    // An empty cage hangs raised with its door open; it drops onto its prisoner and shuts.
    const ty=c.y0+(inside?0:.45);c.o.position.y+=(ty-c.o.position.y)*Math.min(1,dt*3);
    if(c.door){const dr=c.door0+(inside?0:-1.35);c.door.rotation.y+=(dr-c.door.rotation.y)*Math.min(1,dt*4)}
  }
  for(let i=HELL.souls.length-1;i>=0;i--){const so=HELL.souls[i],k=(t-so.t0)/1500;
    if(k>=1){office.world.remove(so.sp);so.sp.material.dispose();HELL.souls.splice(i,1);continue}
    so.sp.position.y=so.y0+k*1.8;so.sp.material.opacity=1-k*k}
  need();
}
function quality(q){
  // Lava and fire carry the room: dim red ambient, a warm key from the front-right, bloom low enough to catch the glow.
  // Warm and readable, not murky: the stone should read as lit pinkish-brown with the lava doing the accents.
  renderer.toneMappingExposure=q.exp+.2;
  hemi.color.set('#ffc2a0');hemi.groundColor.set('#6a2c1c');hemi.intensity=q.hemi*1.2;
  warmFill.color.set('#ffb27a');warmFill.intensity=q.fill*1.15;warmFill.position.copy(target).add(new THREE.Vector3(8,14,10));
  moon.color.set('#ff7a4a');moon.intensity=.8;
  for(const [n,k] of Object.entries(HELL_LIFT)){const m=shared.get(n);if(m)m.color.set(m.map?'#ffffff':m.userData.def.color).multiplyScalar(k)}
  // Every extra team room brings its own lamps; keep the lit count growing with the rooms so no room sits dark.
  if(office.layout?.n)pointLights.forEach((pl,i)=>{pl.visible=i<(q.lights?Math.min(18,q.lights+2*(office.layout.n-1)):0)});
  bloomPass.threshold=.82;bloomPass.strength=.5;bloomPass.radius=.5;
  vignettePass.enabled=false;
}

/** @type {import('./core.js').Theme} */
export const hell={
  id:'hell', label:'นรก', background:0x120606,
  build:buildHell, assign:assignHell, look:p=>hellLook(p,hash(p.id)), spotPos,
  tick:hellTick, quality, onSync,
  roomCount:state=>Math.min(MAX_HELL_ROOMS,roomSlots(state)),
  roomBounds(slot){
    const r=office.layout?.rooms?.[slot];
    if(r)return boxFitPoints(r.x0,r.x1,0,3.85,r.z0,r.z1);
  },
  adoptMaterial(name,mesh){
    if(HELL_SPECIAL[name])return HELL_SPECIAL[name]();
    if(name.startsWith('SIGN_')){mesh.userData.sign=name;return signBlank}
  },
  summon(){
    // Summoned: the altar flares and the newcomer walks out of it to their spot.
    const altar=office.layout.altar;
    if(!HELL.altar||!altar)return;
    const ap=HELL.altar.position;
    HELL.runeFlash=performance.now()+1200;
    return{pos:[ap.x,.2,ap.z],wp:altar.wp};
  },
  pose(ch,p,spot){
    if(p.kind!=='lead'){const caged=spot.pool==='cage';ch.hunch=caged?.12:ch.baseHunch;ch.droop=caged?.25:ch.baseDroop}
  },
  spotHeight:spot=>spot?.cage?spot.cage.position.y+.05:undefined,
  onCelebrate:spawnSoul,
  resetAssignments(){hellOf.clear()},
  teardown(){
    HELL.flames.length=HELL.cages.length=HELL.souls.length=0;
    HELL.tridents.length=HELL.roomPills.length=0;
    HELL.dispatchRooms.clear();HELL.altar=HELL.backlog=null;
  },
};
