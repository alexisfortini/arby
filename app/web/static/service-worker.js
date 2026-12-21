/* Arby. Never place private responses, media, navigations or mutations in Cache Storage. */
'use strict';
const PREFIX='rb-public-';
const BUILD='RB_STATIC_BUILD';
const CACHE=PREFIX+BUILD;
const FALLBACK='/static/offline.html';
const STATIC=/^\/static\/(?:(?:vendor\/)?[a-z\d-]+(?:\.min)?\.(?:css|woff2|js)|rb-(?:\d+\.png|mark\.svg))$/;
self.addEventListener('install',event=>{
  event.waitUntil((async()=>{
    const cache=await caches.open(CACHE);
    await cache.addAll([FALLBACK,'/static/rb-mark.svg','/static/rb.css','/static/vendor/dm-sans-latin-standard-normal.woff2','/static/vendor/fraunces-latin-standard-normal.woff2'].map(url=>new Request(url,{credentials:'omit',cache:'reload'})));
    await self.skipWaiting();
  })());
});
self.addEventListener('activate',event=>{
  event.waitUntil((async()=>{
    const keys=await caches.keys();
    await Promise.all(keys.filter(k=>k.startsWith(PREFIX)&&k!==CACHE).map(k=>caches.delete(k)));
    await self.clients.claim();
  })());
});
self.addEventListener('fetch',event=>{
  const req=event.request;
  const url=new URL(req.url);
  if(req.method!=='GET'||url.origin!==self.location.origin||req.headers.has('range'))return;
  if(req.mode==='navigate') {
    if(!url.pathname.startsWith('/static/'))event.respondWith(fetch(req).catch(()=>caches.match(FALLBACK)));
    return;
  }
  if(!STATIC.test(url.pathname)||url.pathname==='/static/service-worker.js'||(url.search&&url.search!=='?v='+BUILD))return;
  event.respondWith((async()=>{
    const cache=await caches.open(CACHE);
    const cached=await cache.match(req);
    // A versioned asset is immutable for this revision. Other public assets
    // use the browser's ordinary HTTP revalidation while online.
    if(cached && url.search==='?v='+BUILD) return cached;
    try {
      const response=await fetch(req);
      if(response.ok&&!response.redirected&&response.type==='basic'&&/\bpublic\b/i.test(response.headers.get('cache-control')||'')) {
        try{await cache.put(req,response.clone());}catch{}
      }
      return response;
    } catch(error){
      const fallback=cached||await cache.match(url.pathname);
      if(fallback)return fallback;
      throw error;
    }
  })());
});
