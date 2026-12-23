/* Per-kitchen timers stay in this tab. Native alerts receive only the deadline. */
(() => {
  'use strict';
  const { $, show, store, icon, request } = RB;
  const bar = $('#kitchenTimer');
  if (!bar) return;
  const control = $('#timerStop'), display = $('#remainingTime'), resume = $('#resumeCooking');
  const timerLink = $('#playerTimers'), dismiss = $('#hidePlayer');
  const title = $('#playerDish'), subtitle = $('#playerStep'), timerName = $('#playerTimerName');
  const instantLink = $('#resumeInstant');
  const cookingControls = !!$('#cookingPage');
  const scope = document.body.dataset.account + ':' + document.body.dataset.kitchen;
  const key = 'rb-timer:' + scope;
  const sessionKey = 'rb-cook:' + scope;
  const native = window.RBPhone?.timer;
  const onAgent = !!$('#chatWorkspace');
  const activityKey = 'arby-activity:' + scope;
  const hiddenKey = sessionKey + ':hidden';
  const destinations = {
    plan:['calendar-days','/calendar'],
    recipe:['book-open','/library'],
    pantry:['carrot','/pantry'],
    shop:['shopping-basket','/plan/grocery']
  };
  let activity, activityExpiry;
  const sessionIdentity = value => JSON.stringify([value?.source, value?.version, value?.name]);
  function readActivity() {
    try {
      const saved = JSON.parse(store.get(activityKey));
      if (!saved || !Object.hasOwn(destinations,saved.kind) || saved.until <= Date.now()) return null;
      if (typeof saved.title !== 'string' || typeof saved.detail !== 'string') return null;
      const [,path] = destinations[saved.kind];
      const url = new URL(saved.href, location.origin);
      return url.origin===location.origin && (url.pathname===path ||
        (saved.kind==='recipe' && url.pathname.startsWith('/library/view/'))) ? saved : null;
    } catch { return null; }
  }
  function restoreActivity() {
    clearTimeout(activityExpiry);
    activity = readActivity();
    if (activity) activityExpiry = setTimeout(()=>{
      activity=null;
      store.remove(activityKey);
      render();
    }, activity.until-Date.now());
  }
  RB.activity = {
    record(kind,title,detail,href,seconds=16) {
      if (!Object.hasOwn(destinations,kind)) return;
      const limit = Math.max(1, Math.min(900,seconds));
      store.set(activityKey, JSON.stringify({kind,title:String(title).slice(0,120),
        detail:String(detail).slice(0,100),href,until:Date.now()+limit*1000}));
      restoreActivity();
      render();
    },
    clear(){
      store.remove(activityKey);
      restoreActivity();
      if (onAgent) validateSession();
      else render();
    },
    refresh(){
      restoreActivity();
      if (onAgent) validateSession();
      else render();
    }
  };
  const maximum = (1440*60 + 59) * 1000;
  const clampLabel = text => Array.from(String(text || '').trim()).slice(0,60).join('');
  let timers = [], listener, task, session, returning = false;
  const clock = item => item.paused || Math.max(0,item.end-Date.now());
  const format = ms => {
    const seconds = Math.ceil(ms / 1000);
    return [Math.floor(seconds/60),seconds%60].map(n => String(n).padStart(2,'0')).join(':');
  };
  function instantVersion(recipe) {
    const value=JSON.stringify([recipe.name,recipe.servings,recipe.ingredients,recipe.instructions]);
    let hash=2166136261;
    for (let i=0;i<value.length;i++) hash=Math.imul(hash^value.charCodeAt(i),16777619);
    return String(hash>>>0);
  }
  function target(source) {
    if (source?.hub) return '/cooking#timers';
    if (source?.now) {
      try {
        const recipe = JSON.parse(store.get('rb-now:'+scope));
        if (recipe && (!source.recipe || source.recipe===recipe.name) && (!source.version || source.version===instantVersion(recipe))) return '/plan/cook?now=1';
      } catch {}
      return '/cooking#timers';
    }
    if (/^\d{4}-\d\d-\d\d$/.test(source?.date) && typeof source.key==='string' && source.key.length<=60)
      return '/plan/cook?' + new URLSearchParams({date:source.date,key:source.key});
    return '/cooking#timers';
  }
  // Only a bookmark. The instant recipe or the current plan remains authoritative.
  // In particular, never use an arbitrary URL from session storage as a link.
  function readSession() {
    if (document.body.dataset.role==='viewer') return;
    try {
      const saved=JSON.parse(store.get(sessionKey));
      if (!saved || typeof saved.name!=='string' || !saved.name.trim() ||
          !Number.isSafeInteger(saved.step) || saved.step<0 ||
          !Number.isSafeInteger(saved.total) || saved.step>=Math.max(1,saved.total)) return;
      const href=target(saved.source);
      if (href==='/cooking#timers') return;
      const hub=$('#cookingHub');
      if (hub && !saved.source.now) {
        const item=[...hub.querySelectorAll('[data-cook-version]')].find(link=>link.getAttribute('href')===href);
        if (!item || item.dataset.cookVersion!==saved.version) {
          store.remove(sessionKey);
          return;
        }
      }
      return {...saved,href};
    } catch {}
  }
  async function validateSession() {
    const saved = readSession();
    if (!onAgent || !saved || saved.source.now) {
      session=saved;
      render();
      return;
    }
    try {
      const state=await request('/api/plan/cook/session?' + new URLSearchParams({
        date:saved.source.date,key:saved.source.key
      }));
      if (sessionIdentity(saved)!==sessionIdentity(readSession())) return;
      session=state.version===saved.version ? saved : null;
      if (!session) store.remove(sessionKey);
      render();
    } catch {
      // Leave the bookmark available offline through Cook. Keep the Agent
      // display limited to timers and activities we can verify.
      session=null;
      render();
    }
  }
  RB.cookSession={
    instantVersion,
    read:readSession,
    save(value) {
      if (store.get(hiddenKey)!==sessionIdentity(value)) store.remove(hiddenKey);
      store.set(sessionKey,JSON.stringify(value));
    },
    finish(source) {
      const href=target(source);
      if (readSession()?.href===href) store.remove(sessionKey);
      // A timer can outlive the steps it was started from.
      for (const item of timers) if (target(item.source)===href) item.source={hub:true};
      persist();
    }
  };
  dismiss.onclick=()=>{
    if (session && store.get(hiddenKey)!==sessionIdentity(session)) {
      const identity=sessionIdentity(session);
      store.set(hiddenKey,identity);
      render();
      showToast('Cooking shortcut hidden.','info',5000,{label:'Undo',run:()=>{
        if (store.get(hiddenKey)===identity) store.remove(hiddenKey);
        render();
      }});
    } else {
      store.remove(activityKey);
      restoreActivity();
      render();
    }
  };
  function text(node,value) {
    if (node.textContent!==value) node.textContent=value;
  }
  function player(first) {
    const current = session && store.get(hiddenKey)!==sessionIdentity(session) ? session : null;
    const recent = onAgent && activity;
    bar.hidden=cookingControls || (!current && !first && !recent);
    document.body.classList.toggle('has-player',!bar.hidden);
    if (bar.hidden) return;
    bar.classList.toggle('done',!!first?.finished);
    bar.classList.toggle('has-timer',!!first);
    bar.classList.toggle('with-dish',!!current);
    const symbol=first?'timer':current?'cooking-pot':destinations[recent.kind][0];
    const badge=$('#activityIcon');
    if (badge.dataset.symbol!==symbol) {
      badge.dataset.symbol=symbol;
      badge.innerHTML=icon(symbol);
    }
    resume.href=first ? target(first.source) : (current?.href || recent.href);
    const more=timers.length>1?' +'+(timers.length-1):'';
    const detail=current?.total && current.view==='step'?'Step '+(current.step+1)+' of '+current.total:'Overview';
    text(title,first?.name || current?.name || recent.title);
    text(subtitle,first ? (first.paused?'Paused':more?'Timers'+more:'') : current ? detail : recent.detail);
    text($('#playerIntent'),first?(resume.hash==='#timers'?'Open timers':'Return to cooking'):current?'Resume':'Open');
    timerLink.hidden=!first;
    control.hidden=!first || !!current;
    dismiss.hidden=!!first;
    if (first) {
      text(display,first.finished?'Time’s up':format(clock(first)));
      text(timerName,'');
      text(control,first.finished?'Dismiss':'Cancel');
      control.setAttribute('aria-label',control.textContent+' '+first.name);
      control.onclick=()=>cancel(first);
    }
  }
  function persist() {
    if (!timers.length) store.remove(key);
    else if (!store.set(key,JSON.stringify(timers.map(({name,end,source,paused,finished,alert}) =>
      ({name,end,source,paused,finished,resumeAlert:!!paused && alert==='set'}))))) {
      showToast('Keep this page open. Tab storage is unavailable.','info');
    }
  }
  // Keep deadlines unique even when several timers would finish in the same
  // millisecond. The iPhone bridge keys its private local alerts by deadline.
  function uniqueEnd(value) {
    while(timers.some(timer=>timer.end===value)) value++;
    return value;
  }
  function setAlert(item,enabled) {
    if (!native || !item.end || clock(item)<=0) return;
    item.alert=enabled?'waiting':'idle';
    native(enabled?'timerAlert':'timerCancel',item.end);
    if (enabled) {
      const stamp=item.end;
      setTimeout(()=>{
        if(item.end===stamp && item.alert==='waiting' && timers.includes(item)) {
          item.alert='failed';
          render();
        }
      },30000);
    }
    render();
  }
  if (native) window.RBPhone.timerResult = (end,state) => {
    const item = timers.find(timer => timer.end===end && end>Date.now());
    if (!item || !['set','denied','failed'].includes(state)) return;
    item.alert=state;
    render();
  };
  function cancel(item) {
    if (!timers.includes(item)) return;
    if (item.end && native) native('timerCancel',item.end);
    timers=timers.filter(other=>other!==item);
    persist();
    render();
    if (!item.finished) showToast(item.name+' canceled.','info',5500,{label:'Undo',run:()=>{
      item.end=item.paused?0:uniqueEnd(item.end);
      timers.push(item);
      if(item.alert==='set' && item.end) setAlert(item,true);
      persist();
      render();
    }});
  }
  function change(item,extra=0) {
    if (!timers.includes(item) || (item.finished && !extra)) return;
    const left = clock(item);
    if (!extra && !left) return;
    if (left+extra>maximum) {
      showToast('Timers can run up to 24 hours.','info');
      return;
    }
    const wasActive = !!item.end;
    if (wasActive && native) native('timerCancel',item.end);
    const enabled = item.alert==='set';
    if (!enabled) item.alert='idle';
    item.finished=false;
    item.paused=(!extra && wasActive || extra && !wasActive)?left+extra:0;
    item.end=item.paused?0:uniqueEnd(Date.now()+left+extra);
    if (enabled && item.end) setAlert(item,true);
    persist();
    render();
  }
  function render() {
    clearTimeout(task);
    if (document.hidden || returning) return;
    const now=Date.now(), expired=[];
    let delay=Infinity;
    for(const item of timers) {
      if (item.paused) continue;
      if (item.end<=now) {
        if (!item.finished) expired.push(item.name);
        item.finished=true;
        item.alert='idle';
      } else delay=Math.min(delay,(item.end-now-1)%1000+1);
    }
    if(expired.length) {
      persist();
      showToast('Time’s up · '+expired.join(', '),'info',15000);
      document.dispatchEvent(new CustomEvent('arby:timers-finished',{detail:expired}));
    }
    // Keep timer cards in creation order to avoid moving controls during
    // a tap. The compact banner always shows the next alarm or a finished one.
    const first=timers.reduce((soon,item)=>!soon || (!item.paused && (soon.paused || item.end<soon.end))?item:soon,null);
    player(first);
    if (listener) listener(timers,first);
    if(Number.isFinite(delay)) task=setTimeout(render,Math.max(100,delay+8));
  }
  function restore() {
    const saved=readSession();
    session=onAgent && saved && !saved.source.now ? null : saved;
    restoreActivity();
    if (instantLink) {
      instantLink.hidden=true;
      try {
        const recipe=JSON.parse(store.get('rb-now:'+scope));
        if (document.body.dataset.role!=='viewer' && typeof recipe?.name==='string' && recipe.name.trim()) {
          $('small',instantLink).textContent=recipe.name;
          instantLink.hidden=false;
        }
      } catch {}
    }
    timers=[];
    try {
      let raw=JSON.parse(store.get(key));
      // Preserve an in-flight timer from the previous beta.
      if (Number.isSafeInteger(raw)) {
        raw=[{end:raw,source:JSON.parse(store.get(key+':source','{}'))}];
        store.remove(key+':source');
      }
      for (const item of Array.isArray(raw)?raw:[]) {
        if (!item || typeof item!=='object') continue;
        const {end,paused,source,name,finished,resumeAlert}=item;
        const label=clampLabel(name)||'Kitchen timer';
        if (Number.isSafeInteger(paused) && paused>0 && paused<=maximum) {
          timers.push({name:label,end:0,source,paused,finished:false,alert:resumeAlert?'set':'idle'});
        } else if (Number.isSafeInteger(end) && end>=Date.now()-86400000 && end<=Date.now()+maximum) {
          const deadline=uniqueEnd(end);
          timers.push({name:label,end:deadline,source,paused:0,finished:!!finished && end<=Date.now(),alert:'idle'});
          if (native && deadline>Date.now()) native('timerStatus',deadline);
        }
      }
    } catch {}
    persist();
    if (onAgent) validateSession();
    else render();
  }
  RB.timer={
    get running() {return timers.some(item=>item.end>Date.now());},
    start(seconds,source,name) {
      if (!Number.isInteger(seconds) || seconds<1 || seconds*1000>maximum) return;
      const base=clampLabel(name)||'Kitchen timer';
      let label=base, serial=1;
      while(timers.some(item=>item.name===label)) {
        const suffix=' ('+(++serial)+')';
        label=Array.from(base).slice(0,60-suffix.length).join('')+suffix;
      }
      const item={name:label,end:uniqueEnd(Date.now()+seconds*1000),source,paused:0,finished:false,alert:'idle'};
      timers.push(item);
      persist();
      render();
      return item;
    },
    cancel,
    toggle(item) { change(item); },
    extend(item) { change(item,60000); },
    rename(item,name) { item.name=clampLabel(name)||item.name;persist();render(); },
    setAlert,
    time(item) { return format(clock(item)); },
    subscribe(handler) { listener=handler;render(); }
  };
  resume.addEventListener('click',event=>{
    if (resume.getAttribute('href')!=='/cooking#timers' || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    show('timerSheet');
  });
  document.addEventListener('visibilitychange',()=>{if(!returning){if (onAgent && !document.hidden) validateSession(); else render();}});
  window.addEventListener('pagehide',()=>{returning=true;clearTimeout(task);});
  window.addEventListener('pageshow',event=>{if(event.persisted || returning){returning=false;restore();}});
  // Deferred scripts run after the markup is ready. Load before cook.js can
  // retire a completed meal so unrelated timers are kept intact.
  restore();
})();
