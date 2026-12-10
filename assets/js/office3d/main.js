import {A,ACC,aimControls,applyQuality,fit,flyToRoom,focus,glb,initControls,loop,office,store,sync as syncPeople,teardownWorld} from './core.js';
import {modern} from './theme-modern.js';
import {hell} from './theme-hell.js';

const {ACCT,ACCSOCK,host,app,renderer,labels}=office;
const qsel=document.getElementById('q3d'), tsel=document.getElementById('theme3d');
const THEMES=new Map([modern,hell].map(theme=>[theme.id,theme]));
office.theme=THEMES.get(store('ao.theme'))||modern;

const roomCounts=new Map();
let builtTheme=null, lastState=null, lastSel=null, rebuilding=null, switching=false;
let wantedRoom=null, roomFocusPending=false;

function applyRoomFocus(){
  if(roomFocusPending&&!rebuilding&&!switching&&flyToRoom(wantedRoom))roomFocusPending=false;
}

function focusRoom(slot,force=false){
  if(wantedRoom!==slot||force){
    wantedRoom=slot;
    roomFocusPending=true;
  }
  applyRoomFocus();
}

function sync(state,sel){
  lastState=state;
  lastSel=sel;
  if(!office.base||!office.layout||rebuilding||switching)return;
  const theme=office.theme;
  const want=theme.roomCount?.(state), have=roomCounts.get(theme.id)??1;
  if(want!=null&&want!==have){
    roomCounts.set(theme.id,want);
    // A theme that can add rooms in place keeps everyone seated, so the newcomers' arrival is the only movement.
    // Anything else changes the whole layout: rebuild and place everyone again.
    const rebuild=()=>buildTheme().then(()=>{aimControls();fit(true);applyQuality()});
    rebuilding=Promise.resolve().then(()=>want>have&&theme.grow?theme.grow(want):false)
      .catch(err=>{console.warn(theme.id+' could not add rooms in place:',err);return false})
      .then(grown=>grown?applyQuality():rebuild())
      .catch(err=>console.warn(theme.id+' rebuild failed:',err))
      .finally(()=>{rebuilding=null;sync(lastState,lastSel)});
    return;
  }
  syncPeople(state,sel);
  applyRoomFocus();
}

async function start(){
  const [mats,cman,b,accs]=await Promise.all([
    fetch(A+'materials.json').then(r=>{if(!r.ok)throw new Error('materials.json '+r.status);return r.json()}),
    fetch(A+'characters/manifest.json').then(r=>r.json()),
    glb('characters/base'),
    Promise.all(ACC.map(n=>glb('characters/acc_'+n))),
  ]);
  office.MATS=mats;
  for(const it of cman.items||[]){const m=/acc_(\w+)\.glb$/.exec(it.file);if(m)ACCSOCK[m[1]]=it.socket}
  ACC.forEach((n,i)=>{ACCT[n]=accs[i].scene});
  office.base=b.scene;office.clips=b.animations;
  host.appendChild(renderer.domElement);host.appendChild(labels.domElement);
  try{await buildTheme()}
  catch(err){if(office.theme===modern)throw err;console.warn('hell theme unavailable, using modern:',err);office.theme=modern;await buildTheme()}
  initControls();
  // Reveal .scene3d before fit() so host.clientWidth/Height reflect the real stage dimensions on first frame
  app.classList.add('three');
  fit(true);
  new ResizeObserver(()=>{fit(false);applyRoomFocus()}).observe(host);
  applyQuality();
  qsel.value=office.qName;
  qsel.addEventListener('change',()=>{office.qName=qsel.value;store('ao.quality',office.qName);applyQuality()});
  tsel.value=office.theme.id;
  tsel.addEventListener('change',()=>switchTheme(tsel.value));
  window.ao3d={sync,focus,focusRoom,theme:()=>office.theme.id,stats:()=>({theme:office.theme.id,baked:office.useBaked,calls:renderer.info.render.calls,triangles:renderer.info.render.triangles})};
  requestAnimationFrame(loop);
  window.aoRerender?.();
}
// Agent state lives on the server and comes back with the next sync, so a theme switch only rebuilds the scene.
async function switchTheme(name){
  if(!THEMES.has(name)||name===office.theme.id||switching)return;
  switching=true;
  tsel.disabled=true;
  // A room rebuild is still writing to the shared world until its assets finish loading.
  while(rebuilding)await rebuilding;
  const prev=office.theme;office.theme=THEMES.get(name);
  try{await buildTheme();store('ao.theme',name)}
  catch(err){console.warn('theme '+name+' unavailable:',err);office.theme=prev;tsel.value=prev.id;await buildTheme()}
  finally{switching=false;tsel.disabled=false}
  aimControls();fit(true);applyQuality();
  if(lastState)sync(lastState,lastSel);
}

async function buildTheme(){
  if(wantedRoom!=null)roomFocusPending=true;
  teardownWorld(builtTheme);
  const theme=office.theme;
  builtTheme=theme;
  office.layout=await theme.build(roomCounts.get(theme.id)??1);
}
start().catch(err=>{console.warn('3D office unavailable, keeping the pixel office:',err);});
