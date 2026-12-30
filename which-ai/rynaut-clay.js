/* Rynaut Clay 1.0: stop-motion clay robot, files, beads and blocks for three.js r128.
   Every picture is a pure function of time, so a web page and a film renderer get the same frames.
   const st = RynautClay.stage(canvas, {sky, floor, cam});  // null when WebGL or three.js is missing
   const bot = st.robot({x:0});  bot.read(0,1.6); bot.cheer(1.8);  st.play();
   For film: st.frameAt(seconds) draws one exact frame. See README.md. */
(function(){
'use strict';
const TAU=6.2832,clamp=(v,a,b)=>Math.max(a,Math.min(b,v)),ease=k=>k<.5?2*k*k:1-Math.pow(-2*k+2,2)/2;
function stage(cv,o){
  const T=window.THREE;if(!T)return null;
  o=Object.assign({sky:0x1b2a55,floor:0x34457e,fps:9,cam:{x:0,y:3.4,z:10.4,look:[0,1.6,0],wide:4.2}},o||{});
  let R;try{R=new T.WebGLRenderer({canvas:cv,antialias:true,preserveDrawingBuffer:!!o.film})}catch(e){return null}
  R.outputEncoding=T.sRGBEncoding;R.shadowMap.enabled=true;R.shadowMap.type=T.PCFSoftShadowMap;R.setPixelRatio(o.film?1:Math.min(window.devicePixelRatio||1,2));
  const lin=h=>new T.Color(h).convertSRGBToLinear(),S=new T.Scene();S.background=new T.Color(o.sky);S.fog=new T.Fog(lin(o.sky),12,21);
  const cam=new T.PerspectiveCamera(32,2,.1,50);
  S.add(new T.HemisphereLight(0xdfe8ff,0x4a3a58,.8));
  const key=new T.DirectionalLight(0xfff0d8,1.15);key.position.set(-4,7,6);key.castShadow=true;key.shadow.mapSize.set(1024,1024);key.shadow.radius=5;key.shadow.bias=-.002;Object.assign(key.shadow.camera,{left:-7,right:7,top:6,bottom:-4});S.add(key);
  const rim=new T.DirectionalLight(0x00e5ff,.45);rim.position.set(5,3,-5);S.add(rim);
  let sd=7;const rnd=()=>(sd=(sd*16807)%2147483647)/2147483647;
  // thumbprints
  const c=document.createElement('canvas');c.width=c.height=256;const g=c.getContext('2d');g.fillStyle='#808080';g.fillRect(0,0,256,256);
  for(let i=0;i<26;i++){const x=rnd()*256,y=rnd()*256,a=rnd()*6;for(let k=2;k<9;k++){g.strokeStyle=k%2?'rgba(60,60,60,.32)':'rgba(200,200,200,.32)';g.lineWidth=1.6;g.beginPath();g.ellipse(x,y,k*3.2,k*4.6,a,0,TAU);g.stroke()}}
  const bump=new T.CanvasTexture(c);bump.wrapS=bump.wrapT=T.RepeatWrapping;
  const mats={},mat=h=>mats[h]||(mats[h]=new T.MeshStandardMaterial({color:lin(h),roughness:.82,bumpMap:bump,bumpScale:.03}));
  const lumps=[];let props=[],tracks=[],end=0;
  const lump=(geo,amt,k)=>{const q=geo.clone(),p=q.attributes.position;for(let i=0;i<p.count;i++){const x=p.getX(i),y=p.getY(i),z=p.getZ(i),m=amt*(Math.sin(x*5.1+k*2.3)+Math.sin(y*6.3+k*1.7+1)+Math.sin(z*5.7+k*3.1+2))/3;p.setXYZ(i,x+m*Math.sign(x||1),y+m*.6,z+m*Math.sign(z||1))}q.computeVertexNormals();return q};
  const cache={};
  // clay(): one mesh with two slightly different shapes, swapped while playing
  const clay=(par,geo,col,x,y,z,amt,id)=>{amt=amt===undefined?.03:amt;const k=lumps.length%7,key=id&&id+k%3;let ab=key&&cache[key];if(!ab){ab=[lump(geo,amt,k),lump(geo,amt,k+.35)];if(key)cache[key]=ab}const m=new T.Mesh(ab[0],mat(col));m.userData={ab,own:!key};m.position.set(x,y,z);m.castShadow=m.receiveShadow=true;par.add(m);lumps.push(m);return m};
  const box=(w,h,d,r)=>{const q=new T.BoxGeometry(w,h,d,8,Math.max(2,Math.round(h*6)),8),p=q.attributes.position,v=new T.Vector3(),n=new T.Vector3(),cl=(a,l)=>clamp(a,-l,l);for(let i=0;i<p.count;i++){v.fromBufferAttribute(p,i);n.set(cl(v.x,w/2-r),cl(v.y,h/2-r),cl(v.z,d/2-r));v.sub(n);if(v.lengthSq())v.normalize().multiplyScalar(r);v.add(n);p.setXYZ(i,v.x,v.y,v.z)}return q};
  const ball=r=>new T.SphereGeometry(r,26,20),rod=(r,h)=>new T.CylinderGeometry(r,r,h,14,4);
  const fl=clay(S,new T.CylinderGeometry(9,9,.5,60,2),o.floor,0,-.27,0,.02);fl.castShadow=false;fl.rotation.y=Math.PI;
  // timeline: to(target,{prop:value},start,length). Values are read back for any time.
  const to=(q,v,t,d)=>{Object.keys(v).forEach(p=>tracks.push({q,p,v:v[p],t,d:d||0}));end=Math.max(end,t+(d||0));return t+(d||0)};
  const actor=(node,s,apply)=>{const a={node,base:s,s:Object.assign({},s),apply};props.push(a);return a};
  const seek=t=>{props.forEach(a=>{Object.assign(a.s,a.base)});const byKey=new Map();tracks.forEach(k=>{if(k.t>t)return;let m=byKey.get(k.q);if(!m)byKey.set(k.q,m={});(m[k.p]=m[k.p]||[]).push(k)});
    byKey.forEach((m,q)=>Object.keys(m).forEach(p=>{let v=q.base[p];m[p].sort((a,b)=>a.t-b.t).forEach((k,i,L)=>{const cut=L[i+1]?L[i+1].t:1e9,u=k.d?clamp((Math.min(t,cut)-k.t)/k.d,0,1):1;v=typeof k.v==='string'||p==='col'?k.v:v+(k.v-v)*ease(u)});q.s[p]=v}))};
  const put=a=>{const s=a.s,n=a.node;n.position.set(s.x,s.y,s.z);n.rotation.set(s.rx||0,s.ry||0,s.rz||0);n.scale.setScalar(s.sc===undefined?1:Math.max(s.sc,.001));if(s.col!==undefined)n.material=mat(s.col)};

  function robot(p){
    p=Object.assign({x:0,y:0,z:0,size:1,color:0xf5b92e,eye:0x3cc9f2},p);const B=new T.Group(),H=new T.Group();S.add(B);B.add(H);
    clay(H,box(1.7,1.5,1.3,.38),p.color,0,0,0);clay(H,ball(.56),0x151b30,0,.05,.5,.01).scale.z=.55;
    const iris=clay(H,ball(.33),p.eye,0,.05,.76,.01);iris.scale.z=.4;const pup=clay(H,ball(.15),0x0a0e1a,0,.05,.89,.005);pup.scale.z=.4;const glint=clay(H,ball(.06),0xffffff,-.1,.17,.95,0);
    const lid=clay(H,new T.SphereGeometry(.62,26,14,0,TAU,0,1.55),p.color,0,.05,.5,.01),brow=clay(H,box(.72,.13,.16,.06),0x39456b,0,.7,.74,.01);
    clay(H,rod(.05,.5),0x6b7899,.25,.95,0,.01);const tip=clay(H,ball(.15),0xff5d5d,.25,1.25,0,.01);
    const arm=q=>{const a=new T.Group(),e=new T.Group();a.position.set(q*.88,.05,.05);clay(a,rod(.095,.5),0x39456b,0,-.24,0,.01);e.position.y=-.48;clay(e,rod(.085,.45),0x39456b,0,-.2,0,.01);clay(e,ball(.2),p.color,0,-.48,0,.02);a.add(e);H.add(a);return{a,e,q}},L=arm(-1),Rr=arm(1);
    const feet=[-1,1].map(q=>clay(B,box(.55,.32,.75,.14),0x39456b,q*.45,.16,.1,.02));
    // lift: arm angle out from the body (0 down, 3 up). bend: elbow. lid: 1 open, .5 tired, 0 closed. brow: + worried, - angry
    const A=actor(B,{x:p.x,y:p.y,z:p.z,size:p.size,turn:.2,lean:0,nod:0,hop:0,sq:1,lx:0,ly:0,lid:1,brow:0,browY:0,l:.25,r:.25,lb:.25,rb:.25,dizzy:0,wide:1,sit:0},(s,n)=>{
      const f=o.still?0:n,dz=s.dizzy;B.position.set(s.x,s.y+s.hop,s.z);B.rotation.y=s.turn;const w=s.size/Math.sqrt(s.sq);B.scale.set(w,s.size*s.sq,w);
      H.position.y=1.1-s.sit*.34+(f%8<4?0:.015);H.rotation.set(s.nod,0,s.lean+Math.sin(f*.55)*.09*dz+[0,.008,0,-.008][f%4]);
      const ex=clamp(s.lx,-1,1)*.17+Math.cos(f*.9)*.15*dz,ey=.05+clamp(s.ly,-1,1)*.14+Math.sin(f*.9)*.13*dz;iris.position.set(ex,ey,.76);pup.position.set(ex*1.25,.05+(ey-.05)*1.25,.89);glint.position.set(ex*1.25-.09,ey+.12,.96);iris.scale.set(s.wide,s.wide,.4);pup.scale.set(s.wide,s.wide,.4);
      const bl=!o.still&&f%37<2&&s.lid>.7?0:s.lid;lid.rotation.x=-.75+(1-bl)*1.6;brow.position.y=.7+s.browY-(1-bl)*.1;brow.rotation.z=s.brow;
      L.a.rotation.z=-s.l;L.e.rotation.z=-s.lb;L.a.rotation.x=-s.lb*.35;Rr.a.rotation.z=s.r;Rr.e.rotation.z=s.rb;Rr.a.rotation.x=-s.rb*.35;tip.scale.setScalar(f%6<3?1:1.15);feet.forEach((m,i)=>m.rotation.x=s.sit*-.5)});
    const D={lean:0,nod:0,hop:0,sq:1,lx:0,ly:0,lid:1,brow:0,browY:0,l:.25,r:.25,lb:.25,rb:.25,dizzy:0,wide:1,sit:0};
    const act=(v,t,d)=>to(A,v,t,d);
    Object.assign(A,{to:act,
      rest:(t,d)=>act(D,t,d||.4),
      look:(x,y,t,d)=>act({lx:x,ly:y},t,d||.25),
      wave:t=>{act({r:2.6,rb:.2,browY:.08},t,.35);[.9,-.1,.9,-.1].forEach((b,i)=>act({rb:b},t+.35+i*.22,.22));return act({r:.25,rb:.25,browY:0},t+1.3,.35)},
      read:(t,d)=>{const n=Math.max(1,Math.round(d/.8)),w=d/n/2;act({nod:.14,l:.75,r:.75,lb:-1.15,rb:-1.15,ly:-.25,brow:-.1},t,.3);for(let i=0;i<n;i++){act({lx:-1},t+i*w*2,w*.4);act({lx:1,ly:-.25-.15*(i%2)},t+i*w*2+w*.4,w*1.4)}return t+d},
      aha:t=>{act({wide:1.22,browY:.18,sq:1.12,lx:0,ly:0,nod:0},t,.15);return act({wide:1.08,sq:1},t+.2,.2)},
      cheer:(t,k)=>{act({l:2.6,r:2.6,lb:.35,rb:.35,browY:.16,nod:-.08,lx:0,ly:.2},t,.25);for(let i=0;i<(k||3);i++){const a=t+.2+i*.5;act({sq:.86},a-.08,.08);act({hop:.55,sq:1.1},a,.18);act({hop:0},a+.2,.16);act({sq:.88},a+.36,.06);act({sq:1},a+.42,.08)}return t+.3+(k||3)*.5},
      shrug:t=>{act({l:1.15,r:1.15,lb:1.0,rb:1.0,lean:.13,brow:.22,browY:.12,ly:.3,nod:0,sq:.96},t,.3);act({lean:-.05},t+.9,.3);return act({l:.3,r:.3,lb:.25,rb:.25,lid:.66,sq:1},t+1.5,.4)},
      scratch:t=>{act({r:2.35,rb:-1.7,lean:-.12,brow:.2,lx:.6,ly:.7},t,.3);[-1.45,-1.8,-1.45,-1.8].forEach((b,i)=>act({rb:b},t+.35+i*.16,.16));return act({r:.25,rb:.25,lean:0,lx:0,ly:0,brow:0},t+1.1,.3)},
      dizzy:(t,d)=>{act({dizzy:1,l:.6,r:.6,brow:.25,wide:.85,nod:0},t,.3);return act({dizzy:0,wide:1},t+d,.3)},
      slump:t=>{act({sit:1,sq:.93,lid:.62,brow:.28,ly:-.6,lx:.25,l:.12,r:.12,lb:.1,rb:.1,nod:.16,lean:.05},t,.55);return t+.55},
      point:(side,t)=>act(side>0?{r:1.45,rb:.1,lx:1}:{l:1.45,lb:.1,lx:-1},t,.3)});
    return A}

  const pile=(n,p)=>{p=Object.assign({x:0,z:.3,h:n>12?.075:.13,colors:[0xf4ead6,0xe2d3b6]},p);const G=box(1.35,p.h*.9,1.7,Math.min(.045,p.h/2.3)),L=[];for(let i=0;i<n;i++){const col=p.colors[i%p.colors.length],m=clay(S,G,col,0,0,0,.012,'sheet'+n);L.push(actor(m,{x:p.x+(rnd()-.5)*.08,y:.04+p.h*(i+.5),z:p.z,rx:0,ry:(rnd()-.5)*.24,rz:0,sc:1,col},put))}L.h=p.h;return L};
  const beads=(n,p)=>{p=Object.assign({cols:15,gap:.36,x:0,z:1.95,r:.13},p);const G=ball(p.r),L=[];for(let i=0;i<n;i++){const m=clay(S,G,0x5a6da8,0,0,0,.01,'bead'),cl=i%p.cols,rw=Math.floor(i/p.cols);L.push(actor(m,{x:p.x+(cl-(p.cols-1)/2)*p.gap,y:p.r+.02,z:p.z+rw*p.gap*1.6,sc:1,col:0x5a6da8},put))}return L};
  const block=(w,h,col,x,y,z)=>clay(S,box(w,h,2.1,Math.min(.14,h/2.2)),col,x,(y||0)+h/2,z===undefined?-.1:z);
  const shape=(kind,p)=>{p=Object.assign({x:0,y:1,z:.3,col:0x4ade80,sc:1},p);const G=new T.Group();S.add(G);const bar=(w,h,x,y,r)=>{clay(G,box(w,h,.26,.11),p.col,x,y,0,.02).rotation.z=r||0};
    if(kind==='plus'){bar(.28,1.3,0,0);bar(1.3,.28,0,0)}else if(kind==='equals'){bar(1.1,.26,0,.27);bar(1.1,.26,0,-.27)}else if(kind==='tick'){bar(.24,.75,-.27,-.12,.8);bar(.24,1.35,.27,.12,-.6)}else if(kind==='cross'){bar(.26,1.3,0,0,.785);bar(.26,1.3,0,0,-.785)}else if(kind==='slash')bar(.2,1.3,0,0,-.3);else if(kind==='less'){bar(.26,.95,0,.31,-.7);bar(.26,.95,0,-.31,.7)}else if(kind==='more'){bar(.26,.95,0,.31,.7);bar(.26,.95,0,-.31,-.7)}
    return actor(G,{x:p.x,y:p.y,z:p.z,rx:0,ry:0,rz:0,sc:p.sc},put)};

  const clear=()=>{for(let i=lumps.length-1;i>=0;i--){const m=lumps[i];if(m===fl)continue;if(m.userData.own)m.userData.ab.forEach(q=>q.dispose());lumps.splice(i,1)}
    S.children.filter(q=>q!==fl&&(q.isMesh||q.isGroup)).forEach(q=>S.remove(q));Object.keys(cache).forEach(k=>{cache[k].forEach(q=>q.dispose());delete cache[k]});props=[];tracks=[];end=0;sd=7};
  let px=0;
  const frameAt=(t,W,H)=>{const w=W||cv.clientWidth,h=H||cv.clientHeight,pr=R.getPixelRatio();if(!w||!h)return;if(cv.width!==Math.floor(w*pr)||cv.height!==Math.floor(h*pr))R.setSize(w,h,false);
    t=Math.max(0,t);const n=Math.floor(t*o.fps+.001),q=n/o.fps,C=o.cam,dist=Math.max(C.z,(C.wide||4.2)/(.2867*w/h)); // move back until the whole width fits, also in 9:16
    S.fog.near=dist+1.6;S.fog.far=dist+10.6;seek(o.still?t:q);props.forEach(a=>a.apply===put?put(a):a.apply(a.s,n));lumps.forEach((m,i)=>{m.geometry=m.userData.ab[o.still?0:((n+i)&1)]});
    cam.aspect=w/h;cam.position.set(C.x+px*1.2,C.y*Math.sqrt(dist/C.z),dist);cam.lookAt(C.look[0],C.look[1],C.look[2]);cam.updateProjectionMatrix();R.render(S,cam)};
  const calm=window.matchMedia&&matchMedia('(prefers-reduced-motion:reduce)').matches;let t0=0,seen=false,last=-1,on=false,pausedAt=0;
  if(calm)o.still=true;
  const loop=now=>{if(!seen||!on)return;const t=Math.max(0,(now-t0)/1000),n=Math.floor(t*o.fps);if(n!==last){last=n;frameAt(t)}requestAnimationFrame(loop)};
  const play=()=>{t0=performance.now();last=-1;pausedAt=0;if(calm){on=true;frameAt(end+1);return}if(!on){on=true;if(seen)requestAnimationFrame(loop)}};
  if(!o.film){new IntersectionObserver(e=>{const v=e[e.length-1].isIntersecting;if(v===seen)return;seen=v;if(calm){if(v)frameAt(end+1);return}if(v){t0+=pausedAt?performance.now()-pausedAt:0;requestAnimationFrame(loop)}else pausedAt=performance.now()}).observe(cv);
    new ResizeObserver(()=>{if(on)frameAt(calm?end+1:(performance.now()-t0)/1000)}).observe(cv);
    cv.addEventListener('pointermove',e=>{const b=cv.getBoundingClientRect();px=((e.clientX-b.left)/b.width-.5)*2;if(calm)frameAt(end+1)})}
  return{T,scene:S,robot,pile,beads,block,shape,clay,box,ball,rod,to,clear,play,frameAt,length:()=>end}}

/* Ready-made act: one robot checks a pile of n files. found = successes in tries. */
function pileAct(st,n,found,tries){
  st.clear();const ok=found/tries>.5,none=found===0,b=st.robot({x:.1,z:-.35,size:.92}),L=st.pile(n,{x:-2.35}),D=st.beads(tries),h=L.h,per=n===1?1.9:n<=5?.6:n<=10?.32:n<=20?.17:.1,bug=n-1-Math.floor(n*.4);
  let t=.3;b.to({turn:0},0,0);b.look(-1,-.1,t-.2);if(n>12)b.aha(t),t+=.5;b.read(t+.1,per*n+.2);
  for(let k=0;k<n;k++){const s=L[n-1-k],a=t+k*per,q=n===1?.35:Math.min(.3,per*1.6),hold=n===1?1.3:per*.6;
    st.to(s,{x:.1,y:.5,z:1.15,rx:1.0,ry:0,sc:.62},a,q);if(n>1||!ok)st.to(s,{x:2.5,y:.04+h*(k+.5),z:.3,rx:0,sc:1,ry:((k*37)%10-5)*.03},a+q+hold,q)}
  t+=per*n+.45;
  if(n>12){b.dizzy(t-per*n*.45,per*n*.45+.7);t+=.9}
  if(ok){b.aha(t);st.to(L[0],{col:0x4ade80},t,0);st.to(L[0],{y:2.6,z:-.2,rx:1.25,sc:.62},t+.15,.3);b.cheer(t+.3,3);t+=.4}
  else{const s=L[bug];if(none)b.slump(t+.1);else{b.scratch(t);b.shrug(t+1.35);t+=1.2}
    st.to(s,{x:3.05,col:0xff4d4d},t+.7,.3);t+=.4}
  D.forEach((d,i)=>{const a=t+i*.05;st.to(d,{sc:1.35},a,.08);st.to(d,{sc:1,col:i<found?0x4ade80:0xff6b5e},a+.08,.1)});
  st.play();return st.length()}

window.RynautClay={version:'1.0',stage,acts:{pile:pileAct}};
})();
