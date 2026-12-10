/**
 * Shared runtime for themes. Builders populate `office.world` and return their
 * layout. Core owns placement, animation, rendering, and disposal of the world.
 *
 * @typedef {Object} Theme
 * @property {string} id
 * @property {string} label
 * @property {(n: number) => Promise<Layout>} build
 * @property {(people: Person[]) => Map<string, Assignment>} assign
 * @property {(p: Person) => CharacterLook} [look]
 * @property {(spot: Spot, anim: string) => [number, number, number]} [spotPos]
 * @property {(t: number, dt: number) => void} [tick] Frame time in ms, delta in seconds.
 * @property {(q: Quality) => void} [quality] Customize the common defaults or configure a baked scene.
 * @property {(state: DashboardState, people: Person[]) => void} [onSync]
 * @property {(state: DashboardState) => number} [roomCount] Omit for a single room. Usually `roomSlots(state)` capped to the plan.
 * @property {(slot: number) => FitPoint[] | undefined} [roomBounds] World-space points to frame a built room.
 * @property {(n: number) => boolean | Promise<boolean>} [grow] Called instead of a rebuild when the room count rises.
 *   Return true after adding the new rooms in place (people already seated stay put); false falls back to a rebuild.
 * @property {number} [background]
 * @property {(name: string, mesh: THREE.Mesh) => THREE.Material | undefined} [adoptMaterial]
 * @property {(p: Person) => {pos: [number, number, number], wp: string} | undefined} [summon]
 * @property {(ch: Character, p: Person, spot: Spot) => void} [pose]
 * @property {(spot: Spot) => number | undefined} [spotHeight]
 * @property {(x: number, z: number) => number} [floorAt] Floor height under a walker (mezzanines, stairs); 0 when omitted.
 * @property {(ch: Character) => void} [onCelebrate]
 * @property {() => void} [resetAssignments]
 * @property {() => void} [teardown] Release theme state after the shared world is disposed.
 *
 * @typedef {{room: {width: number, depth: number}, n?: number,
 *   waypoints?: Record<string, [number, number]>, edges?: [string, string][]}} Layout
 * @typedef {[number, number, number]} FitPoint
 * @typedef {{x: number, y?: number, z: number, rot: number, wp?: string}} Spot
 * @typedef {{spot: Spot, key: string, anim: string}} Assignment
 * @typedef {{colors: Record<string, string>, acc: string[], scale?: number,
 *   hunch?: number, droop?: number}} CharacterLook
 * @typedef {{id: string, kind: string, status: string}} Person
 * @typedef {{people?: Person[], rooms?: {name: string, slot?: number, path?: string}[]}} DashboardState
 * @typedef {(typeof QUALITY)[keyof typeof QUALITY]} Quality
 * @typedef {ReturnType<typeof makeChar>} Character
 *
 * dashboard.html's classic script supplies window.aoSelect(id) for picking
 * and window.aoRerender() on startup (called from main.js).
 */
import * as THREE from 'three';
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import {CSS2DRenderer,CSS2DObject} from 'three/addons/renderers/CSS2DRenderer.js';
import * as SkeletonUtils from 'three/addons/utils/SkeletonUtils.js';
import {EffectComposer} from 'three/addons/postprocessing/EffectComposer.js';
import {RenderPass} from 'three/addons/postprocessing/RenderPass.js';
import {UnrealBloomPass} from 'three/addons/postprocessing/UnrealBloomPass.js';
import {ShaderPass} from 'three/addons/postprocessing/ShaderPass.js';
import {VignetteShader} from 'three/addons/shaders/VignetteShader.js';
import {OutputPass} from 'three/addons/postprocessing/OutputPass.js';

const host=document.getElementById('scene3d'), app=document.getElementById('app');
const A='assets/';
const QUALITY={
  low:{maps:null,normal:false,shadow:0,ratio:1,fps:15,lights:0,bloom:false,city:false,hemi:2.25,fill:2.15,exp:1.48},
  medium:{maps:'512',normal:false,shadow:0,ratio:1,fps:24,lights:4,bloom:true,city:true,hemi:1.65,fill:1.55,exp:1.42},
  high:{maps:'1k',normal:true,shadow:1024,ratio:1.5,fps:30,lights:8,bloom:true,city:true,hemi:1.3,fill:1.2,exp:1.38},
  ultra:{maps:'1k',normal:true,shadow:2048,ratio:2,fps:60,lights:12,bloom:true,city:true,hemi:1.2,fill:1.1,exp:1.36},
};
const store=(k,v)=>{try{if(v===undefined)return localStorage.getItem(k);localStorage.setItem(k,v)}catch(e){return null}};
const hash=s=>{let h=2166136261;for(const c of String(s))h=Math.imul(h^c.charCodeAt(0),16777619);return h>>>0};
const STATUS_COL={working:'#34D399',waiting:'#FBBF24',blocked:'#F87171',stale:'#FB923C',done:'#6EE7B7',idle:'#93C5FD',queued:'#93C5FD'};
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const EMISSIVE_STRENGTH={M_led_edge:2.6,M_led_warm:2.1,M_glyph:1.55,M_glass_board:.22,M_city_window:.72,M_status:1.45};
const GLASS_OPACITY={M_glass:.14,M_glass_smoked:.32,M_glass_board:.28};
const WALK_SPEED=1.2; // matches base.glb walk reference_speed_mps
const ISO_YAW=Math.PI/4;
const ISO_POLAR=Math.acos(1/Math.sqrt(3));

function M4(x,y,z,rot=0,scale=1,rx=0){
  const q=new THREE.Quaternion().setFromEuler(new THREE.Euler(rx,rot,0,'YXZ'));
  const s=Array.isArray(scale)?new THREE.Vector3(scale[0],scale[1],scale[2]):new THREE.Vector3(scale,scale,scale);
  return new THREE.Matrix4().compose(new THREE.Vector3(x,y,z),q,s);
}
const toWorld=(bx,bz,rot,lx,lz)=>[bx+lx*Math.cos(rot)+lz*Math.sin(rot),bz-lx*Math.sin(rot)+lz*Math.cos(rot)];

/* ---------- materials: shared PBR + Night Studio emissives ---------- */
const shared=new Map(), texCache=new Map();
function sharedMat(name){
  if(shared.has(name))return shared.get(name);
  const d=office.MATS[name]||{color:'#8a8a8a',roughness:.8,metalness:0};
  const m=new THREE.MeshStandardMaterial({name,color:d.color,roughness:d.roughness,metalness:d.metalness});
  if(d.opacity!=null){m.transparent=true;m.opacity=GLASS_OPACITY[name]??d.opacity;m.depthWrite=false;m.side=THREE.DoubleSide}
  if(d.emissive&&name!=='M_screen'){m.emissive.set(d.emissive);m.emissiveIntensity=EMISSIVE_STRENGTH[name]??1}
  m.userData.def=d;shared.set(name,m);return m;
}
function tex(url,srgb,tile){
  const key=url+'|'+tile;
  if(!texCache.has(key)){
    const t=new THREE.TextureLoader().load(A+url,()=>need());
    t.wrapS=t.wrapT=THREE.RepeatWrapping;t.flipY=false;t.repeat.set(1/tile,1/tile);
    if(srgb)t.colorSpace=THREE.SRGBColorSpace;t.anisotropy=4;texCache.set(key,t);
  }
  return texCache.get(key);
}
function applyMaps(m,q){
  const d=m.userData.def;if(!d||!d.maps)return;
  const sz=q.maps, u=k=>d.maps[k].replace('_1k.','_'+sz+'.');
  if(sz){m.map=tex(u('albedo'),true,d.tile);m.roughnessMap=tex(u('rough'),false,d.tile);m.normalMap=q.normal?tex(u('normal'),false,d.tile):null;
    m.color.set('#ffffff');m.roughness=1}
  else{m.map=m.roughnessMap=m.normalMap=null;m.color.set(d.color);m.roughness=d.roughness}
  m.needsUpdate=true;
}
function adopt(root){
  root.traverse(o=>{if(!o.isMesh)return;
    const raw=o.material&&o.material.name||'';
    const name=raw.split('.',1)[0];
    if(/^[MHC]_/.test(name))o.material=sharedMat(name);
    else{const material=office.theme?.adoptMaterial?.(name,o);if(material)o.material=material}
    o.castShadow=!o.material.transparent&&!o.material.isShaderMaterial;o.receiveShadow=true;});
  return root;
}
function disposeMat(m,keep=[]){
  if(!m)return;
  for(const k of ['map','normalMap','roughnessMap','metalnessMap','emissiveMap','aoMap','alphaMap']){
    if(m[k]&&!keep.includes(m[k]))m[k].dispose();
  }
  m.dispose();
}
function disposeObject(root){
  if(!root)return;
  root.traverse(o=>{
    if(!o.isMesh)return;
    o.geometry?.dispose();
    const mats=Array.isArray(o.material)?o.material:[o.material];
    for(const m of mats)disposeMat(m);
  });
}

/* ---------- soft circular contact shadow for characters in baked mode ---------- */
const blobGeo=new THREE.PlaneGeometry(.95,.95);
const blobMat=(()=>{
  const c=document.createElement('canvas');c.width=c.height=64;
  const ctx=c.getContext('2d'), g=ctx.createRadialGradient(32,32,2,32,32,30);
  g.addColorStop(0,'rgba(10,6,4,0.95)');g.addColorStop(.55,'rgba(10,6,4,0.45)');g.addColorStop(1,'rgba(10,6,4,0)');
  ctx.fillStyle=g;ctx.fillRect(0,0,64,64);
  const t=new THREE.CanvasTexture(c);t.colorSpace=THREE.SRGBColorSpace;
  return new THREE.MeshBasicMaterial({map:t,transparent:true,opacity:.36,depthWrite:false});
})();

/* ---------- renderer, post-processing (bloom + vignette), camera, lights ---------- */
const renderer=new THREE.WebGLRenderer({antialias:true,powerPreference:'low-power'});
renderer.setClearColor(0x0b0d13,1);renderer.outputColorSpace=THREE.SRGBColorSpace;
renderer.toneMapping=THREE.ACESFilmicToneMapping;renderer.toneMappingExposure=1.36;
renderer.shadowMap.type=THREE.PCFSoftShadowMap;
const labels=new CSS2DRenderer();labels.domElement.className='labels3d';
const scene=new THREE.Scene();
scene.background=new THREE.Color(0x0b0d13);
const camera=new THREE.OrthographicCamera(-1,1,1,-1,.1,300);
const composer=new EffectComposer(renderer);
composer.addPass(new RenderPass(scene,camera));
const bloomPass=new UnrealBloomPass(new THREE.Vector2(1,1),.24,.35,1.08);
composer.addPass(bloomPass);
const vignettePass=new ShaderPass(VignetteShader);
vignettePass.uniforms.offset.value=.78;
vignettePass.uniforms.darkness.value=1; // three's VignetteShader blends toward (1-darkness): 1 fades to black, offset sets how far in
vignettePass.enabled=false;
composer.addPass(vignettePass);
composer.addPass(new OutputPass());

const target=new THREE.Vector3(10,1.35,6.8);
const camDir=new THREE.Vector3(1,1,1).normalize();
const hemi=new THREE.HemisphereLight(0xa3bce8,0x614632,1.25);
scene.add(hemi);
// Warm fill illuminates modular walnut floor in fallback mode and acts as character key light in baked mode
const warmFill=new THREE.DirectionalLight(0xffd6a6,1.15);
warmFill.position.set(18,22,18);warmFill.target.position.copy(target);
scene.add(warmFill,warmFill.target);
const moon=new THREE.DirectionalLight(0xa6c6ff,1.05);
moon.position.copy(target).add(new THREE.Vector3(-12,18,12));moon.target.position.copy(target);
const sc=moon.shadow.camera;sc.left=-18;sc.right=18;sc.top=16;sc.bottom=-16;sc.near=1;sc.far=90;moon.shadow.bias=-.0004;moon.shadow.normalBias=.025;
scene.add(moon,moon.target);
let controls;
const pointLights=[], cityMeshes=[];
let tween=null, framedRoom=null;

/** @returns {FitPoint[]} */
function boxFitPoints(x0,x1,y0,y1,z0,z1){
  const points=[];
  for(const x of [x0,x1])for(const z of [z0,z1])points.push([x,y0,z],[x,y1,z]);
  return points;
}

function measureFit(points,view,aspect,margin){
  view.updateMatrixWorld();
  const v=new THREE.Vector3();let x0=1e9,x1=-1e9,y0=1e9,y1=-1e9;
  for(const [x,y,z] of points){
    v.set(x,y,z).applyMatrix4(view.matrixWorldInverse);
    x0=Math.min(x0,v.x);x1=Math.max(x1,v.x);y0=Math.min(y0,v.y);y1=Math.max(y1,v.y);
  }
  return {x:(x0+x1)/2,y:(y0+y1)/2,half:Math.max(y1-y0,(x1-x0)/aspect)*margin/2};
}

function setFrame({x,y,half},aspect){
  camera.left=x-half*aspect;camera.right=x+half*aspect;
  camera.top=y+half;camera.bottom=y-half;
  camera.updateProjectionMatrix();need();
}

function flightFrame(flight,aspect){
  const view=camera.clone();
  view.position.copy(flight.to).add(flight.off);
  view.lookAt(flight.to);
  return measureFit(flight.points,view,aspect,flight.margin);
}

function fit(resetCam=false){
  const w=host.clientWidth, h=host.clientHeight;
  if(!w||!h||!office.fitPts.length)return;
  renderer.setSize(w,h,false);composer.setSize(w,h);bloomPass.setSize(w,h);labels.setSize(w,h);
  const aspect=w/h, t=controls?controls.target:target;
  if(resetCam){camera.position.copy(t).addScaledVector(camDir,80);camera.lookAt(t);controls?.update()}
  if(tween?.frame){
    tween.aspect=aspect;
    tween.frame.to=flightFrame(tween,aspect);
    return;
  }
  const roomPoints=framedRoom==null?null:office.theme?.roomBounds?.(framedRoom);
  if(roomPoints?.length){
    // A resize may change the fitted zoom, but it should leave a manual pan in place.
    const {half}=measureFit(roomPoints,camera,aspect,1.18);
    setFrame({x:(camera.left+camera.right)/2,y:(camera.top+camera.bottom)/2,half},aspect);
  }else setFrame(measureFit(office.fitPts,camera,aspect,office.useBaked?1.1:1.02),aspect);
  allowZoomOutTo(office.wholePts,aspect);
}

// The default view frames only the busy rooms; zooming out should still reach the whole building.
function allowZoomOutTo(points,aspect){
  if(!controls)return;
  const half=(camera.top-camera.bottom)/2;
  const whole=points?.length?measureFit(points,camera,aspect,1.05).half:0;
  controls.minZoom=Math.min(.75,whole?half/whole:.75);
}

/* ---------- asset loading & instancing ---------- */
const loader=new GLTFLoader();
const glb=f=>loader.loadAsync(A+f+'.glb');
const ACC=['lanyard','headset','visor','glasses','glasses_round','clipboard','book','laptop'];
const T={}, ACCT={}, ACCSOCK={};

const placed=new Map();
// Builders add to the world unless a theme is building one room into its own group (so that room can be animated in).
let into=null;
const parent=()=>into||office.world;
function buildInto(group,fn){const prev=into;into=group;try{return fn()}finally{into=prev}}
const addInst=(name,x,y,z,rot=0,scale=1,rx=0)=>{if(!placed.has(name))placed.set(name,[]);placed.get(name).push(M4(x,y,z,rot,scale,rx))};
function flushInstanced(isBackdrop=()=>false){
  for(const [name,ms] of placed){
    const tpl=T[name];if(!tpl||!ms.length)continue;
    tpl.updateMatrixWorld(true);
    const isCity=isBackdrop(name);
    tpl.traverse(o=>{if(!o.isMesh)return;
      const im=new THREE.InstancedMesh(o.geometry,o.material,ms.length);
      ms.forEach((M,i)=>im.setMatrixAt(i,new THREE.Matrix4().multiplyMatrices(M,o.matrixWorld)));
      im.castShadow=!isCity&&!o.material.transparent;im.receiveShadow=!isCity;im.computeBoundingSphere();
      if(isCity)cityMeshes.push(im);
      parent().add(im)});
  }
  placed.clear();
}
function single(name,x,y,z,rot=0,scale=1,rx=0){
  const o=T[name].clone(true);o.position.set(x,y,z);o.rotation.set(rx,rot,0,"YXZ");
  if(Array.isArray(scale))o.scale.set(scale[0],scale[1],scale[2]);else o.scale.setScalar(scale);
  parent().add(o);return o;
}

/* ---------- zone pills ---------- */
const ZONE_ICONS={
  users:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>',
  coffee:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17 8h1a4 4 0 0 1 0 8h-1"/><path d="M3 8h14v9a4 4 0 0 1-4 4H7a4 4 0 0 1-4-4V8z"/></svg>',
  server:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="3" width="20" height="7" rx="2"/><rect x="2" y="14" width="20" height="7" rx="2"/></svg>',
  check:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="3"/><path d="M8.5 12.5l2.5 2.5 4.5-5"/></svg>',
  book:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/></svg>',
};

const roomPills=new Map();
function addZonePills(layout,styleRoom){
  for(const z of layout.zones||[]){
    const room=z.room, el=document.createElement(room==null?'div':'button');el.className='zone3d';
    if(room!=null){
      styleRoom?.(el,room);
      el.type='button';el.disabled=true;el.setAttribute('aria-pressed','false');
      roomPills.set(room,el);
      for(const type of ['pointerdown','pointerup'])el.addEventListener(type,e=>e.stopPropagation());
      el.addEventListener('click',()=>window.aoSelectRoom?.(room));
    }
    el.innerHTML=`${ZONE_ICONS[z.icon]||''}<span>${esc(z.label)}</span>${z.id==='server'?'<span class="zd"></span>':''}`;
    const obj=new CSS2DObject(el);obj.position.set(z.pos[0],z.pos[1],z.pos[2]);parent().add(obj);
  }
}

// Room pills name the team in each slot and count who is working, waiting on you or stuck; empty slots stay hidden.
function fillRoomPills(pills,state){
  const bySlot=[];
  (state.rooms||[{name:state.project?.name||''}]).forEach((r,i)=>{bySlot[r.slot??i]=r});
  pills.forEach((el,i)=>{
    const r=bySlot[i], s=r?.stats;
    const dots=s?[['working',s.working],['waiting',s.waiting],['blocked',s.blocked]].filter(([,n])=>n)
      .map(([k,n])=>`<i class="sd" style="--c:${STATUS_COL[k]}">${esc(n)}</i>`).join(''):'';
    // Agents with no seat are left out of the scene; the pill keeps them counted.
    const more=office.unseated?.[i];
    const html=r?`<span>${esc(r.name)}</span>${dots}${more?`<i class="sd more" title="ไม่ได้แสดงในฉาก ${esc(more)} ตัว">+${esc(more)}</i>`:''}`:'';
    if(el.dataset.h!==html){el.dataset.h=html;el.innerHTML=html}
    el.disabled=!r;
    el.style.visibility=r?'':'hidden';
  });
}

/* ---------- building & waypoint graph from layout.json ---------- */
const DESKS=[], SP={}, wpAdj=new Map(), deskById=new Map();
function buildWaypoints(layout){
  // A room added in place re-grids the floor; drop the old graph so no path runs through the new furniture.
  wpAdj.clear();
  for(const k of Object.keys(layout.waypoints||{}))wpAdj.set(k,[]);
  for(const [a,b] of layout.edges||[]){
    const pa=layout.waypoints[a], pb=layout.waypoints[b];if(!pa||!pb)continue;
    const d=Math.hypot(pa[0]-pb[0],pa[1]-pb[1]);
    wpAdj.get(a).push([b,d]);wpAdj.get(b).push([a,d]);
  }
}
function findPath(fromWp,toWp){
  const wps=office.layout.waypoints||{};
  if(!fromWp||!toWp||fromWp===toWp||!wps[fromWp]||!wps[toWp])return wps[toWp]?[wps[toWp]]:[];
  const dist=new Map([[fromWp,0]]), prev=new Map(), open=new Set([fromWp]);
  while(open.size){
    let u=null, best=Infinity;
    for(const k of open){const d=dist.get(k);if(d<best){best=d;u=k}}
    open.delete(u);if(u===toWp)break;
    for(const [v,w] of wpAdj.get(u)||[]){
      const nd=best+w;
      if(nd<(dist.get(v)??Infinity)){dist.set(v,nd);prev.set(v,u);open.add(v)}
    }
  }
  const chain=[];let cur=toWp;
  while(cur){chain.push(wps[cur]);if(cur===fromWp)break;cur=prev.get(cur)}
  chain.reverse();
  return NAV?smoothPath(chain):chain;
}

// Walking paths come from where the furniture is: every floor-standing item blocks a padded rectangle of a 0.5 m grid,
// so the layout file never carries hand-drawn waypoints that go stale when something moves.
const OBST=[];let NAV=null;
function footprint(model){const t=T[model];if(!t)return null;return t.userData.box||(t.userData.box=new THREE.Box3().setFromObject(t))}
function block(model,x,z,rot=0,scale=1,pad=.28){
  const b=footprint(model);if(!b)return;const s=Array.isArray(scale)?scale:[scale,scale,scale];
  OBST.push({x,z,rot,x0:b.min.x*s[0]-pad,x1:b.max.x*s[0]+pad,z0:b.min.z*s[2]-pad,z1:b.max.z*s[2]+pad});
}
function buildNav(layout){
  const rm=layout.room,c=.5,nx=Math.floor((rm.width-1)/c),nz=Math.floor((rm.depth-1)/c),free=new Uint8Array(nx*nz);
  for(let i=0;i<nx;i++)for(let j=0;j<nz;j++){
    const px=(i+.5)*c,pz=(j+.5)*c;if(px<.75||pz<.75)continue;
    let ok=1;for(const o of OBST){const dx=px-o.x,dz=pz-o.z,co=Math.cos(o.rot),si=Math.sin(o.rot),lx=dx*co-dz*si,lz=dx*si+dz*co;
      if(lx>o.x0&&lx<o.x1&&lz>o.z0&&lz<o.z1){ok=0;break}}
    free[i+j*nx]=ok;
  }
  const ok=(i,j)=>i>=0&&j>=0&&i<nx&&j<nz&&free[i+j*nx]===1, id=(i,j)=>'n'+i+'_'+j, wp={}, edges=[];
  for(let i=0;i<nx;i++)for(let j=0;j<nz;j++){if(!ok(i,j))continue;wp[id(i,j)]=[(i+.5)*c,(j+.5)*c];
    for(const [di,dj] of [[1,0],[0,1],[1,1],[1,-1]])if(ok(i+di,j+dj)&&(!di||!dj||(ok(i+di,j)&&ok(i,j+dj))))edges.push([id(i,j),id(i+di,j+dj)])}
  layout.waypoints=wp;layout.edges=edges;NAV={c,nx,nz,ok};
}
function nearestWp(layout,x,z){let best=null,bd=1e9;for(const k in layout.waypoints){const [px,pz]=layout.waypoints[k],d=(px-x)**2+(pz-z)**2;if(d<bd){bd=d;best=k}}return best}
function navClear(a,b){
  const n=Math.ceil(Math.hypot(b[0]-a[0],b[1]-a[1])/.2);
  for(let k=1;k<n;k++){const t=k/n;if(!NAV.ok(Math.floor((a[0]+(b[0]-a[0])*t)/NAV.c),Math.floor((a[1]+(b[1]-a[1])*t)/NAV.c)))return false}
  return true;
}
// Grid paths zig-zag; keep only the corners needed to stay clear of furniture.
function smoothPath(pts){
  if(pts.length<3)return pts;const out=[pts[0]];let i=0;
  while(i<pts.length-1){let j=pts.length-1;while(j>i+1&&!navClear(pts[i],pts[j]))j--;out.push(pts[j]);i=j}
  return out;
}
// Pools that belong to a team's room are keyed pool@room; shared pools (cages, cauldrons, the wing) keep the bare name.
const poolKey=(pool,room)=>room==null?pool:pool+'@'+room;
// A room keeps its slot while its team stays active, so slots can have gaps; size the plan to the highest one.
const roomSlots=state=>Math.max(1,...(state.rooms||[]).map((r,i)=>(r.slot??i)+1));
function addSpot(pool,s){s.pool=pool;const k=poolKey(pool,s.room);(SP[k]||(SP[k]=[])).push(s);return s}

function teardownWorld(theme){
  tween=null;
  highlightRoom(null);
  roomPills.clear();
  for(const id of [...chars.keys()])dropChar(id);
  office.world.traverse(o=>{if(o.isCSS2DObject)o.element.remove()});
  scene.remove(office.world);disposeObject(office.world);
  office.world.traverse(o=>{if(o.isSprite)o.material.dispose()});
  office.world=new THREE.Group();scene.add(office.world);
  for(const m of shared.values())disposeMat(m);shared.clear();for(const t of texCache.values())t.dispose();texCache.clear();
  for(const k of Object.keys(T))delete T[k];
  for(const k of Object.keys(SP))delete SP[k];
  placed.clear();wpAdj.clear();deskById.clear();
  DESKS.length=pointLights.length=cityMeshes.length=OBST.length=0;
  theme?.resetAssignments?.();theme?.teardown?.();
  NAV=null;office.useBaked=false;lastProjKey=null;office.layout=null;
  // The baked path re-tints these lights; put the defaults back so the next theme starts clean.
  hemi.color.set(0xa3bce8);hemi.groundColor.set(0x614632);
  warmFill.color.set(0xffd6a6);warmFill.position.set(18,22,18);
  moon.visible=true;moon.color.set(0xa6c6ff);moon.intensity=1.05;moon.position.copy(target).add(new THREE.Vector3(-12,18,12));
}

/* ---------- characters, role mapping, walking state machine ---------- */
const ROLE={
  lead:{top:'#C96F4E',bottom:'#3A3A3C',acc:['lanyard']},codex:{top:'#2F4A6D',bottom:'#2E3238',acc:['headset']},
  agy:{top:'#6E8B74',bottom:'#3B3F3A',acc:['visor']},qa:{top:'#8A8F98',bottom:'#34373C',acc:['glasses','clipboard']},
  research:{top:'#B49A6A',bottom:'#44403A',acc:['glasses_round','book']},dev:{bottom:'#33363B',acc:[]},
};
const DEV_TOPS=['#5E7C8A','#9C6B5A','#7A8450','#6D6A8C','#A0855B'];
const SKINS=['#E8B98F','#D9A27A','#C08560','#F1CDAE','#9A6A4A'], HAIRS=['#3A2A20','#1F1A17','#5A3A24','#7A5A3A','#2B2B2B'];
function roleOf(p){
  if(p.kind==='lead')return'lead';
  const n=String(p.name||'').toLowerCase();
  if(p.kind==='external')return n.includes('codex')||p.tool==='Codex'?'codex':n.includes('agy')||p.tool==='agy'?'agy':'dev';
  if(p.readOnly&&/review|qa|safety/.test(n))return'qa';
  if(/scout|locator|sifter|research/.test(n))return'research';
  return'dev';
}
const chars=new Map(), hitBoxes=[];
const ring=new THREE.Mesh(new THREE.RingGeometry(.42,.52,40),new THREE.MeshBasicMaterial({color:'#A78BFA',transparent:true,opacity:.95,depthWrite:false}));
ring.rotation.x=-Math.PI/2;ring.position.y=.03;ring.visible=false;scene.add(ring);

function makeChar(p){
  const h=hash(p.kind==='lead'?'lead':p.id), r=ROLE[roleOf(p)], hl=office.theme.look?.(p);
  const colors=hl?hl.colors:{C_top:r.top||DEV_TOPS[h%DEV_TOPS.length],C_bottom:r.bottom,C_skin:SKINS[(h>>3)%SKINS.length],C_hair:HAIRS[(h>>6)%HAIRS.length]};
  const root=SkeletonUtils.clone(office.base), own={}, sc=hl?.scale||1;
  root.scale.setScalar(sc);
  const matFor=name=>{if(!own[name]){const m=sharedMat(name).clone();if(colors[name])m.color.set(colors[name]);own[name]=m}return own[name]};
  root.traverse(o=>{if(!o.isMesh)return;const nm=(o.material?.name||'').split('.',1)[0];o.material=matFor(nm);o.castShadow=!office.useBaked;o.receiveShadow=!office.useBaked;o.frustumCulled=false});
  for(const a of hl?hl.acc:r.acc){
    const sock=root.getObjectByName(THREE.PropertyBinding.sanitizeNodeName(ACCSOCK[a]||''));if(!sock||!ACCT[a])continue;
    const o=ACCT[a].clone(true);o.traverse(m=>{if(m.isMesh){const n=(m.material?.name||'').split('.',1)[0];m.material=n.startsWith('C_')?matFor(n):sharedMat(n);m.castShadow=!office.useBaked}});
    sock.add(o);
  }
  const g=new THREE.Group();g.add(root);
  if(office.useBaked){
    const blob=new THREE.Mesh(blobGeo,blobMat);blob.rotation.x=-Math.PI/2;blob.position.y=.015;g.add(blob);
  }
  const hit=new THREE.Mesh(new THREE.BoxGeometry(.75,1.8*sc,.75),new THREE.MeshBasicMaterial({visible:false}));hit.position.y=.9*sc;hit.userData.pid=p.id;g.add(hit);hitBoxes.push(hit);
  const lamp=new THREE.Mesh(new THREE.OctahedronGeometry(.11,0),new THREE.MeshBasicMaterial({color:'#FBBF24'}));lamp.position.y=2.02*sc;lamp.visible=false;g.add(lamp);
  const el=document.createElement('div');el.className='tag3d';const lbl=new CSS2DObject(el);lbl.position.y=2.24*sc;g.add(lbl);
  el.addEventListener('click',e=>{e.stopPropagation();window.aoSelect?.(p.id)});
  const mixer=new THREE.AnimationMixer(root), acts={};
  for(const c of office.clips){const a=mixer.clipAction(c);if(c.name==='celebrate'){a.setLoop(THREE.LoopOnce,1);a.clampWhenFinished=true}acts[c.name]=a}
  const ch={id:p.id,g,el,lbl,lamp,mixer,acts,cur:null,spotKey:null,curWp:null,path:[],targetRot:0,targetAnim:'idle',celebrating:false,pendingWalk:null,lastStatus:null,
    bones:{spine:root.getObjectByName('spine'),head:root.getObjectByName('head')},hunch:hl?.hunch||0,droop:hl?.droop||0,baseHunch:hl?.hunch||0,baseDroop:hl?.droop||0,hs:0,hd:0,targetY:0,spot:null};
  mixer.addEventListener('finished',e=>{
    if(e.action!==acts.celebrate)return;
    ch.celebrating=false;
    if(ch.pendingWalk){const w=ch.pendingWalk;ch.pendingWalk=null;beginWalk(ch,w.path,w.rot,w.anim,w.wp)}
    else play(ch,ch.targetAnim);
  });
  scene.add(g);chars.set(p.id,ch);return ch;
}
function play(ch,name){
  if(ch.cur===name||!ch.acts[name])return;
  const next=ch.acts[name].reset().play();
  if(ch.cur&&ch.acts[ch.cur])ch.acts[ch.cur].crossFadeTo(next,.22,false);
  ch.cur=name;
}
function beginWalk(ch,pts,rot,anim,wp){
  ch.path=pts.slice();ch.targetRot=rot;ch.targetAnim=anim;ch.curWp=wp;
  if(ch.path.length)play(ch,'walk');else{ch.g.rotation.y=rot;play(ch,anim)}
}
function dropChar(id){
  const ch=chars.get(id);if(!ch)return;
  ch.mixer.stopAllAction();ch.lbl.removeFromParent();ch.el.remove();scene.remove(ch.g);
  // Body and accessory geometry is shared with the templates; only the per-character boxes and colour clones are this character's own.
  ch.g.traverse(o=>{if(!o.isMesh)return;
    if(o.isSkinnedMesh)o.skeleton?.dispose(); // each clone owns a bone texture on the GPU
    if(o.geometry.type!=='BufferGeometry'&&o.geometry!==blobGeo)o.geometry.dispose();
    for(const m of [].concat(o.material))if(m!==blobMat&&shared.get(m.name)!==m)m.dispose()});
  const i=hitBoxes.findIndex(b=>b.userData.pid===id);if(i>=0)hitBoxes.splice(i,1);chars.delete(id);
}

const AT_DESK=new Set(['working','waiting','blocked','stale']);
const short=p=>p.kind==='lead'?(p.tool&&p.tool!=='Claude Code'?p.tool:'Claude'):p.kind==='external'?(p.name==='agy'?'Antigravity (agy)':p.title||p.name):String(p.name).split(':').pop();
const clipTxt=(s,n)=>{s=String(s||'').trim();return s.length>n?s.slice(0,n-1)+'…':s};
// What a person "says" over their head: what they are doing while busy, or what they need from you.
const BLOCKED_SAY={LIMIT:'โควตาหมด!',FAILED:'งานล้มเหลว!',DENIED:'ไม่ได้รับอนุญาต!',ERROR:'เจอ error!'};
function bubbleOf(p){
  const d=p.doing;
  if(p.status==='working')return d?{shape:d.mood==='think'?'think':'say',text:d.text,sub:d.target||''}:{shape:'say',text:'กำลังทำงาน',sub:''};
  if(p.status==='waiting')return p.waitingOn?{shape:'think',text:`รอลูกทีมทำงาน ×${p.waitingOn}`,sub:''}
    :{shape:'alert',text:p.label==='APPROVE?'?'รอคุณอนุมัติ':'ถึงตาคุณแล้ว',sub:''};
  if(p.status==='blocked')return{shape:'burst',text:BLOCKED_SAY[p.label]||p.label,sub:p.retryAt?'ลองใหม่ '+p.retryAt:''};
  if(p.status==='stale')return{shape:'think',text:p.label==='RESUME?'?'พร้อมทำต่อแล้ว':'เงียบไปนานนะ…',sub:''};
  if(p.status==='done')return{shape:'done',text:'เสร็จแล้ว ✓',sub:''};
  return null;
}
// Cloud outline around a w×h box: bumps spaced evenly along a squircle, each an outward arc, so long and short bubbles
// get same-sized bumps. Coordinates are relative to the box's top-left corner.
function cloudPath(w,h){
  const cx=w/2,cy=h/2,rx=w/2+3,ry=h/2+3,pts=[],N=160;
  for(let i=0;i<=N;i++){const t=i/N*Math.PI*2,c=Math.cos(t),s=Math.sin(t);
    pts.push([cx+rx*Math.sign(c)*Math.sqrt(Math.abs(c)),cy+ry*Math.sign(s)*Math.sqrt(Math.abs(s))])}
  const len=[0];for(let i=1;i<pts.length;i++)len.push(len[i-1]+Math.hypot(pts[i][0]-pts[i-1][0],pts[i][1]-pts[i-1][1]));
  const L=len[len.length-1],n=Math.max(7,Math.round(L/19)),at=d=>{let i=len.findIndex(x=>x>=d);if(i<1)i=1;
    const k=(d-len[i-1])/((len[i]-len[i-1])||1);return[pts[i-1][0]+(pts[i][0]-pts[i-1][0])*k,pts[i-1][1]+(pts[i][1]-pts[i-1][1])*k]};
  const q=Array.from({length:n},(_,i)=>at(i*L/n)),f=v=>v.toFixed(1);
  let d=`M${f(q[0][0])} ${f(q[0][1])}`;
  for(let i=1;i<=n;i++){const a=q[i-1],b=q[i%n],r=Math.hypot(b[0]-a[0],b[1]-a[1])*.62;d+=`A${f(r)} ${f(r)} 0 0 1 ${f(b[0])} ${f(b[1])}`}
  return d+'Z';
}
function drawCloud(el){
  const w=el.offsetWidth,h=el.offsetHeight;if(!w)return;
  let svg=el.querySelector('svg.cloud');
  if(!svg){svg=document.createElementNS('http://www.w3.org/2000/svg','svg');svg.setAttribute('class','cloud');
    svg.appendChild(document.createElementNS('http://www.w3.org/2000/svg','path'));el.prepend(svg)}
  const m=12;svg.setAttribute('width',w+2*m);svg.setAttribute('height',h+2*m);svg.setAttribute('viewBox',`${-m} ${-m} ${w+2*m} ${h+2*m}`);
  svg.style.left=svg.style.top=-m+'px';svg.firstChild.setAttribute('d',cloudPath(w,h));el.classList.add('drawn');
}
const bubbleHtml=b=>b?`<div class="say ${b.shape}">${b.shape==='alert'?'<b>!</b>':''}${esc(b.text)}${b.sub?`<small>${esc(b.sub)}</small>`:''}</div>`:'';

let lastProjKey=null;
function syncScreens(){
  for(const d of DESKS){
    const col=d.owner&&STATUS_COL[d.owner.status];
    for(const m of d.screens){
      m.emissive.set(col||'#0e1522');
      m.emissiveIntensity=col?(d.owner.status==='working'?(office.useBaked?.78:.62):(office.useBaked?1.1:.95)):.14;
    }
  }
}

function sync(state,sel){
  if(!office.base||!office.layout)return;
  office.selId=sel;
  const people=(state.people||[]).filter(p=>p.status!=='offline');
  const projKey=(state.project?.path||state.project?.name||'')+'|'+(state.demo?'d':'l');
  // Place everyone immediately on first non-empty sync or when switching project; walk only on later status changes
  const instant=people.length>0&&projKey!==lastProjKey;
  if(instant){lastProjKey=projKey;office.theme.resetAssignments?.()}
  const ids=new Set(people.map(p=>p.id));
  for(const id of [...chars.keys()])if(!ids.has(id))dropChar(id);
  office.unseated={};
  const assign=office.theme.assign(people);

  for(const d of DESKS)d.owner=null;
  for(const p of people){
    const a=assign.get(p.id);
    if(!a){dropChar(p.id);continue}
    const isNew=!chars.has(p.id);
    const ch=chars.get(p.id)||makeChar(p);
    const {spot,key,anim:targetAnim}=a, [px,py,pz]=office.theme.spotPos?.(spot,targetAnim)??[spot.x,spot.y||0,spot.z];
    if(spot.screens)spot.owner=p;
    ch.spot=spot;ch.targetY=py;
    office.theme.pose?.(ch,p,spot);

    const summon=isNew&&!instant?office.theme.summon?.(p):null;
    if(summon){
      ch.g.position.set(...summon.pos);ch.g.rotation.y=0;ch.celebrating=false;ch.pendingWalk=null;
      ch.spotKey=key;
      beginWalk(ch,[...findPath(summon.wp,spot.wp),[px,pz]],spot.rot,targetAnim,spot.wp);
    }else if(isNew||instant){
      ch.g.position.set(px,py,pz);ch.g.rotation.y=spot.rot;
      ch.path=[];ch.celebrating=false;ch.pendingWalk=null;
      ch.spotKey=key;ch.curWp=spot.wp;ch.targetRot=spot.rot;ch.targetAnim=targetAnim;
      play(ch,targetAnim);
    }else if(ch.spotKey!==key){
      const wasActive=ch.lastStatus&&AT_DESK.has(ch.lastStatus);
      const pts=[...findPath(ch.curWp,spot.wp),[px,pz]];
      ch.spotKey=key;
      if(p.status==='done'&&wasActive){
        ch.celebrating=true;ch.path=[];ch.pendingWalk={path:pts,rot:spot.rot,anim:targetAnim,wp:spot.wp};
        play(ch,'celebrate');
        office.theme.onCelebrate?.(ch);
      }else{
        ch.celebrating=false;ch.pendingWalk=null;
        beginWalk(ch,pts,spot.rot,targetAnim,spot.wp);
      }
    }else if(!ch.path.length&&!ch.celebrating){
      if(ch.targetAnim!==targetAnim){ch.g.position.x=px;ch.g.position.z=pz}
      ch.targetAnim=targetAnim;
      play(ch,targetAnim);
    }
    ch.lastStatus=p.status;

    const col=STATUS_COL[p.status]||'#9CA3AF';
    ch.lamp.visible=p.status==='waiting'||p.status==='blocked'||p.status==='stale';
    ch.lamp.material.color.set(col);
    const selected=p.id===sel, lead=p.kind==='lead';
    const priority=selected?0:p.status==='waiting'?1:p.status==='blocked'||p.status==='stale'?2:lead?3:p.status==='working'?4:5;
    const showTag=(p.status!=='idle'&&p.status!=='queued')||selected;
    ch.lbl.visible=showTag;
    ch.el.classList.toggle('on',selected);
    ch.el.classList.toggle('lead',lead);
    ch.tagPriority=priority;
    // The bubble says what they do; the card keeps the assignment (current plan step, brief or prompt).
    const detail=p.step||p.task||p.focus||(p.kind==='lead'?p.title:'')||'';
    const subLine=p.label+(detail?' · '+clipTxt(detail,24):'');
    const bub=showTag?bubbleOf(p):null;
    // Rebuild only on change so the pop-in animation plays when the activity changes, not on every poll.
    const html=`${bubbleHtml(bub)}<div class="r1"><span class="n">${esc(short(p))}</span><span class="d" style="background:${col};color:${col}"></span></div><div class="s">${esc(subLine)}</div>`;
    if(ch.html!==html){ch.html=html;ch.el.innerHTML=html;ch.sayEl=ch.el.querySelector('.say');ch.tagMetrics=null}
  }
  syncScreens();
  office.theme.onSync?.(state,people);
  const scChar=chars.get(sel);ring.visible=!!scChar;
  if(scChar)ring.position.set(scChar.g.position.x,scChar.g.position.y+.03,scChar.g.position.z);
  need();
}

/* ---------- focus, picking, render loop ---------- */
function highlightRoom(slot){
  framedRoom=slot;
  labels.domElement?.classList.toggle('room-focused',slot!=null);
  for(const [room,el] of roomPills){
    const active=room===slot;
    el.classList.toggle('room-selected',active);
    el.setAttribute('aria-pressed',String(active));
  }
}

function flyToRoom(slot){
  if(!controls||!office.layout||!host.clientWidth||!host.clientHeight)return false;
  const points=slot==null?office.fitPts:office.theme?.roomBounds?.(slot);
  if(!points?.length)return false;
  const from=controls.target.clone(), off=camera.position.clone().sub(from);
  const to=target.clone();
  if(slot!=null){
    const bounds=new THREE.Box3().setFromPoints(points.map(point=>new THREE.Vector3(...point)));
    bounds.getCenter(to);
  }
  const aspect=host.clientWidth/host.clientHeight;
  const margin=slot==null?(office.useBaked?1.1:1.02):1.18;
  const startFrame={x:(camera.left+camera.right)/2,y:(camera.top+camera.bottom)/2,
    half:(camera.top-camera.bottom)/(2*camera.zoom)};
  const flight={t0:performance.now(),duration:window.matchMedia?.('(prefers-reduced-motion: reduce)').matches?0:700,
    from,to,off,points,aspect,margin};
  flight.frame={from:startFrame,to:flightFrame(flight,aspect)};
  camera.zoom=1;
  setFrame(startFrame,aspect);
  highlightRoom(slot);
  tween=flight;
  if(!flight.duration)advanceCamera(flight.t0);
  return true;
}

function advanceCamera(t){
  if(!tween)return;
  const {t0,duration=600,from,to,off,frame,aspect}=tween;
  const k=duration?THREE.MathUtils.clamp((t-t0)/duration,0,1):1, e=k*(2-k);
  controls.target.lerpVectors(from,to,e);
  camera.position.copy(controls.target).add(off);
  if(frame){
    const lerp=key=>THREE.MathUtils.lerp(frame.from[key],frame.to[key],e);
    setFrame({x:lerp('x'),y:lerp('y'),half:lerp('half')},aspect);
  }
  controls.update();
  if(k>=1)tween=null;
  need();
}

function focus(id){
  const ch=chars.get(id);if(!ch)return;
  const to=ch.g.position.clone(), from=controls.target.clone(), off=camera.position.clone().sub(from);
  tween={t0:performance.now(),from,to,off};
  ring.visible=true;ring.position.set(to.x,to.y+.03,to.z);need();
}
const ray=new THREE.Raycaster(), ptr=new THREE.Vector2();let down=null;
host.addEventListener('pointerdown',e=>{down=[e.clientX,e.clientY]});
host.addEventListener('pointerup',e=>{
  if(!down||Math.hypot(e.clientX-down[0],e.clientY-down[1])>5)return;
  const r=host.getBoundingClientRect();ptr.set((e.clientX-r.left)/r.width*2-1,-(e.clientY-r.top)/r.height*2+1);
  ray.setFromCamera(ptr,camera);const hit=ray.intersectObjects(hitBoxes,false)[0];
  if(hit)window.aoSelect?.(hit.object.userData.pid);
});

let dirty=true,last=0;
const need=()=>{dirty=true};
function stepAngle(cur,dst,rate){
  let d=((dst-cur+Math.PI)%(Math.PI*2)+Math.PI*2)%(Math.PI*2)-Math.PI;
  return cur+d*Math.min(1,rate);
}
const tmpV=new THREE.Vector3();
let wasCompact=null;
let roomTagRects=new WeakMap();
document.fonts?.addEventListener('loadingdone',()=>{
  for(const c of chars.values())c.tagMetrics=null;
  roomTagRects=new WeakMap();
  need();
});

function roomLabelObstacles(){
  let origin;
  const boxes=[];
  for(const el of labels.domElement.querySelectorAll('.zone3d.room3d')){
    if(el.style.display==='none'||el.style.visibility==='hidden')continue;
    const transform=el.style.transform, content=el.dataset.h??el.textContent;
    let box=roomTagRects.get(el);
    if(!box||box.transform!==transform||box.content!==content){
      origin??=labels.domElement.getBoundingClientRect();
      const rect=el.getBoundingClientRect();
      box={transform,content,x:(rect.left+rect.right)/2-origin.left,y:(rect.top+rect.bottom)/2-origin.top,w:rect.width,h:rect.height};
      roomTagRects.set(el,box);
    }
    if(box.w&&box.h)boxes.push(box);
  }
  return boxes;
}

const overlapsLabel=(a,b)=>Math.abs(a.x-b.x)<(a.w+b.w)/2+3&&Math.abs(a.y-b.y)<(a.h+b.h)/2+3;
function placeLabel(item,placed,width,height){
  const prominent=item.c.tagPriority<=2;
  const maxShift=prominent?160:96;
  const {x,y,w,h}=item;
  const inside=p=>p.x>=w/2&&p.x<=width-w/2&&p.y>=h/2&&p.y<=height-h/2;
  const start={...item,x:THREE.MathUtils.clamp(x,w/2,width-w/2),y:THREE.MathUtils.clamp(y,h/2,height-h/2)};
  if(inside(start)&&!placed.some(p=>overlapsLabel(start,p)))return start;
  // Alerts can step around a room sign or another alert when the space directly above is full.
  let candidates=(prominent?['up','down','left','right']:['up']).map(dir=>({...start,dir}));
  for(let i=0;i<=8&&candidates.length;i++){
    const free=[];
    candidates=candidates.filter(p=>{
      if(!inside(p)||Math.hypot(p.x-x,p.y-y)>maxShift)return false;
      const hit=placed.find(box=>overlapsLabel(p,box));
      if(!hit){free.push(p);return false}
      if(p.dir==='up')p.y=Math.floor(hit.y-(h+hit.h)/2-4);
      else if(p.dir==='down')p.y=Math.ceil(hit.y+(h+hit.h)/2+4);
      else if(p.dir==='left')p.x=Math.floor(hit.x-(w+hit.w)/2-4);
      else p.x=Math.ceil(hit.x+(w+hit.w)/2+4);
      return true;
    });
    if(free.length)return free.sort((a,b)=>Math.hypot(a.x-x,a.y-y)-Math.hypot(b.x-x,b.y-y))[0];
  }
  return null;
}

function layoutLabels(){
  const eligible=[];
  for(const c of chars.values())if(c.lbl.visible)eligible.push(c);
  const dense=eligible.length>20&&camera.zoom<1.6;
  const compact=!dense&&camera.zoom<1.3;
  if(compact!==wasCompact){labels.domElement.classList.toggle('compact',compact);wasCompact=compact}
  for(const c of eligible){
    const mini=dense&&c.tagPriority>3;
    const mode=mini?'mini':compact&&c.tagPriority!==0?'compact':'full';
    if(c.tagMode!==mode){c.tagMode=mode;c.tagMetrics=null;c.el.classList.toggle('mini',mini)}
  }

  const {width,height}=labels.getSize(), items=[];
  for(const c of eligible){
    if(c.el.style.display==='none')continue;
    tmpV.setFromMatrixPosition(c.lbl.matrixWorld).project(camera);
    const x=(tmpV.x*.5+.5)*width, y=(-tmpV.y*.5+.5)*height;
    if(x<0||x>width||y<0||y>height){c.el.style.visibility='hidden';continue}
    if(!c.tagMetrics){
      const say=c.tagMode==='mini'?null:c.sayEl;
      const burst=say?.classList.contains('burst');
      if(say&&!burst)drawCloud(say);
      // Include the gap, cloud outline and animation above the card in its collision box.
      const up=say?say.offsetHeight+(burst?13:45):0;
      c.tagMetrics={w:Math.max(c.el.offsetWidth,say?say.offsetWidth+(burst?0:28):0),h:c.el.offsetHeight+up,up};
    }
    const {w,h,up}=c.tagMetrics;
    items.push({c,x,y:y-up/2,w,h});
  }

  if(!items.length)return;
  const placed=roomLabelObstacles();
  items.sort((a,b)=>a.c.tagPriority-b.c.tagPriority||b.y-a.y);
  for(const item of items){
    const position=placeLabel(item,placed,width,height);
    item.c.el.style.visibility=position?'':'hidden';
    if(!position)continue;
    placed.push(position);
    const dx=position.x-item.x, dy=position.y-item.y;
    item.c.el.style.translate=dx||dy?`${dx}px ${dy}px`:'';
  }
}

function loop(t){
  requestAnimationFrame(loop);
  if(document.hidden||!app.classList.contains('three'))return;
  const q=QUALITY[office.qName];
  if(t-last<1000/q.fps-1)return;
  const dt=Math.min((t-last)/1000,.1);last=t;
  advanceCamera(t);

  if(chars.size){
    const pulse=1+.14*Math.sin(t*.006);
    for(const c of chars.values()){
      // Hunch is added on top of the clip; take last frame's offset off first so it never accumulates on bones the clip doesn't key.
      const {spine,head}=c.bones;
      if(spine)spine.rotation.x-=c.hs;if(head)head.rotation.x-=c.hd;
      c.mixer.update(dt);
      c.hs=c.hunch;c.hd=c.droop?c.droop+Math.sin(t*.0013)*.03:0;
      if(spine)spine.rotation.x+=c.hs;if(head)head.rotation.x+=c.hd;
      // Height follows the spot (dais, cauldron, cage floor) on the last stretch of a walk; along the path it follows the floor.
      const floor=office.theme.floorAt?.(c.g.position.x,c.g.position.z)??0;
      const ty=c.path.length>1?floor:(!c.path.length?office.theme.spotHeight?.(c.spot):undefined)??c.targetY;
      if(Math.abs(ty-c.g.position.y)>1e-3)c.g.position.y+=(ty-c.g.position.y)*Math.min(1,dt*6);
      if(c.lamp.visible){c.lamp.scale.setScalar(pulse);c.lamp.rotation.y+=dt*2.2}
      if(c.path.length){
        const [tx,tz]=c.path[0], dx=tx-c.g.position.x, dz=tz-c.g.position.z, dist=Math.hypot(dx,dz), step=WALK_SPEED*dt;
        if(dist>1e-3)c.g.rotation.y=stepAngle(c.g.rotation.y,Math.atan2(dx,dz),dt*10);
        if(dist<=step){
          c.g.position.x=tx;c.g.position.z=tz;c.path.shift();
          if(!c.path.length){c.g.rotation.y=c.targetRot;play(c,c.targetAnim)}
        }else{c.g.position.x+=dx/dist*step;c.g.position.z+=dz/dist*step}
        if(c.id===office.selId)ring.position.set(c.g.position.x,floor+.03,c.g.position.z);
      }
    }
    dirty=true;
  }
  if(office.layout)office.theme.tick?.(t,dt);
  if(!dirty)return;dirty=false;
  if(q.bloom)composer.render();else renderer.render(scene,camera);
  labels.render(scene,camera);
  layoutLabels();
}

function applyQuality(){
  const q=QUALITY[office.qName];
  const pr=Math.min(window.devicePixelRatio||1,q.ratio);
  renderer.setPixelRatio(pr);composer.setPixelRatio(pr);
  if(office.useBaked){
    office.theme.quality?.(q);
  }else{
    renderer.toneMapping=THREE.ACESFilmicToneMapping;renderer.toneMappingExposure=q.exp;
    hemi.intensity=q.hemi;warmFill.intensity=q.fill;
    renderer.shadowMap.enabled=q.shadow>0;moon.castShadow=q.shadow>0;
    if(q.shadow&&moon.shadow.mapSize.x!==q.shadow){moon.shadow.mapSize.set(q.shadow,q.shadow);moon.shadow.map?.dispose();moon.shadow.map=null}
    pointLights.forEach((pl,i)=>{pl.visible=i<q.lights});
    for(const m of cityMeshes)m.visible=q.city;
    for(const m of shared.values())applyMaps(m,q);
    bloomPass.threshold=1.08;bloomPass.strength=.24;bloomPass.radius=.35;
    vignettePass.enabled=false;
    office.theme.quality?.(q);
    scene.traverse(o=>{if(o.material)(Array.isArray(o.material)?o.material:[o.material]).forEach(m=>m.needsUpdate=true)});
  }
  const bg=office.theme.background??0x0b0d13;scene.background.set(bg);renderer.setClearColor(bg,1);
  fit();
}

function initControls(){
  controls=new OrbitControls(camera,renderer.domElement);
  controls.screenSpacePanning=true;controls.enableRotate=true;
  controls.minZoom=.75;controls.maxZoom=3.5;controls.zoomToCursor=true;
  controls.addEventListener('start',()=>{tween=null});
  aimControls();
  controls.addEventListener('change',()=>{
    if(!office.layout)return need();
    const t=controls.target;
    const cx=THREE.MathUtils.clamp(t.x,1.5,office.layout.room.width-1.5), cz=THREE.MathUtils.clamp(t.z,1,office.layout.room.depth-1), cy=THREE.MathUtils.clamp(t.y,0,4.5);
    if(cx!==t.x||cz!==t.z||cy!==t.y){const d=new THREE.Vector3(cx-t.x,cy-t.y,cz-t.z);t.add(d);camera.position.add(d)}
    need();
  });
}
function aimControls(){
  controls.target.copy(target);
  controls.minAzimuthAngle=office.baseAzimuth-Math.PI/6;controls.maxAzimuthAngle=office.baseAzimuth+Math.PI/6;
  controls.minPolarAngle=office.basePolar;controls.maxPolarAngle=office.basePolar;
  camera.zoom=1;camera.updateProjectionMatrix();
}

export const office={
  /** @type {Theme | null} */
  theme:null,
  layout:null, qName:QUALITY[store('ao.quality')]?store('ao.quality'):'medium',
  selId:null, useBaked:false, world:new THREE.Group(), fitPts:[], wholePts:[], baseAzimuth:ISO_YAW, basePolar:ISO_POLAR,
  host, app, renderer, labels, target, camDir, hemi, warmFill, moon, bloomPass, vignettePass,
  MATS:{}, EMISSIVE_STRENGTH, shared, T, ACCT, ACCSOCK, base:null, clips:[],
  DESKS, SP, HELL:null, OBST, deskById, chars, pointLights, cityMeshes,
};

// Everything that belongs to one theme's room lives under `world`, so switching theme can drop it in one go.
scene.add(office.world);

export {
  A, ACC, AT_DESK, HAIRS, ISO_POLAR, ISO_YAW, M4, addInst, addSpot, addZonePills, adopt,
  aimControls, applyQuality, block, boxFitPoints, buildInto, buildNav, buildWaypoints, disposeMat, disposeObject,
  fillRoomPills, fit, flushInstanced, flyToRoom, focus, glb, hash, initControls, loop, nearestWp, need, poolKey,
  roleOf, roomSlots, sharedMat, single, store, sync, syncScreens, teardownWorld, toWorld,
};
