import * as THREE from 'three';
import {
  addInst, addSpot, addZonePills, adopt, block, boxFitPoints, buildInto, buildNav,
  buildWaypoints, fillRoomPills, flushInstanced, glb, nearestWp, need, office, poolKey,
  roomSlots, sharedMat, single, toWorld,
} from './core.js';

const {DESKS,SP,T,OBST,chars,deskById,pointLights,target,camDir,hemi,warmFill,moon,bloomPass,vignettePass}=office;
const MAX_MODERN_ROOMS=8;
const ROOM_W=9, ROOM_D=8, ATRIUM_W=10;
const ATRIUM_LEFT=2*ROOM_W, ATRIUM_RIGHT=ATRIUM_LEFT+ATRIUM_W;
const W=ATRIUM_RIGHT+2*ROOM_W, D=26, CENTER=W/2;
const UPPER_Y=1.8, LANDING_Z=10, LOWER_Z=12, STAIR_D=5;
const STAIR_END=LANDING_Z+STAIR_D, STAIR_X=[19.25,26.75];
const WALL_H=2.1, ENTRY_Z=25.6;
const ENTRY_OFFSETS=[0,-.66,.66,-1.32,1.32,-1.98,1.98];
// A corner view shows the back and side walls and the depth of the mezzanine, the way the single office read.
const CAM_YAW=Math.PI/4, CAM_POLAR=Math.acos(1/Math.sqrt(3));
const ACCENTS=['#B9CDE3','#E8C2A4','#C9CFAB','#E1B6C9','#D9CEA3','#D6B8D6','#DFAB96','#B8C5DB'];

const GLASS='env/wall_glass_1m', RAIL='env/railing_glass_1m', WALL='env/wall_solid_1m';
const STAIR='env/stairs_wood', WOOD='studio/floor_wood_1x1';
const EXEC='furniture/desk_exec', POD='studio/desk_pod', CHAIR='furniture/chair_office';
const MONITOR='furniture/monitor_27', KEYBOARD='furniture/keyboard', MUG='furniture/mug';
const PLANT='furniture/plant_floor_large', ARMCHAIR='studio/armchair', LOUNGE='furniture/lounge_chair';
const TABLE='furniture/meeting_table_8', COFFEE='furniture/coffee_table', COUNTER='furniture/coffee_counter';
const SOFA='furniture/sofa_3', RACK='furniture/server_rack';
const CHARCOAL='studio/wall_charcoal_1m', SLATS='studio/wall_slat_1m', WINDOW='studio/wall_window_tall_1m';
const LOGO='studio/wall_logo_panel', CITY='studio/city_night';
const SCONCE='studio/wall_sconce', PENDANT='studio/pendant_ring', GLOBE='studio/globe_lamp';
const DESK_LAMP='furniture/desk_lamp', FLOOR_LAMP='furniture/floor_lamp';
const RUG='studio/rug_large', ROUND_RUG='studio/rug_round', BOARD='studio/glass_board';
const LOW_SHELF='studio/bookshelf_low', TALL_SHELF='studio/bookshelf_tall';
const HANGING='studio/plant_hanging', TALL_PLANT='studio/plant_tall';
const CEILING_LED='env/ceiling_led_strip', EDGE_LED='studio/led_strip_1m', RACK_LED='modern/rack-indicator';

const rooms=[], pills=[], commonLights=[], reveals=new Set(), assignments=new Map(), arrivals=new Map();
const HONEY=new THREE.Color().setRGB(1.95,2.3,3.3);
const SURFACE_TINT=[
  ['M_walnut',HONEY],
  ['M_floor_plank',HONEY],
  ['M_wall_charcoal',new THREE.Color().setRGB(.22,.3,.75)],
];
const LIGHT_CAP={0:0,4:12,8:14,12:16};
let lightBudget=0;
const roomOf=p=>Math.min(p.room??0,MAX_MODERN_ROOMS-1);
const isDispatching=p=>p.kind==='lead'&&p.status==='working'&&/^กำลังแจกงาน/.test(p.doing?.text||'');

function box(parent,material,x,y,z,w,h,d){
  const mesh=new THREE.Mesh(new THREE.BoxGeometry(w,h,d),material);
  mesh.position.set(x,y,z);
  mesh.receiveShadow=true;
  parent.add(mesh);
  return mesh;
}

function led(parent,x,y,z,w,h,d,material=sharedMat('M_led_warm')){
  return box(parent,material,x,y,z,w,h,d);
}

// Continuous barriers keep the 2D grid from crossing the raised platform except at the stairs.
function barrier(x0,x1,z0,z1){
  OBST.push({x:0,z:0,rot:0,x0,x1,z0,z1});
}

function solid(model,x,y,z,rot=0,scale=1,pad=.16,place=addInst){
  place(model,x,y,z,rot,scale);
  block(model,x,z,rot,scale,pad);
}

// The single office's floor was boards of alternating tones. Boards follow world position, so they run across the 1 m tiles
// and the tile seams vanish; they lie along X, where the floor tiles turn the walnut grain.
const PLANK_W=.2, PLANK_L=1.4;
function plankFloor(){
  office.MATS.M_floor_plank??={...office.MATS.M_walnut};
  const material=sharedMat('M_floor_plank');
  if(material.onBeforeCompile.planks)return material;
  const compile=shader=>{
    const decl='varying vec2 vPlank;';
    shader.vertexShader=shader.vertexShader
      .replace('#include <common>',`#include <common>
${decl}`)
      .replace('#include <project_vertex>',`#include <project_vertex>
  vec4 plankWorld=vec4(transformed,1.);
  #ifdef USE_INSTANCING
  plankWorld=instanceMatrix*plankWorld;
  #endif
  vPlank=(modelMatrix*plankWorld).xz;`);
    shader.fragmentShader=shader.fragmentShader
      .replace('#include <common>',`#include <common>
${decl}
float plankHash(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}`)
      .replace('#include <map_fragment>',`#include <map_fragment>
  {
    float across=vPlank.y/${PLANK_W.toFixed(2)}, row=floor(across);
    float along=vPlank.x/${PLANK_L.toFixed(2)}+plankHash(vec2(row,7.)), shade=plankHash(vec2(row,floor(along)));
    vec2 edge=vec2(fract(across),fract(along)), px=fwidth(vec2(across,along))*1.3;
    float seam=min(min(smoothstep(0.,px.x,edge.x),smoothstep(0.,px.x,1.-edge.x)),min(smoothstep(0.,px.y,edge.y),smoothstep(0.,px.y,1.-edge.y)));
    // Seams thinner than a few pixels only shimmer, so they fade out in the overview.
    seam=mix(1.,seam,1.-smoothstep(.12,.3,px.x));
    diffuseColor.rgb*=mix(vec3(.72,.66,.62),vec3(1.16,1.14,1.08),shade)*mix(.62,1.,seam);
  }`);
  };
  compile.planks=true;
  material.onBeforeCompile=compile;
  material.customProgramCacheKey=()=>'modern-floor-plank';
  return material;
}

function addRoomShell(slot){
  const world=office.world, y=slot<4?0:UPPER_Y, z=slot<4?LOWER_Z:0;
  const x=[ROOM_W,ATRIUM_RIGHT,0,ATRIUM_RIGHT+ROOM_W][slot%4], cx=x+ROOM_W/2;
  const room=rooms[slot]={slot,x,y,z,mirror:slot%2!==0};
  const panels=[CHARCOAL,SLATS,WINDOW,WINDOW,SLATS,CHARCOAL,SLATS,CHARCOAL,SLATS];
  panels.forEach((model,i)=>addInst(model,x+(room.mirror?ROOM_W-i-.5:i+.5),y,z+.09,0,[1,WALL_H/3.1,1]));
  block(WALL,cx,z+.09,0,[ROOM_W,1,1],.18);
  box(world,sharedMat('M_concrete_dark'),cx,y-.16,z+ROOM_D-.06,ROOM_W,.28,.12);
  // The dark overlay keeps vacant rooms subdued when nearby fixtures spill light across the floor.
  const shade=new THREE.MeshBasicMaterial({color:'#161216',transparent:true,opacity:.5,depthWrite:false,toneMapped:false});
  room.shade=box(world,shade,cx,y+.003,z+ROOM_D/2,ROOM_W-.04,.006,ROOM_D-.04);
}

function addBalconyEdge(x0,x1){
  const world=office.world, width=x1-x0, x=(x0+x1)/2;
  box(world,sharedMat('M_concrete_dark'),x,UPPER_Y-.15,LANDING_Z,width,.3,.18);
  addInst(CEILING_LED,x,UPPER_Y-.22,LANDING_Z+.11,0,[width,1,1],-Math.PI/2);
  const n=Math.ceil(width);
  for(let i=0;i<n;i++)addInst(RAIL,x0+(i+.5)*width/n,UPPER_Y,LANDING_Z,0,[width/n,1,1]);
  barrier(x0-.22,x1+.22,LANDING_Z-.33,LANDING_Z+.33);
}

// The corner view faces the left side, so it gets the full-height glass-and-slat facade the single office had; the near sides stay open.
function addLeftFacade(){
  const pattern=[SLATS,WINDOW,WINDOW,WINDOW,SLATS,CHARCOAL];
  const run=(z0,z1,y,h)=>{
    const n=Math.round(z1-z0), w=(z1-z0)/n;
    for(let i=0;i<n;i++)addInst(pattern[i%pattern.length],.075,y,z0+(i+.5)*w,Math.PI/2,[w,h/3.1,1]);
    addInst(CITY,-.3,y,(z0+z1)/2,Math.PI/2,[(z1-z0)/40,(h+.35)/18,1]);
  };
  run(.165,LANDING_Z,UPPER_Y,WALL_H);
  run(LANDING_Z,D,0,UPPER_Y+WALL_H);
  for(const z of [15.5,21.5])addInst(SCONCE,.225,2.35,z,Math.PI/2);
}

function buildShell(){
  const world=office.world, trim=sharedMat('M_concrete_dark');
  box(world,trim,CENTER,UPPER_Y/2-.3,LANDING_Z/2,W,UPPER_Y,LANDING_Z);
  for(let z=0;z<D;z++){
    const y=z<LANDING_Z?UPPER_Y:0;
    // A quarter turn lays the tile's grain along X, the board direction of the single office.
    for(let x=0;x<W;x++)addInst(WOOD,x+.5,y-.3,z+.5,Math.PI/2+(x+z)%2*Math.PI);
  }

  for(let slot=0;slot<MAX_MODERN_ROOMS;slot++)addRoomShell(slot);
  for(const [z,y] of [[.09,UPPER_Y],[LOWER_Z+.09,0]]){
    for(const x of [.09,ROOM_W,ATRIUM_LEFT,ATRIUM_RIGHT,ATRIUM_RIGHT+ROOM_W,W-.09]){
      if(x!==.09)addInst(CHARCOAL,x,y,z+3.6,Math.PI/2,[7.2,.88/3.1,1]);
      block(WALL,x,z+3.6,Math.PI/2,[7.2,.88/3.1,1],.17);
    }
  }
  addLeftFacade();
  addInst(CITY,CENTER,UPPER_Y,-.26,0,[W/40,.136,1]);
  for(const x of [ATRIUM_LEFT/2,(ATRIUM_RIGHT+W)/2]){
    addInst(CITY,x,0,LOWER_Z-.26,0,[ATRIUM_LEFT/40,WALL_H/18,1]);
  }

  let edge=.08;
  for(const x of STAIR_X){
    addBalconyEdge(edge,x-1);
    edge=x+1;
    // Treads rise toward -Z. The model's 4.447 m envelope includes its handrail.
    addInst(STAIR,x,0,LANDING_Z+STAIR_D/2,0,[1,UPPER_Y/3.4,1]);
    for(let step=0;step<18;step+=2){
      addInst(EDGE_LED,x,(step+1)*UPPER_Y/18-.019,STAIR_END-step*STAIR_D/18+.008,0,[1.5,.62,.52],-Math.PI/2);
    }
    for(const side of [-1,1]){
      barrier(x+side-.24,x+side+.24,LANDING_Z-.32,STAIR_END-.04);
    }
  }
  addBalconyEdge(edge,W-.08);

  for(const side of [-1,1]){
    const x=CENTER+side*2.55;
    box(world,trim,x,.86,ENTRY_Z,.48,1.72,.64);
    led(world,x,.88,ENTRY_Z+.325,.07,1.04,.025);
    barrier(x-.45,x+.45,ENTRY_Z-.53,ENTRY_Z+.53);
    box(world,trim,CENTER+side*12.75,.075,D-.18,20.5,.15,.3);
  }
}

function buildServer(){
  const panels=[SLATS,WINDOW,WINDOW,CHARCOAL,CHARCOAL,CHARCOAL,CHARCOAL,WINDOW,WINDOW,SLATS];
  panels.forEach((model,i)=>addInst(model,ATRIUM_LEFT+i+.5,UPPER_Y,.10,0,[1,WALL_H/3.1,1]));
  addInst(LOGO,CENTER,UPPER_Y+1.14,.205,0,[1,.46,1]);
  barrier(ATRIUM_LEFT,ATRIUM_RIGHT,0,.35);
  for(const x of [CENTER-1.15,CENTER,CENTER+1.15]){
    solid(RACK,x,UPPER_Y,1.25);
    // The native indicators are subpixel in the overview, so a wider strip keeps the racks readable.
    for(let slot=0;slot<9;slot++)addInst(RACK_LED,x+.128,UPPER_Y+.225+slot*.19,1.733);
  }
  for(const side of [-1,1]){
    const x=CENTER+side*3;
    // Keep the gallery clearance already reserved for the planters.
    block(PLANT,x,1.5,0,.9,.16);
    addInst(TALL_PLANT,x,UPPER_Y,1.5,0,.86);
    addInst(SCONCE,CENTER+side*2.03,UPPER_Y+1.96,.24);
  }
  commonLights.push(light(CENTER,UPPER_Y+2.35,2.05,'#FFBE76',15,8));
}

function spot(pool,x,y,z,rot=0,anim='idle',room,approach){
  const key=poolKey(pool,room);
  return addSpot(pool,{id:key+':'+(SP[key]?.length||0),room,x,y,z,rot,anim,approach});
}

function seat(pool,model,x,y,z,rot,room,place=addInst){
  solid(model,x,y,z,model===CHAIR?rot+Math.PI:rot,1,.1,place);
  return spot(pool,x,y,z,rot,'sit_idle',room,toWorld(x,z,rot,0,.65));
}

function glassWall(x,z,rot,width){
  const n=Math.ceil(width);
  for(let i=0;i<n;i++){
    const [px,pz]=toWorld(x,z,rot,((i+.5)/n-.5)*width,0);
    solid(GLASS,px,0,pz,rot,[width/n,2.32/3.1,1],.17);
  }
}

function light(x,y,z,color,intensity,range){
  const lamp=new THREE.PointLight(color,intensity,range,1.65);
  lamp.position.set(x,y,z);
  lamp.visible=false;
  office.world.add(lamp);
  pointLights.push(lamp);
  return lamp;
}

function buildAtrium(){
  const x=CENTER, z=18.25;
  // Entry from the forecourt leaves both stair approaches clear.
  glassWall(x,15.25,0,5);
  for(const side of [-1,1]){
    glassWall(x+side*2.5,z,Math.PI/2,6);
    glassWall(x+side*1.7,21.25,0,1.6);
  }
  solid(TABLE,x,0,z,Math.PI/2);
  for(const side of [-1,1]){
    for(const offset of [-1.05,0,1.05]){
      const cx=x+side*1.05, cz=z+offset;
      seat('meeting',CHAIR,cx,0,cz,-side*Math.PI/2).approach=[x+side*1.72,cz];
    }
    seat('meeting',CHAIR,x,0,z+side*1.98,side>0?Math.PI:0).approach=[x,z+side*2.55];
  }
  const steel=sharedMat('M_metal_black');
  box(office.world,steel,x,2.30,21.25,1.8,.05,.06);
  box(office.world,steel,x,2.31,z,5,.06,.07);
  addInst(PENDANT,x,2.28,z,0,[1.18,.82,1.18]);
  addInst(ROUND_RUG,x,.002,z,0,[1.8,.7,2.52]);
  addInst(BOARD,x,.51,15.34,0,[1.25,.89,1]);
  commonLights.push(light(x,2.02,z,'#FFC482',18,8.5));
}

function buildForecourt(){
  solid(COUNTER,10.1,0,23.4);
  for(const x of [13,15.75,18.5]){
    addInst(ROUND_RUG,x,.002,23.45,0,[1.26,.65,.98]);
    solid(COFFEE,x,0,23.45);
    addInst(MUG,x-.2,.4,23.45);
    for(const side of [-1,1]){
      const cx=x+side*1.04;
      seat('cafe',LOUNGE,cx,0,23.45,-side*Math.PI/2).approach=[cx,24.08];
    }
  }
  solid(SOFA,13,0,25.41,Math.PI,1,.08);
  solid(FLOOR_LAMP,11.5,0,22.76,0,.8,.045);
  commonLights.push(light(11.5,1.38,22.85,'#FFB463',17,9));
  for(const x of [29.25,31.85,34.45]){
    solid(SOFA,x,0,23.55);
    for(const offset of [-.65,0,.65]){
      spot('quota',x+offset,0,23.65,0,'sit_idle',undefined,[x+offset,24.3]);
    }
  }
  for(const x of [8.45,37.55])solid(PLANT,x,0,23.75);
  for(const z of [20.75,21.75,24.75]){
    for(let i=0;i<12;i++){
      for(const x of [9.25+i*.9,W-9.25-i*.9])spot('common',x,0,z,0,'wait');
    }
  }
}

function buildLibrary(){
  for(const x of [35.65,36.9])solid(TALL_SHELF,x,0,22.5,0,1,.04);
  solid(ARMCHAIR,36.32,0,25.29,Math.PI,.84,.09);
  solid(GLOBE,36.85,0,23,0,1,.09);
  commonLights.push(light(36.85,1.52,23.06,'#FFBE76',12,7.5));
}

function lampFixture(room,name,x,y,z,rot=0,scale=1){
  single(name,x,y,z,rot,scale).traverse(mesh=>{
    if(!mesh.isMesh)return;
    const matName=mesh.material?.name;
    if(matName==='M_led_warm'||matName==='M_led_edge')mesh.material=room.bulb;
  });
}

function workStation(room,pool,model,x,z,rot,placeLamp){
  const y=room.y, executive=pool==='lead', screens=[];
  const ownScreen=(name,mx,my,mz)=>{
    single(name,mx,my,mz,rot).traverse(mesh=>{
      if(!mesh.isMesh||mesh.material?.name!=='M_screen')return;
      const material=sharedMat('M_screen').clone();
      material.emissive.set('#0e1522');
      material.emissiveIntensity=.14;
      material.userData.litColor=new THREE.Color('#0e1522');
      material.userData.litIntensity=.14;
      mesh.material=material;
      screens.push(material);
    });
  };
  const at=(lx,lz)=>toWorld(x,z,rot,lx,lz);
  if(executive){
    addInst(model,x,y,z,rot);
    for(const offset of [-.36,.36]){
      const [mx,mz]=at(offset,-.18);
      ownScreen(MONITOR,mx,y+.76,mz);
    }
  }else ownScreen(model,x,y,z);
  block(model,x,z,rot,1,.13);
  const height=y+(executive?.76:.75);
  for(const [prop,lx,lz] of [[KEYBOARD,0,.16],[MUG,-.68,.19]]){
    const [px,pz]=at(lx,lz);
    addInst(prop,px,height,pz,rot);
  }
  if(executive){
    const [lx,lz]=at(.81,-.20);
    placeLamp(DESK_LAMP,lx,height,lz,rot-.4);
  }
  const [cx,cz]=at(0,executive?.72:.65);
  const s=seat(pool,CHAIR,cx,y,cz,rot+Math.PI,room.slot);
  const approach=at(0,executive?.72:1.18);
  if(executive)approach[0]+=room.mirror?1.15:-1.15;
  s.approach=approach;
  s.screens=screens;
  s.owner=null;
  DESKS.push(s);
  deskById.set(s.id,s);
  return s;
}

function furnishRoom(room,active){
  const world=office.world, {x,y,z,slot,mirror}=room;
  const localX=offset=>x+(mirror?ROOM_W-offset:offset);

  const border=sharedMat('M_led_warm').clone();
  for(const side of [-1,1]){
    led(world,x+ROOM_W/2,y+.018,z+ROOM_D/2+side*(ROOM_D/2-.12),ROOM_W-.24,.036,.04,border);
    led(world,x+ROOM_W/2+side*(ROOM_W/2-.12),y+.018,z+ROOM_D/2,.04,.036,ROOM_D-.24,border);
  }
  const accentColor=new THREE.Color(ACCENTS[slot]);
  const accent=sharedMat('M_led_warm').clone();
  accent.emissive.copy(accentColor);
  led(world,x+ROOM_W/2,y+WALL_H-.14,z+.191,2.55,.04,.055,accent);

  // Per-room bulb material lets vacant rooms switch fixture lamps off without affecting lit rooms or the atrium.
  const bulb=sharedMat('M_led_warm').clone();
  room.bulb=bulb;
  const placeLamp=(name,px,py,pz,rot=0,scale=1)=>lampFixture(room,name,px,py,pz,rot,scale);

  for(const offset of [1.5,6.5])placeLamp(SCONCE,localX(offset),y+1.72,z+.24);
  solid(LOW_SHELF,localX(4.85),y,z+.36,0,1,.08);
  addInst(HANGING,localX(.52),y+1.31,z+.37,mirror?-.45:.45,.66);
  addInst(RUG,localX(3.75),y+.002,z+4.22,0,[2.32,.65,1.55]);

  const desks=[];
  const lead=workStation(room,'lead',EXEC,localX(7.22),z+1.48,Math.PI,placeLamp);
  lead.talkX=localX(5.8);
  desks.push(lead);
  for(const offset of [1.35,3.75,6.15]){
    desks.push(workStation(room,'desk',POD,localX(offset),z+3.8,Math.PI,placeLamp));
    desks.push(workStation(room,'desk',POD,localX(offset),z+4.62,0,placeLamp));
  }
  solid(PLANT,localX(1.16),y,z+1.16,0,.78,.16);
  for(const offset of [1.15,2.30,3.45])seat('rest',ARMCHAIR,localX(offset),y,z+6.76,0,slot);
  solid(FLOOR_LAMP,localX(.48),y,z+7,0,.8,.035,placeLamp);

  for(let i=0;i<3;i++)spot('queue',localX(7.92),y,z+2.83+i*.86,Math.PI,'wait',slot);
  for(const offset of [4.8,5.8,6.8,7.8])spot('extra',localX(offset),y,z+7.32,0,'idle',slot);
  const lamps=[
    light(localX(6.5),y+1.91,z+.61,'#FFC482',21,9.8),
    light(localX(.48),y+1.34,z+7,'#FFB463',13,7.2),
  ].map(lamp=>({lamp,intensity:lamp.intensity}));

  const pillGroup=new THREE.Group();
  world.add(pillGroup);
  buildInto(pillGroup,()=>addZonePills({zones:[{room:slot,label:'',pos:[x+ROOM_W/2,y+WALL_H+.26,z+.24]}]},el=>{
    el.classList.add('room3d');
    el.style.setProperty('--acc',ACCENTS[slot]);
    pills[slot]=el;
  }));
  Object.assign(room,{border,accent,accentColor,bulb,desks,pillGroup,lamps,active});
  setRoomLit(room,active);
}

function floorAt(x,z){
  if(x>=0&&x<=W&&z>=0&&z<=LANDING_Z)return UPPER_Y;
  if(z<STAIR_END&&STAIR_X.some(cx=>Math.abs(x-cx)<=1)){
    return UPPER_Y*(STAIR_END-z)/STAIR_D;
  }
  return 0;
}

function refreshNavigation(layout){
  buildNav(layout);
  for(const list of Object.values(SP)){
    for(const s of list){
      const [x,z]=s.approach||[s.x,s.z];
      s.wp=nearestWp(layout,x,z);
    }
  }
  buildWaypoints(layout);
}

function updateFit(n){
  office.fitPts=[
    ...boxFitPoints(ATRIUM_LEFT,ATRIUM_RIGHT,-.32,UPPER_Y+2.15,0,D),
    ...boxFitPoints(8,38,-.32,1.1,20,D),
    ...rooms.slice(0,Math.max(2,n)).flatMap(roomFitPoints),
  ];
  office.wholePts=[
    ...boxFitPoints(ATRIUM_LEFT,ATRIUM_RIGHT,-.32,UPPER_Y+2.15,0,D),
    ...boxFitPoints(8,38,-.32,1.1,20,D),
    ...rooms.flatMap(roomFitPoints),
  ];
}

function roomFitPoints(r){
  return boxFitPoints(r.x,r.x+ROOM_W,r.y-.3,r.y+WALL_H+.5,r.z,r.z+ROOM_D);
}

async function build(n=1){
  const models=[
    GLASS,RAIL,WALL,STAIR,WOOD,EXEC,POD,CHAIR,MONITOR,KEYBOARD,MUG,PLANT,ARMCHAIR,
    LOUNGE,TABLE,COFFEE,COUNTER,SOFA,RACK,CHARCOAL,SLATS,WINDOW,LOGO,CITY,SCONCE,
    PENDANT,GLOBE,DESK_LAMP,FLOOR_LAMP,RUG,ROUND_RUG,BOARD,LOW_SHELF,TALL_SHELF,
    HANGING,TALL_PLANT,CEILING_LED,EDGE_LED,
  ];
  await Promise.all(models.map(async name=>{T[name]=adopt((await glb(name)).scene)}));
  T[WOOD].traverse(o=>{if(o.isMesh&&/^M_walnut/.test(o.material.name))o.material=plankFloor()});
  const rackGlow=sharedMat('M_status');
  rackGlow.emissiveIntensity=3.6;
  T[RACK_LED]=new THREE.Mesh(new THREE.BoxGeometry(.082,.022,.008),rackGlow);

  const zones=[
    {id:'meeting',label:'Meeting Room',icon:'users',pos:[CENTER,2.52,18.25]},
    {id:'server',label:'Server',icon:'server',pos:[CENTER,UPPER_Y+2.16,1.82]},
    {id:'lounge',label:'Lounge / Café',icon:'coffee',pos:[15.75,1.73,23.45]},
    {id:'library',label:'Library',icon:'book',pos:[36.2,2.57,22.47]},
    {id:'quota',label:'รอโควตา',icon:'check',pos:[31.85,1.67,23.55]},
  ];
  const layout={room:{width:W,depth:D,height:UPPER_Y+WALL_H+.5},n,zones};
  target.set(CENTER,1.35,D/2);
  camDir.setFromSphericalCoords(1,CAM_POLAR,CAM_YAW);
  office.baseAzimuth=CAM_YAW;
  office.basePolar=CAM_POLAR;
  for(const lamp of [warmFill,moon])lamp.target.position.copy(target);
  warmFill.position.copy(target).add(new THREE.Vector3(8,17,12));
  moon.position.copy(target).add(new THREE.Vector3(-12,18,12));
  const shadow=moon.shadow.camera;
  Object.assign(shadow,{left:-31,right:31,top:24,bottom:-24});
  shadow.updateProjectionMatrix();

  buildShell();
  buildServer();
  buildAtrium();
  buildForecourt();
  buildLibrary();
  addZonePills(layout);
  for(const room of rooms)furnishRoom(room,room.slot<n);
  flushInstanced(name=>name===CITY);
  refreshNavigation(layout);
  updateFit(n);
  return layout;
}

function grow(n){
  const layout=office.layout;
  if(n<=layout.n||n>MAX_MODERN_ROOMS)return false;
  layout.n=n;
  updateFit(n);
  return true;
}

function wantedPools(p,leads){
  const R=pool=>poolKey(pool,roomOf(p));
  if(leads.get(roomOf(p))===p.id)return [R('lead'),'common'];
  if(p.label==='LIMIT'||p.label==='RESUME?')return ['quota',R('extra'),'common'];
  if(p.status==='waiting')return [R('queue'),R('extra'),'common'];
  // Finished agents keep to their own room's armchairs; the shared atrium seats would fill with a big team's history.
  if(p.status==='idle'||p.status==='done')return [R('rest'),R('extra')];
  return [R('desk'),R('extra'),'common'];
}

function prepareArrivals(people,leads){
  arrivals.clear();
  const incoming=people.filter(p=>!chars.has(p.id));
  if(!incoming.length)return;
  incoming.sort((a,b)=>Number(leads.get(roomOf(b))===b.id)-Number(leads.get(roomOf(a))===a.id)||roomOf(a)-roomOf(b));
  // A single file suits one team. A surge uses more of the open entrance.
  const lanes=Math.min(ENTRY_OFFSETS.length,Math.ceil(incoming.length/6));
  const rows=Math.ceil(incoming.length/lanes);
  const spacing=Math.min(.62,3.55/Math.max(1,rows-1));
  for(const [i,p] of incoming.entries()){
    const x=CENTER+ENTRY_OFFSETS[i%lanes], z=21.9+Math.floor(i/lanes)*spacing;
    arrivals.set(p.id,{pos:[x,0,z],wp:nearestWp(office.layout,x,z)});
  }
}

function assign(people){
  const leads=new Map();
  for(const p of people){
    if(p.kind!=='lead')continue;
    const room=roomOf(p);
    if(!leads.has(room)||assignments.get(p.id)?.pool==='lead')leads.set(room,p.id);
  }
  prepareArrivals(people,leads);

  // Seats go to whoever needs attention first, so a full room shows the live work and drops the oldest finished agents.
  const urgency=p=>leads.get(roomOf(p))===p.id?0:p.status==='blocked'?1:p.status==='waiting'?2:p.status==='working'?3:4;
  const choices=people.map(p=>({p,pools:wantedPools(p,leads)}))
    .sort((a,b)=>urgency(a.p)-urgency(b.p)||(b.p.lastActivity||0)-(a.p.lastActivity||0));
  const next=new Map(), used=new Set();
  const claim=(p,s)=>{next.set(p.id,s);used.add(s)};
  // Reserve existing seats in each preference before filling its vacancies.
  for(let rank=0;rank<4;rank++){
    for(const {p,pools} of choices){
      if(next.has(p.id))continue;
      const prior=assignments.get(p.id), list=SP[pools[rank]];
      if(prior&&list?.includes(prior)&&!used.has(prior))claim(p,prior);
    }
    for(const {p,pools} of choices){
      if(next.has(p.id))continue;
      const s=SP[pools[rank]]?.find(candidate=>!used.has(candidate));
      if(s)claim(p,s);
    }
  }
  assignments.clear();
  const result=new Map();
  for(const p of people){
    const s=next.get(p.id);
    if(!s){const r=roomOf(p);office.unseated[r]=(office.unseated[r]||0)+1;continue}
    assignments.set(p.id,s);
    const anim=s.pool==='lead'&&isDispatching(p)?'talk':s.screens&&p.status==='working'?'sit_type':s.anim;
    result.set(p.id,{spot:s,key:s.id,anim});
  }
  return result;
}

// The floor outline flashes to announce a new room, then dims to a trace so eight lit rooms do not read as selection boxes.
const BORDER_PEAK=1.45, BORDER_REST=.22, ACCENT_LIT=1.5, SHADE_VACANT=.5, REVEAL_MS=1950;

function applyScreen(screen,level){
  if(level<=0){
    screen.emissive.set('#000000');
    screen.emissiveIntensity=0;
  }else{
    screen.emissive.copy(screen.userData.litColor);
    screen.emissiveIntensity=screen.userData.litIntensity*level;
  }
}

function setRoomLit(room,lit){
  const baseLed=sharedMat('M_led_warm').color;
  const bulbLit=sharedMat('M_led_warm').emissiveIntensity;
  room.border.emissiveIntensity=lit?BORDER_REST:0;
  room.border.color.copy(baseLed).multiplyScalar(lit?.49:.15);
  room.accent.emissiveIntensity=lit?ACCENT_LIT:0;
  room.accent.color.copy(room.accentColor).multiplyScalar(lit?1:.15);
  room.bulb.emissiveIntensity=lit?bulbLit:0;
  room.bulb.color.copy(baseLed).multiplyScalar(lit?1:.22);
  for(const {lamp,intensity} of room.lamps)lamp.intensity=lit?intensity:0;
  room.shade.material.opacity=lit?0:SHADE_VACANT;
  room.shade.visible=!lit;
  room.pillGroup.visible=lit;
  room.pillGroup.position.y=0;
  for(const desk of room.desks){
    for(const screen of desk.screens)applyScreen(screen,lit?1:0);
  }
}

function revealAt(room,elapsed){
  const {border,accent,accentColor,bulb,lamps,shade,desks,pillGroup}=room;
  const clamp=THREE.MathUtils.clamp;
  const easeOut=k=>1-(1-k)**3;
  const baseLed=sharedMat('M_led_warm').color;
  const bulbLit=sharedMat('M_led_warm').emissiveIntensity;

  const glow=clamp(elapsed/450,0,1);
  const settle=clamp((elapsed-1050)/850,0,1);
  border.emissiveIntensity=glow*(BORDER_PEAK+(BORDER_REST-BORDER_PEAK)*settle);
  border.color.copy(baseLed).multiplyScalar(.15+.85*glow*(1-.6*settle));
  accent.emissiveIntensity=glow*ACCENT_LIT;
  accent.color.copy(accentColor).multiplyScalar(.15+.85*glow);

  const rear=easeOut(clamp((elapsed-300)/700,0,1));
  const front=easeOut(clamp((elapsed-550)/700,0,1));
  lamps[0].lamp.intensity=lamps[0].intensity*rear;
  lamps[1].lamp.intensity=lamps[1].intensity*front;
  const lightLevel=(rear+front)/2;
  bulb.emissiveIntensity=bulbLit*lightLevel;
  bulb.color.copy(baseLed).multiplyScalar(.22+.78*lightLevel);
  const shadeOpacity=SHADE_VACANT*(1-lightLevel);
  shade.material.opacity=shadeOpacity;
  shade.visible=shadeOpacity>.005;

  desks.forEach((desk,i)=>{
    const level=clamp((elapsed-800-i*45)/220,0,1);
    for(const screen of desk.screens)applyScreen(screen,level);
  });

  const label=clamp((elapsed-1350)/350,0,1);
  pillGroup.visible=label>0;
  pillGroup.position.y=label===1?0:-.65*(1-label)**2+.22*Math.sin(Math.PI*label);
}

function startReveal(room,now=performance.now()){
  room.start=now;
  revealAt(room,0);
  reveals.add(room);
}

function tick(t){
  if(!reveals.size)return;
  for(const room of reveals){
    const elapsed=t-room.start;
    if(elapsed>=REVEAL_MS){
      setRoomLit(room,true);
      reveals.delete(room);
    }else revealAt(room,elapsed);
  }
  need();
}

function setLights(){
  const litRooms=rooms.filter(r=>r.active);
  const budget=Math.min(LIGHT_CAP[lightBudget],lightBudget+2*litRooms.length);
  // Reserve one lamp per active room before spending the rest on the lounge corners.
  const priority=[...commonLights,...litRooms.map(r=>r.lamps[0].lamp),...litRooms.map(r=>r.lamps[1].lamp)];
  const visible=new Set(priority.slice(0,budget));
  for(const lamp of pointLights)lamp.visible=visible.has(lamp);
}

function quality(q){
  // The lamps add accents, but the warm ambient is what keeps the walnut floor honey-coloured like the single office.
  hemi.color.set('#FFE9D4');
  hemi.groundColor.set('#7A5A40');
  hemi.intensity=q.hemi*.95;
  warmFill.color.set('#FFE6CF');
  warmFill.intensity=q.fill*.9;
  moon.color.set('#FFF4EA');
  moon.intensity=.9;
  // Matched against the baked office on screen: walnut reads honey only when lifted, and the warm lamps would turn charcoal brown.
  for(const [name,tint] of SURFACE_TINT){
    const material=sharedMat(name);
    material.color.set(q.maps?'#ffffff':material.userData.def.color).multiply(tint);
  }
  lightBudget=q.lights;
  setLights();
  bloomPass.threshold=.8;
  bloomPass.strength=.30;
  bloomPass.radius=.38;
  vignettePass.enabled=q.bloom;
}

function onSync(state){
  const active=new Set((state.rooms||[{}]).map((r,i)=>r.slot??i));
  const newlyLit=[];
  for(const room of rooms){
    const show=active.has(room.slot);
    if(room.active===show)continue;
    room.active=show;
    if(show)newlyLit.push(room);
    else{
      reveals.delete(room);
      setRoomLit(room,false);
    }
  }
  // Core supplies the status color; raise its luminance enough to reach bloom in the darker room, and keep vacant rooms dark.
  for(const desk of DESKS){
    const room=rooms[desk.room];
    for(const screen of desk.screens){
      const litIntensity=lightBudget&&screen.emissiveIntensity>.14
        ?(desk.owner?.status==='working'?1.85:2.35)
        :screen.emissiveIntensity;
      screen.userData.litColor=(screen.userData.litColor||new THREE.Color()).copy(screen.emissive);
      screen.userData.litIntensity=litIntensity;
      if(!room?.active){
        applyScreen(screen,0);
      }else if(!reveals.has(room)&&!newlyLit.includes(room)){
        screen.emissiveIntensity=litIntensity;
      }
    }
  }
  const now=performance.now();
  for(const room of reveals)revealAt(room,now-room.start);
  for(const room of newlyLit)startReveal(room,now);
  setLights();
  fillRoomPills(pills,state);
}

/** @type {import('./core.js').Theme} */
export const modern={
  id:'modern',label:'Modern',background:0x0b0d13,build,grow,assign,floorAt,tick,quality,onSync,
  roomCount:state=>Math.min(MAX_MODERN_ROOMS,roomSlots(state)),
  roomBounds(slot){
    const room=rooms[slot];
    if(room)return roomFitPoints(room);
  },
  summon:p=>arrivals.get(p.id),
  spotPos(s,anim){return [anim==='talk'?s.talkX:s.x,s.y,s.z]},
  resetAssignments(){assignments.clear();arrivals.clear()},
  teardown(){
    rooms.length=pills.length=commonLights.length=0;
    reveals.clear();
    lightBudget=0;
    const shadow=moon.shadow.camera;
    Object.assign(shadow,{left:-18,right:18,top:16,bottom:-16});
    shadow.updateProjectionMatrix();
  },
};
