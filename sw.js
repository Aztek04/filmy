// Appka: vždycky nejdřív zkusí čerstvou verzi z internetu (max 3 s), jinak vezme uloženou.
// Plakáty: z cache, ať se načítají hned.
const C="fv-v2";
self.addEventListener("install",e=>{self.skipWaiting();e.waitUntil(caches.open(C).then(c=>c.addAll(["./","index.html","manifest.webmanifest"]).catch(()=>{})))});
self.addEventListener("activate",e=>e.waitUntil(caches.keys().then(ks=>Promise.all(ks.filter(k=>k!==C&&k!==C+"-img"&&!k.endsWith("-img")).map(k=>caches.delete(k)))).then(()=>self.clients.claim())));
self.addEventListener("fetch",e=>{
 const u=new URL(e.request.url);
 if(e.request.method!=="GET")return;
 if(u.origin===location.origin){
  e.respondWith(caches.open(C).then(async c=>{
   const hit=await c.match(e.request,{ignoreSearch:true});
   const net=fetch(e.request,{cache:"no-cache"}).then(r=>{if(r.ok)c.put(e.request,r.clone());return r});
   if(!hit)return net;
   // filmy: hned z mobilu, čerstvý se stáhnou na pozadí (projeví se při dalším otevření)
   if(u.pathname.endsWith("films.json")){e.waitUntil(net.catch(()=>{}));return hit}
   return Promise.race([net.catch(()=>hit),new Promise(res=>setTimeout(()=>res(hit),1500))])}));
 }else if(u.hostname==="image.tmdb.org"){
  e.respondWith(caches.open("fv-v1-img").then(async c=>{const hit=await c.match(e.request);if(hit)return hit;
   try{const r=await fetch(e.request);if(r.ok||r.type==="opaque")c.put(e.request,r.clone());return r}catch(x){return Response.error()}}));
 }
});
