/* Per-kitchen timers stay in this tab. Native alerts receive only the deadline. */
(() => {
  'use strict';
  const { $, show, store } = RB;
  const bar = $('#kitchenTimer');
  if (!bar) return;
  const control = $('#timerStop'), display = $('#remainingTime'), resume = $('#resumeCooking');
  const instantLink = $('#resumeInstant');
  const cookingControls = !!$('#cookingPage');
  const scope = document.body.dataset.account + ':' + document.body.dataset.kitchen;
  const key = 'rb-timer:' + scope;
  const native = window.RBPhone?.timer;
  const maximum = (1440*60 + 59) * 1000;
  const clampLabel = text => Array.from(String(text || '').trim()).slice(0,60).join('');
  let timers = [], listener, task, returning = false;
  const clock = item => item.paused || Math.max(0,item.end-Date.now());
  const format = ms => {
    const seconds = Math.ceil(ms / 1000);
    return [Math.floor(seconds/60),seconds%60].map(n => String(n).padStart(2,'0')).join(':');
  };
  function target(source) {
    if (source?.hub) return '/cooking#timers';
    if (source?.now) {
      try {
        const recipe = JSON.parse(store.get('rb-now:'+scope));
        if (recipe && (!source.recipe || source.recipe===recipe.name)) return '/plan/cook?now=1';
      } catch {}
      return '/plan/cook#timers';
    }
    if (/^\d{4}-\d\d-\d\d$/.test(source?.date) && typeof source.key==='string' && source.key.length<=60)
      return '/plan/cook?' + new URLSearchParams({date:source.date,key:source.key});
    return '/plan/cook';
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
    bar.hidden = cookingControls || !first;
    if(!bar.hidden) {
      bar.classList.toggle('done',first.finished);
      const more=timers.length>1?' +'+(timers.length-1):'';
      $('span',resume).textContent=first.name+more;
      resume.href=target(first.source);
      display.textContent=first.finished?'Time’s up':(first.paused?'Paused ':'')+format(clock(first));
      control.textContent=first.finished?'Dismiss':'Cancel';
      control.setAttribute('aria-label',control.textContent+' '+first.name);
      control.onclick=()=>cancel(first);
    }
    if (listener) listener(timers,first);
    if(Number.isFinite(delay)) task=setTimeout(render,Math.max(100,delay+8));
  }
  function restore() {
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
    render();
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
  document.addEventListener('visibilitychange',()=>{if(!returning)render();});
  window.addEventListener('pagehide',()=>{returning=true;clearTimeout(task);});
  window.addEventListener('pageshow',event=>{if(event.persisted || returning){returning=false;restore();}});
  document.addEventListener('DOMContentLoaded',restore,{once:true});
})();
