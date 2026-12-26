/* App shell. Local icons, native dialogs, voice input, and actions shared by every tab. */
(() => {
  'use strict';
  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
  const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({
    '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'
  })[c]);
  const icon = name => `<i data-lucide="${esc(name)}" aria-hidden="true"></i>`;
  function render(root = document) {
    for (const node of $$('i[data-lucide],svg[data-lucide]', root)) {
      const name = node.dataset.lucide;
      if (node.dataset.drawn === name) continue;
      const svg = document.createElementNS('http://www.w3.org/2000/svg','svg');
      for (const attr of node.attributes) svg.setAttribute(attr.name,attr.value);
      const attrs = {viewBox:'0 0 24 24', fill:'none', stroke:'currentColor', 'stroke-width':'1.8',
        'stroke-linecap':'round', 'stroke-linejoin':'round','aria-hidden':'true','data-drawn':name};
      for (const [a,v] of Object.entries(attrs)) svg.setAttribute(a,v);
      svg.innerHTML = window.RB_ICONS[name] || window.RB_ICONS['circle-dot'];
      node.replaceWith(svg);
    }
  }
  window.lucide = {createIcons:render};
  window.renderLucide = () => render();
  window.escapeHtml = esc;
  window.triggerHaptic = () => {};
  render();
  const welcomeArt=$('.auth-pane .chef-produce');
  if (welcomeArt) {
    const drawings=$$('defs > g[id^="produce-"]',welcomeArt);
    const choice=drawings[Math.floor(Math.random()*drawings.length)];
    if (choice) $('use',welcomeArt).setAttribute('href','#'+choice.id);
  }
  for (const t of $$('time[data-clock]')) {
    const value = new Date('2000-01-01T'+t.dataset.clock);
    if (!Number.isNaN(value.getTime())) t.textContent=value.toLocaleTimeString([],{hour:'numeric',minute:'2-digit'});
  }
  const observer = new MutationObserver(changes => {
    for (const change of changes) {
      for (const node of change.addedNodes) if (node.nodeType === 1 && !node.dataset.drawn) {
        if (node.matches('i[data-lucide]')) render(node.parentNode || document);
        else if (node.querySelector('i[data-lucide]')) render(node);
      }
    }
  });
  observer.observe(document.body, {childList:true, subtree:true});

  function showToast(message, type='success', duration=3600, action=null) {
    const toast = document.createElement('div');
    toast.className = 'rb-toast ' + type;
    toast.innerHTML = icon(type === 'error' ? 'circle-alert' : 'check') + `<span>${esc(message)}</span>`;
    if (action) {
      const link = document.createElement(action.url ? 'a' : 'button');
      if (action.url) link.href = action.url;
      link.textContent = action.label;
      link.onclick = () => { toast.remove(); action.run?.(); };
      toast.append(link);
    }
    const host = $('dialog[open] .sheet-content') || $('#toastContainer');
    if (host.id === 'toastContainer') host.replaceChildren(toast);
    else { toast.setAttribute('role','status'); host.prepend(toast); }
    setTimeout(() => toast.remove(), duration);
  }
  window.showToast = showToast;
  function show(id) {
    if (id === 'historySheet' && window.RBAgent?.active) {
      hide();
      window.RBAgent.sidebar();
      return;
    }
    const dialog = document.getElementById(id);
    if (!dialog || dialog.open) return;
    const current = $('dialog[open]');
    if (current) current.close();
    // A focusable close button avoids summoning a phone keyboard on every sheet.
    dialog.showModal();
    dialog.scrollTop = 0;
    $('.sheet-content',dialog)?.scrollTo(0,0);
    if (id==='historySheet') loadChatHistory(dialog);
  }
  // The thread menu and the history sidebar share the same commands. A
  // background chat can be edited without opening it or losing a draft.
  const chatURL = id => '/api/conversations/'+encodeURIComponent(id);
  async function renameConversation(row) {
    const title = prompt('Name this conversation',row.title)?.trim();
    if (!title || title===row.title) return;
    const result = await request(chatURL(row.id),{title},{method:'PATCH'});
    document.dispatchEvent(new CustomEvent('rb-chat-updated',{detail:result}));
    return result.title;
  }
  async function deleteConversation(row) {
    if ($('#chatComposer[aria-busy=true]') && new URLSearchParams(location.search).get('id')===row.id) {
      throw new Error('Wait for this reply or stop it before deleting the chat.');
    }
    if (!confirm('Delete “'+row.title+'”? Your saved kitchen changes will stay.')) return false;
    await request(chatURL(row.id),undefined,{method:'DELETE'});
    const scope = document.body.dataset.account+':'+document.body.dataset.kitchen;
    const draft = 'arby-chat-draft:'+scope+':'+row.id;
    store.remove(draft);
    store.remove(draft+':ingredients');
    store.remove('arby-chat-choices-v2:'+scope+':'+row.id);
    const turn = 'arby-chat-turn:'+scope;
    try { if (JSON.parse(store.get(turn))?.thread===row.id) store.remove(turn); } catch {}
    // A tool's × must not return to a conversation deleted from its sidebar.
    if (agentThread()===row.id) {
      store.remove('arby-tab:'+scope+':/');
      const fresh = 'arby-started-fresh:'+scope;
      try { localStorage.setItem(fresh,String(Date.now())); }
      catch { store.set(fresh,String(Date.now())); }
    }
    document.dispatchEvent(new CustomEvent('rb-chat-deleted',{detail:row.id}));
    return true;
  }
  // History and workspace search load independently. A slow history response
  // must never erase a query or replace a newer session's results.
  let historySession = 0;
  async function loadChatHistory(dialog) {
    const session = ++historySession;
    const list = $('#conversationList',dialog);
    const status = document.createElement('p');
    status.className = 'menu-item muted';
    status.textContent = 'Loading chats…';
    list.replaceChildren(status);
    try {
      const rows = await request('/api/conversations');
      if (!dialog.open || !status.isConnected) return;
      if (!rows.length) { status.textContent = 'Your chats will appear here.'; return; }
      const current = $('#chatWorkspace') && new URLSearchParams(location.search).get('id');
      const entries = rows.map(row => {
        const line = document.createElement('div');
        line.className = 'history-row';
        const item = document.createElement('a');
        item.href = '/chat?id=' + encodeURIComponent(row.id);
        if (row.id===current) item.setAttribute('aria-current','page');
        const pin = document.createElement('button');
        pin.type = 'button';
        pin.className = 'round quiet';
        pin.innerHTML = icon('pin');
        const more = document.createElement('button');
        more.type = 'button';
        more.className = 'round quiet history-more';
        more.innerHTML = icon('ellipsis');
        more.title = 'Chat actions';
        line.append(item,pin,more);
        const change = async (action,trigger=more) => {
          if (pin.disabled) return;
          const index = $$('.history-row',list).indexOf(line);
          pin.disabled = more.disabled = true;
          try {
            await action();
            if (!dialog.open || historySession!==session) return;
            draw();
          } catch (error) { showToast(error.message,'error'); }
          finally {
            pin.disabled = more.disabled = false;
            if (dialog.open && historySession===session && (document.activeElement===dialog || !dialog.contains(document.activeElement))) {
              const links = $$('.history-row a',list);
              const next = links[index] || links.at(-1) || $('.history-new',dialog);
              (trigger.isConnected ? trigger : next).focus();
            }
          }
        };
        pin.onclick = () => change(async()=>{
          const result = await request(chatURL(row.id),{pinned:!row.pinned},{method:'PATCH'});
          row.pinned = result.pinned;
          document.dispatchEvent(new CustomEvent('rb-chat-updated',{detail:result}));
        },pin);
        const wrapper = window.RB.rowActions(line,[
          {label:'Rename',icon:'pen-line',run:()=>change(async()=>{
            const title = await renameConversation(row);
            if (title) row.title = title;
          })},
          {label:'Delete',icon:'trash-2',danger:true,run:()=>change(async()=>{
            if (await deleteConversation(row)) entries.splice(entries.findIndex(entry=>entry.row===row),1);
          })}
        ],more,()=>more.disabled);
        return {row,wrapper,item,pin,more};
      });
      function draw() {
        const content = document.createDocumentFragment();
        for (const pinned of [true,false]) {
          const group = entries.filter(({row}) => Boolean(row.pinned) === pinned);
          if (!group.length) continue;
          const heading = document.createElement('h3');
          heading.textContent = pinned ? 'Pinned' : 'Recent';
          content.append(heading);
          for (const {wrapper,item,pin,more,row} of group) {
            item.textContent = item.title = row.title;
            more.setAttribute('aria-label','Chat actions for '+row.title);
            const label = pinned ? 'Unpin' : 'Pin';
            pin.title = label + ' chat';
            pin.setAttribute('aria-label', label + ' ' + row.title);
            pin.classList.toggle('pinned', pinned);
            content.append(wrapper);
          }
        }
        if (!content.childNodes.length) {
          status.textContent = 'Your chats will appear here.';
          content.append(status);
        }
        list.replaceChildren(content);
      }
      draw();
    } catch (error) { status.textContent = error.message; }
  }
  const sidebar = $('#historySheet');
  if (sidebar) {
    const search = $('#historySearch',sidebar), clear = $('#clearSearch',sidebar);
    const results = $('#kitchenResults',sidebar), status = $('#searchStatus',sidebar);
    const scroller = $('.sheet-content',sidebar);
    const groups = new Map([
      ['Chat',['Chats','message-circle']], ['Recipe',['Recipes','book-open']],
      ['Plan',['Plan','calendar-days']], ['Pantry',['Pantry','carrot']],
      ['Shop',['Shop','shopping-basket']], ['Cook',['Cook','cooking-pot']],
      ['History',['Cooking history','history']], ['Idea',['Ideas','lightbulb']],
      ['Settings',['Settings','settings-2']]
    ]);
    $('.history-search kbd',sidebar).textContent = /Mac|iPhone|iPad/.test(navigator.platform) ? '⌘ K' : 'Ctrl K';
    let delay, pending;
    function resetResults() {
      clearTimeout(delay);
      pending?.abort();
      pending = null;
      status.textContent = '';
      status.classList.remove('sr-only');
      results.replaceChildren();
      results.hidden = true;
      $('#conversationList',sidebar).hidden = false;
      clear.hidden = !search.value;
      scroller.scrollTop = 0;
    }
    function cancelSearch() {
      search.value = '';
      resetResults();
      sidebar.classList.remove('searching');
      if (sidebar.open) $('.history-new',sidebar).focus({preventScroll:true});
    }
    // Never construct links from the user's query or render recipe text as HTML.
    function drawResults(rows,query) {
      const phrase = query.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
      const match = new RegExp('('+phrase+')','iu');
      function highlight(node,text) {
        text.split(match).forEach((part,index)=>{
          if (index%2===0) node.append(part);
          else {
            const mark = document.createElement('mark');
            mark.textContent = part;
            node.append(mark);
          }
        });
      }
      const sections = new Map();
      let count = 0;
      for (const {kind,title,detail,url} of rows) {
        if (!groups.has(kind) || !title || !url?.startsWith('/')) continue;
        const link = document.createElement('a');
        link.href = url;
        if (link.origin!==location.origin || link.username || link.password) continue;
        const [label,symbol] = groups.get(kind);
        if (!sections.has(kind)) {
          const section = document.createElement('section');
          const heading = document.createElement('h3');
          heading.textContent = label;
          section.append(heading);
          sections.set(kind,section);
        }
        link.dataset.kind = kind;
        link.innerHTML = icon(symbol);
        const copy = document.createElement('span');
        const name = document.createElement('strong');
        highlight(name,title);
        copy.append(name);
        if (detail && detail!==title) {
          const context = document.createElement('small');
          highlight(context,detail);
          copy.append(context);
        }
        link.append(copy);
        sections.get(kind).append(link);
        count++;
      }
      results.replaceChildren(...sections.values());
      status.classList.toggle('sr-only',count>0);
      status.textContent = count ? count + (count===1 ? ' result' : ' results') : 'No results';
    }
    function find() {
      sidebar.classList.add('searching');
      resetResults();
      const q = search.value.trim();
      if (!q) return;
      $('#conversationList',sidebar).hidden = true;
      results.hidden = false;
      delay = setTimeout(async()=>{
        const controller = pending = new AbortController();
        status.textContent = 'Searching…';
        try {
          const data = await request('/api/kitchen/search',{q},{signal:controller.signal,cache:'no-store'});
          if (controller===pending && sidebar.open) drawResults(data.results,q);
        } catch (error) {
          if (controller!==pending || !sidebar.open) return;
          status.textContent = 'Search unavailable. ';
          const retry = document.createElement('button');
          retry.className = 'text-action';
          retry.textContent = 'Try again';
          retry.onclick = () => { search.focus(); find(); };
          status.append(retry);
        }
      },180);
    }
    search.addEventListener('focus',()=>{
      if (!sidebar.classList.contains('searching')) find();
    });
    search.addEventListener('input',e=>{
      if (!e.isComposing) find();
    });
    search.addEventListener('compositionend',find);
    clear.onclick = () => { search.value = ''; search.focus(); find(); };
    $('#cancelSearch',sidebar).onclick = cancelSearch;
    results.addEventListener('click',event=>{
      const link = event.target.closest('a');
      if (!link || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      sidebar.close();
      if (link.hash && link.href===location.href) {
        event.preventDefault();
        revealSearchHit();
      }
    });
    document.addEventListener('keydown',event=>{
      if (event.defaultPrevented || event.isComposing || event.altKey || event.shiftKey) return;
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase()==='k') {
        if ($('dialog[open]:not(#historySheet),:popover-open')) return;
        event.preventDefault();
        if (window.RBAgent?.active) { window.RBAgent.sidebar('search'); return; }
        show('historySheet');
        search.focus();
        search.select();
      }
    });
    sidebar.addEventListener('keydown',event=>{
      if (!sidebar.classList.contains('searching') || event.isComposing || event.defaultPrevented ||
          event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) return;
      if (event.key==='Escape') {
        event.preventDefault();
        event.stopPropagation();
        cancelSearch();
        return;
      }
      if (results.hidden || (event.target!==search && !results.contains(event.target))) return;
      const links = $$('a',results);
      if (!links.length) return;
      if (event.key==='Enter' && event.target===search) {
        event.preventDefault();
        links[0].click();
      }
      if (event.key==='ArrowDown' || event.key==='ArrowUp') {
        event.preventDefault();
        const i = links.indexOf(event.target);
        const next = event.key==='ArrowDown' ? links[i+1] : (i===-1 ? links.at(-1) : links[i-1]);
        (next || search).focus({preventScroll:true});
        next?.scrollIntoView({block:'nearest'});
      }
    });
    sidebar.addEventListener('close', () => {
      if (sidebar.open) return;
      historySession++;
      cancelSearch();
      $('#conversationList').replaceChildren();
    });
    // Leave the system back gesture and horizontal scrollers alone.
    let swipe;
    document.addEventListener('touchstart',event=>{
      swipe = null;
      if (event.touches.length !== 1 || event.target.closest('input,textarea,select,button,a,.row-actions,.scroll-x,.ios-scroller,dialog:not(#historySheet)')) return;
      const {clientX:x,clientY:y} = event.touches[0];
      if (sidebar.open || (x >= 24 && x < 68 && !document.querySelector('dialog[open],:popover-open'))) {
        swipe = {x,y,open:sidebar.open};
      }
    },{passive:true});
    document.addEventListener('touchcancel',()=>{swipe=null;},{passive:true});
    document.addEventListener('touchend',event=>{
      const start = swipe;
      swipe = null;
      if (!start || start.open !== sidebar.open) return;
      const dx = event.changedTouches[0].clientX-start.x;
      const dy = event.changedTouches[0].clientY-start.y;
      if (Math.abs(dx)<75 || Math.abs(dx)<2.5*Math.abs(dy)) return;
      if (dx<0 && start.open) sidebar.close();
      if (dx>0 && !start.open) show('historySheet');
    },{passive:true});
  }
  function hide() { $('dialog[open]')?.close(); }
  for (const dialog of $$('dialog.ios-sheet')) {
    dialog.addEventListener('click', e => {
      if (e.target === dialog) {
        const rect = dialog.getBoundingClientRect();
        if (e.clientY < rect.top || e.clientX < rect.left || e.clientX > rect.right || e.clientY > rect.bottom) dialog.close();
      }
    });
    const handle = $('.sheet-top',dialog);
    if (dialog === sidebar) continue;
    let start;
    handle?.addEventListener('touchstart', event => {
      start = event.touches.length === 1 && !event.target.closest('button') ? event.touches[0].clientY : null;
    }, {passive:true});
    handle?.addEventListener('touchmove',event=>{
      if (start==null || event.touches.length!==1 || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
      const distance=Math.max(0,event.touches[0].clientY-start);
      dialog.style.translate='0 '+Math.min(distance,dialog.offsetHeight)+'px';
    },{passive:true});
    const finishDrag = event => {
      if (start==null) return;
      if (event.type==='touchend' && event.changedTouches[0].clientY-start>85) dialog.close();
      else if (dialog.style.translate) dialog.animate([{translate:dialog.style.translate},{translate:'0 0'}],{duration:155,easing:'ease-out'});
      dialog.style.removeProperty('translate');
      start=null;
    };
    handle?.addEventListener('touchend',finishDrag);
    handle?.addEventListener('touchcancel',finishDrag);
    dialog.addEventListener('close',()=>{start=null;dialog.style.removeProperty('translate');});
  }
  async function request(path, data, opts={}) {
    const init = {...opts, headers:{Accept:'application/json', ...opts.headers}};
    if (data !== undefined) {
      if (data instanceof FormData) init.body = data;
      else {
        init.headers['Content-Type'] = 'application/json';
        init.body = JSON.stringify(data);
      }
      init.method ||= 'POST';
    }
    let response;
    try { response = await fetch(path,init); }
    catch (error) {
      if (error.name === 'AbortError') throw error;
      throw new Error('Couldn’t reach Arby. Check your connection and try again.');
    }
    const result = await response.json().catch(() => null);
    if (!response.ok || !result || result.status === 'error') {
      const error = new Error(result?.message || result?.msg || result?.error || 'This didn’t save. Please try again.');
      error.status = response.status;
      throw error;
    }
    return result;
  }
  async function ensureKitchen() {
    if (document.body.dataset.account) return;
    throw new Error('Sign in to open your kitchen.');
  }
  async function submit(button, fn, busy='Saving…', status=null) {
    if (button?.disabled) return;
    const old = button?.innerHTML;
    if (button) {
      button.disabled = true;
      button.setAttribute('aria-busy','true');
      if (busy) button.textContent = busy;
    }
    if (status) status.textContent = '';
    try { return await fn(); }
    catch (error) {
      if (status) { status.textContent = error.message; status.scrollIntoView({block:'nearest'}); }
      else showToast(error.message,'error',5000);
    } finally {
      if (button) {
        button.disabled = false;
        button.removeAttribute('aria-busy');
        if (busy) button.innerHTML = old;
      }
    }
  }
  const store = {
    get(key, fallback=null) { try { return sessionStorage.getItem(key) ?? fallback; } catch { return fallback; } },
    set(key, val) { try { sessionStorage.setItem(key, val); return true; } catch { return false; } },
    remove(key) { try { sessionStorage.removeItem(key); } catch {} }
  };
  // Restore only on an explicit main-tab switch. Deep links and browser Back
  // keep their own destination. Never copy arbitrary query strings into navigation.
  let agentThread = () => '';
  if (document.body.classList.contains('has-nav')) {
    const key = 'arby-tab:' + document.body.dataset.account + ':' + document.body.dataset.kitchen + ':';
    const tab = $('#chatWorkspace') ? '/' : location.pathname;
    const routes = ['/', '/calendar', '/library', '/pantry', '/plan/grocery', '/cooking'];
    const read = name => {
      try {
        const saved = JSON.parse(store.get(key+name));
        if (saved && Date.now()-saved.at < 6*3600000) return saved;
      } catch {}
    };
    agentThread = () => {
      const saved=read('/');
      if (!/^[a-f0-9-]{36}$/.test(saved?.thread)) return '';
      const freshKey = 'arby-started-fresh:'+document.body.dataset.account+':'+document.body.dataset.kitchen;
      let fresh = store.get(freshKey);
      try { fresh = localStorage.getItem(freshKey) || fresh; } catch {}
      return !fresh || Number(fresh)<saved.at ? saved.thread : '';
    };
    const returning = store.get(key+'destination')===tab;
    if (returning && tab==='/' && read('/')) {
      document.body.classList.add('agent-return');
    }
    if (routes.includes(tab)) {
      addEventListener('pagehide',()=>{
        const state = {at:Date.now(), y:window.scrollY};
        if (tab==='/calendar') {
          state.day = $('#planPage')?.dataset.date;
          state.view = $('#planView')?.value;
        }
        if (tab==='/library') state.filterKey = history.state?.filterKey;
        if (tab==='/') {
          state.thread = new URLSearchParams(location.search).get('id');
          state.atEnd = document.documentElement.scrollHeight - window.innerHeight - state.y < 20;
        }
        store.set(key+tab, JSON.stringify(state));
      });
      if (returning) {
        store.remove(key+'destination');
        const saved = read(tab);
        if (tab==='/library' && /^rb-library-[a-z0-9]+$/.test(saved?.filterKey)) {
          history.replaceState({...history.state, filterKey:saved.filterKey}, '');
        }
        const restore = () => {
          if (!saved || !Number.isFinite(saved.y)) return;
          if (tab==='/' && (saved.atEnd || saved.thread!==new URLSearchParams(location.search).get('id'))) return;
          requestAnimationFrame(()=>window.scrollTo({top:saved.y,behavior:'instant'}));
        };
        if (tab==='/') document.addEventListener('rb-chat-ready',restore,{once:true});
        else addEventListener('load',restore,{once:true});
      } else store.remove(key+'destination');
    }
    for (const link of $$('.sidebar-tools a,.close-tool,.kitchen-tool .brand')) {
      link.addEventListener('click', event=>{
        if (event.defaultPrevented || event.button || event.metaKey || event.ctrlKey || event.altKey || event.shiftKey) return;
        const url = new URL(link.href);
        if (url.pathname===tab || !routes.includes(url.pathname)) return;
        const saved = read(url.pathname);
        if (!saved) return;
        store.set(key+'destination',url.pathname);
        if (url.pathname==='/') {
          event.preventDefault();
          const id=agentThread();
          location.assign(id ? '/chat?id='+id : '/chat');
        }
        if (url.pathname==='/calendar' && /^\d{4}-\d{2}-\d{2}$/.test(saved.day)) {
          url.searchParams.set('date',saved.day);
          if (['week','day','3day','work_week','month'].includes(saved.view)) url.searchParams.set('view',saved.view);
          event.preventDefault();
          location.assign(url);
        }
      });
    }
  }
  async function cookNow(recipe) {
    await ensureKitchen();
    const scope=document.body.dataset.account+':'+document.body.dataset.kitchen;
    const item={...recipe, ingredients:recipe.ingredients||[], instructions:recipe.instructions||[]};
    if (!item.name?.trim()) throw new Error('Add a name before you start cooking.');
    if (!store.set('rb-now:'+scope,JSON.stringify(item))) throw new Error('Allow storage in this tab for cooking mode.');
    location.assign('/plan/cook?now=1');
  }
  const noticeKey = () => 'rb-notice-'+document.body.dataset.account+'-'+document.body.dataset.kitchen;
  function done(message, result, url) {
    const entry = {message, token:result?.undo, created:Date.now()};
    if (url) {
      store.set(noticeKey(), JSON.stringify(entry));
      if (url === 'reload') location.reload();
      else location.assign(url);
      return;
    }
    showToast(message,'success',6200,entry.token ? {label:'Undo', run:async () => {
      try { await request('/api/kitchen/undo',{token:entry.token}); done('Change undone.', {}, 'reload'); }
      catch(error){ showToast(error.message,'error'); }
    }} : null);
  }
  try {
    const entry = JSON.parse(store.get(noticeKey()));
    store.remove(noticeKey());
    if (entry && Date.now() - entry.created < 60000) done(entry.message, {undo: entry.token});
  } catch {}

  function dictate(target, button) {
    const field = document.getElementById(target);
    if (!field) return;
    if (activeSpeech) { activeSpeech.stop(); return; }
    if (button.closest('#quickMenu')) {
      hide();
      // The menu goes away. Keep Stop available next to the live transcript.
      button = $('#chatComposer [data-dictate]');
    }
    const Speech = window.SpeechRecognition || window.webkitSpeechRecognition;
    field.focus();
    if (!Speech || !window.isSecureContext) {
      showToast('Use the microphone on your keyboard to dictate here, or type your request.','info',6000);
      return;
    }
    const permissionKey='rb-speech-consent:'+document.body.dataset.account;
    if (store.get(permissionKey)!=='yes' && !speechAllowed) {
      const info=$('#dictationPrivacy');
      $('#allowDictation').onclick=()=>{
        speechAllowed=true;
        store.set(permissionKey,'yes');
        info.close();
        dictate(target,button);
      };
      info.showModal();
      return;
    }
    const recognition = new Speech();
    activeSpeech = recognition;
    speechOwner = field.closest('dialog');
    const from = field.selectionStart ?? field.value.length;
    const to = field.selectionEnd ?? from;
    const left = field.value.slice(0,from), right = field.value.slice(to);
    recognition.interimResults = true;
    recognition.continuous = false;
    recognition.lang = navigator.language || 'en-US';
    const old = button.getAttribute('aria-label');
    function finish(){
      if (activeSpeech !== recognition) return;
      activeSpeech = null;
      speechOwner = null;
      button.setAttribute('aria-pressed','false');
      button.setAttribute('aria-label',old);
      button.innerHTML = icon('mic');
    }
    recognition.onstart = () => {
      button.setAttribute('aria-pressed','true');
      button.setAttribute('aria-label','Stop dictating');
      button.innerHTML = icon('square');
      showToast('Listening… Tap stop when finished.','info');
    };
    recognition.onresult = event => {
      const words = [...event.results].map(r => r[0].transcript).join(' ');
      const value = left + (/\S$/.test(left) ? ' ' : '') + words + (/^\S/.test(right) ? ' ' : '') + right;
      field.value = field.maxLength > 0 ? value.slice(0,field.maxLength) : value;
      field.dispatchEvent(new Event('input',{bubbles:true}));
    };
    recognition.onerror = event => {
      if (event.error !== 'aborted') showToast('Dictation paused. Check microphone access or use your keyboard mic.','info',5500);
      finish();
    };
    recognition.onend = finish;
    try { recognition.start(); }
    catch { finish(); showToast('Use the microphone on your keyboard to dictate.','info'); }
  }
  let activeSpeech, speechOwner, speechAllowed=false;
  document.addEventListener('visibilitychange', () => { if (document.hidden) activeSpeech?.abort(); });
  document.addEventListener('close', e => { if(e.target===speechOwner) activeSpeech?.stop(); }, true);
  document.addEventListener('submit', e => {
    if (e.target.dataset.confirm && !confirm(e.target.dataset.confirm)) {
      e.preventDefault(); e.stopImmediatePropagation();
    }
  }, true);

  const entryForm = $('#quickEntryForm');
  let source = {};
  function addEntry({name='', date=window.localDateISO(), ...payload}={}) {
    if (!entryForm) return;
    source = payload;
    entryForm.reset();
    entryForm.elements.date.value = date;
    entryForm.elements.name.value = name;
    entryForm.elements.name.readOnly = Boolean(payload.starter || payload.recipe_id || payload.recipe);
    entryForm.elements.name.parentNode.querySelector('[data-dictate]').hidden = entryForm.elements.name.readOnly;
    $('details',entryForm).open = false;
    $('.status',entryForm).textContent = '';
    show('quickEntry');
    if (!name) entryForm.elements.name.focus();
  }
  entryForm?.addEventListener('submit', event => {
    event.preventDefault();
    submit(event.submitter, async () => {
      await ensureKitchen();
      const values = Object.fromEntries(new FormData(entryForm));
      if(values.interval==='custom')values.interval=values.interval_days;
      values.is_leftover = entryForm.elements.is_leftover.checked;
      if (!values.notes) delete values.notes;
      const result = await request('/api/kitchen/entry',{...values, ...source});
      RB.activity?.record('plan',values.name || 'Meal plan','Added to plan','/calendar?date='+encodeURIComponent(result.date));
      hide();
      done(result.count === 1 ? 'Added to plan.' : 'Added '+result.count+' entries.',result,
        location.pathname === '/calendar' && values.date === $('#planPage')?.dataset.date ? 'reload' :
        '/calendar?date='+encodeURIComponent(result.date));
    }, 'Adding…', $('.status',entryForm));
  });
  document.addEventListener('click', async event => {
    const el = event.target.closest('a,button');
    if (!el || event.defaultPrevented) return;
    if (el.dataset.reveal) {
      const field=document.getElementById(el.dataset.reveal);
      const visible=field.type==='password';
      field.type=visible?'text':'password';
      el.setAttribute('aria-pressed',String(visible));
      const what=el.dataset.reveal.startsWith('key-')?'key':'password';
      el.setAttribute('aria-label',(visible?'Hide ':'Show ')+what);
      el.innerHTML=visible?icon('eye-off'):icon('eye');
      return;
    }
    if (el.dataset.open) { show(el.dataset.open); return; }
    if (el.hasAttribute('data-close')) { el.closest('dialog')?.close(); return; }
    if (el.dataset.dictate) { dictate(el.dataset.dictate,el); return; }
    if (el.hasAttribute('data-add-entry')) { addEntry({date:el.dataset.date || window.localDateISO()}); return; }
    if (el.hasAttribute('data-shuffle')) {
      const cards = $$('[data-picks] .food-card',el.closest('.inspire'));
      const visible = cards.filter(card => !card.hidden);
      const other = cards.filter(card => card.hidden);
      const next = other.concat(visible);
      if (other.length > 1 && other[0].dataset.shuffled) next.splice(0,0,...next.splice(1,1));
      const list = $('[data-picks]',el.closest('.inspire'));
      next.forEach((card,i) => { displayPick(card, i<3); card.dataset.shuffled = 'yes'; list.append(card); });
      list.scrollLeft = 0;
      return;
    }
    if (el.dataset.bookmark) {
      if (el.dataset.saved) { location.assign('/library/view/'+el.dataset.saved); return; }
      await submit(el, async () => {
        await ensureKitchen();
        const result = await request('/api/kitchen/recipe',{starter:el.dataset.bookmark});
        el.dataset.saved = result.id;
        el.setAttribute('aria-label','Open saved recipe');
        el.classList.add('saved');
        el.innerHTML = icon('bookmark-check');
        el.title='Open saved recipe';
        document.dispatchEvent(new CustomEvent('rb-bookmarked',{detail:{card:el.closest('article'),id:result.id}}));
        showToast(result.exists ? 'Already in recipes.' : 'Saved to recipes.', 'success', 4500, {label:'View',url:'/library/view/'+result.id});
      }, '');
      return;
    }
  });
  $('#copyIssue')?.addEventListener('click', e=>submit(e.currentTarget,async()=>{
    const form=$('#reportForm');
    if(!form.reportValidity()) return;
    await copyText(form.elements.description.value.trim()+'\n\nScreen · '+document.body.dataset.page);
    showToast('Report copied.');
  },'Copying…'));
  $('#reportForm')?.addEventListener('submit', event => {
    event.preventDefault();
    const text = event.target.elements.description.value.trim();
    const address = event.target.dataset.support;
    if (!address) return;
    const body = encodeURIComponent(text+'\n\nScreen: '+document.body.dataset.page);
    location.assign('mailto:'+address+'?subject=Arby%20support&body='+body);
    hide();
  });
  window.openBugModal = () => show('bugReportModal');
  window.toggleAssistantDrawer = () => location.assign('/');
  // Only an explicit handoff prepares a draft. Never put recipe text in a URL.
  window.sendAssistantPrompt = text => {
    const key = 'rb-prompt:'+document.body.dataset.account+':'+document.body.dataset.kitchen;
    const thread=agentThread();
    if (!store.set(key, JSON.stringify({text,thread,at:Date.now()}))) {
      showToast('Allow storage in this tab to open a draft.', 'error');
      return;
    }
    location.assign(thread ? '/chat?id='+thread : '/chat');
  };
  document.addEventListener('click',event=>{
    const link = event.target.closest('[data-ask]');
    if (!link || event.defaultPrevented || event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    window.sendAssistantPrompt(link.dataset.ask);
  });
  function copyText(text) {
    if (navigator.clipboard?.writeText && window.isSecureContext) return navigator.clipboard.writeText(text);
    const field = document.createElement('textarea');
    field.value = text; field.className = 'sr-only';
    ($('dialog[open]') || document.body).append(field);
    field.select();
    const ok = document.execCommand('copy'); field.remove();
    return ok ? Promise.resolve() : Promise.reject(new Error('Select the list text to copy it.'));
  }
  function displayPick(card,visible) {
    card.hidden=!visible;
  }
  // A result may point inside the open page. Reveal it after page scripts
  // have rendered their rows, or after an asynchronous transcript is ready.
  let highlighted, highlightTimer;
  function revealSearchHit() {
    if (highlighted) {
      clearTimeout(highlightTimer);
      highlighted.removeAttribute('data-search-hit');
      highlighted = null;
    }
    if (!location.hash) return;
    const params = new URLSearchParams(location.hash.slice(1));
    const match = (selector,key,value) => $$(selector).find(node=>node.dataset[key]===value);
    let target;
    if (params.has('item')) {
      const id = params.get('item');
      const getRow = () => match('.shop-row,.pantry-row','item',id);
      if (!getRow()) document.dispatchEvent(new CustomEvent('rb-reveal-item',{detail:id}));
      target = getRow();
    } else if (params.has('message')) {
      target = match('#chatMessages [data-message]','message',params.get('message'));
    } else if (params.has('entry')) {
      target = match('[data-schedule]:not([hidden]) [data-entry]','key',params.get('entry'));
    } else if (params.has('history')) {
      target = match('[data-history-entry]','historyEntry',params.get('history'));
      if (target?.hidden) {
        const field = $('#mealHistorySearch');
        field.value = '';
        field.dispatchEvent(new Event('input'));
      }
    } else if (location.pathname==='/ideas' && ['#ideas','#long_term_preferences'].includes(location.hash)) {
      target = document.getElementById(location.hash.slice(1))?.closest('.panel');
    }
    if (!target) return;
    highlighted = target;
    target.setAttribute('data-search-hit','');
    if (!target.hasAttribute('tabindex')) target.tabIndex = -1;
    requestAnimationFrame(()=>{
      if (highlighted!==target || !target.isConnected || $('dialog[open]')) return;
      target.focus({preventScroll:true});
      target.scrollIntoView({block:target.matches('.chat-message')?'start':'center',behavior:'instant'});
    });
    highlightTimer = setTimeout(()=>{
      target.removeAttribute('data-search-hit');
      highlighted = null;
    },3600);
  }
  document.addEventListener($('#chatWorkspace')?'rb-chat-ready':'DOMContentLoaded',revealSearchHit,{once:true});
  window.addEventListener('hashchange',revealSearchHit);
  window.RB = { $, $$, displayPick, icon, esc, request, submit, show, hide, done, ensureKitchen, addEntry, store, copyText, cookNow,
    renameConversation, deleteConversation, revealSearchHit };
  // Cache public assets only. No API data, photos, account pages or cross-origin resources.
  if (!window.webkit?.messageHandlers?.rbPhone && 'serviceWorker' in navigator && window.isSecureContext && !location.pathname.startsWith('/admin')) {
    window.addEventListener('load',()=>navigator.serviceWorker.register('/service-worker.js',{scope:'/'}).catch(()=>{}),{once:true});
  }
  const clearDrafts = () => {
    try {
      for(const key of Object.keys(sessionStorage)){
        if (/^(?:rb-|arby-)/.test(key)) sessionStorage.removeItem(key);
      }
    } catch {}
  };
  // Revoke-other-sessions and unsuccessful requests keep this tab's drafts.
  if(store.get('rb-ending-session')) {
    if(!document.body.dataset.account) clearDrafts();
    store.remove('rb-ending-session');
  }
  document.addEventListener('submit',event=>{
    if(event.defaultPrevented)return;
    const target=new URL(event.target.getAttribute('action')||location.href,location.href);
    if(target.origin===location.origin && ['/logout','/settings/account/delete'].includes(target.pathname)){
      store.set('rb-ending-session','1');
    }
  });
  const savedDraft=$('#clearRecipeDraft');
  if(savedDraft)store.remove(['arby-recipe-draft',savedDraft.dataset.record,document.body.dataset.account,document.body.dataset.kitchen].join(':'));
  for(const interval of $$('select[name=interval]')){
    const custom=interval.form.elements.interval_days;
    if(!custom) continue;
    interval.onchange=()=>{
      custom.disabled=interval.value!=='custom';
      custom.closest('label').hidden=custom.disabled;
    };
    interval.form.addEventListener('reset',()=>{custom.disabled=true;custom.closest('label').hidden=true;});
  }
  const repeatForm=$('#repeatForm');
  if(repeatForm){
    const showName = ()=>{
      const custom=!repeatForm.elements.recipe_id.value;
      $('#newName').hidden=!custom;
      repeatForm.elements.name.required=custom;
    };
    repeatForm.elements.recipe_id.onchange=showName;
    showName();
  }
  $('[data-navigate-back]')?.addEventListener('click',()=>history.back());
  // New private links keep their secret after #. It never enters the initial
  // HTTP request. Require a deliberate POST for both reset and membership.
  const linkData = new URLSearchParams(location.hash.slice(1));
  function clearPrivateLink() { window.history.replaceState(null,'',location.pathname); }
  if(location.pathname==='/reset-password') {
    const token = $('input[name=token]');
    if(token){
      token.value=linkData.get('token') || token.value;
      clearPrivateLink();
      if(!token.value) location.replace('/forgot-password');
    }
  }
  if(location.pathname==='/login' && linkData.has('invite')){
    const invite = linkData.get('invite');
    const next = $('input[name=next]');
    if(next && /^[A-Za-z0-9_-]{40,64}$/.test(invite)) {
      next.value='/household#invite='+invite;
      const tip=document.createElement('p');
      tip.className='notice';
      tip.textContent='Sign in with the invited email to review your kitchen invitation.';
      next.before(tip);
    }
    clearPrivateLink();
  }
  const inviteForm=$('#acceptInvitation');
  if(inviteForm){
    const token=inviteForm.elements.token;
    token.value=linkData.get('invite') || token.value;
    if(token.value){
      clearPrivateLink();
      inviteForm.hidden=false;
      const info=$('[role=status]',inviteForm);
      request('/api/household/invitation',{token:token.value}).then(data=>{
        if(data.error)throw new Error(data.error);
        $('h2',inviteForm).textContent='Join '+data.name+'?';
        info.textContent=(data.role==='editor'?'As an editor, you can change shared items. ':'As a viewer, you can see shared items without changing them. ')+'Your personal kitchen will stay separate.';
        $('button',inviteForm).disabled=false;
      }).catch(e=>{info.textContent=e.message; $('button',inviteForm).hidden=true;});
    }
  }
  $('#inviteLink')?.addEventListener('click',e=>e.target.select());
  $('#copyInvite')?.addEventListener('click',e=>submit(e.currentTarget,async()=>{
    await copyText($('#inviteLink').value);
    showToast('Invitation copied.');
  },'Copying…'));
  const revealHelp = ()=>{
    if (!location.hash || !$('.help-questions')) return;
    const item=document.getElementById(location.hash.slice(1));
    if (item?.matches('.help-questions details')) item.open=true;
  };
  revealHelp();
  window.addEventListener('hashchange',revealHelp);
  const vp = window.visualViewport;
  let keyboardFrame = 0;
  let restingHeight = window.innerHeight;
  let restingWidth = window.innerWidth;
  function updateViewport() {
    keyboardFrame = 0;
    if (vp && vp.scale !== 1) return;
    const editing = document.activeElement?.matches('textarea,input:not([type=checkbox],[type=radio],[type=button]),[contenteditable=true]');
    const visible = vp?.height ?? window.innerHeight;
    if (Math.abs(window.innerWidth - restingWidth) > 36) {
      restingWidth = window.innerWidth;
      restingHeight = window.innerHeight;
    }
    // Safari can overlay the keyboard. The native shell can instead resize
    // its entire web view. Apply an inset only to the obscured portion.
    const obscured = Math.max(0, window.innerHeight - visible - (vp?.offsetTop || 0));
    const active = !!editing && (obscured > 64 || restingHeight - visible > 100);
    if (!editing) restingHeight = window.innerHeight;
    const style = document.documentElement.style;
    document.body.classList.toggle('keyboard', active);
    style.setProperty('--viewport', Math.round(visible)+'px');
    style.setProperty('--pan-top', active ? Math.round(vp?.offsetTop || 0)+'px' : '0px');
    style.setProperty('--keyboard-inset', active ? Math.round(obscured)+'px' : '0px');
  }
  const keyboard = () => {
    if (!keyboardFrame) keyboardFrame = requestAnimationFrame(updateViewport);
  };
  vp?.addEventListener('resize', keyboard, {passive:true});
  vp?.addEventListener('scroll', keyboard, {passive:true});
  addEventListener('resize', keyboard, {passive:true});
  document.addEventListener('focusin', keyboard);
  document.addEventListener('focusout', keyboard);
  updateViewport();
  window.addEventListener('pageshow', event => {
    if (event.persisted && document.body.dataset.account) location.reload();
  });
})();

// Keep one-tap additions compact while allowing multi-line pasted lists.
for(const input of document.querySelectorAll('.quick-line textarea')) {
  const resize = () => {
    input.style.height = 'auto';
    input.style.height = Math.max(44,Math.min(190,input.scrollHeight+2))+'px';
  };
  input.addEventListener('input',resize);
  input.addEventListener('keydown',event=>{
    if(event.key==='Enter' && !event.isComposing && !event.shiftKey && !event.ctrlKey) {
      event.preventDefault();input.form.requestSubmit(input.form.querySelector('[type=submit]'));
    }
  });
}


// The iOS target exposes a single, origin-checked handler. In Safari the same
// kitchen and import forms remain available, without native-only controls.
(() => {
  const channel=window.webkit?.messageHandlers?.rbPhone;
  if(!channel || window.top!==window) return;
  const { $, $$, request, ensureKitchen, hide, submit } = RB;
  const send=(action,extra={})=>channel.postMessage({action,scope:document.body.dataset.scope||'',...extra});
  window.triggerHaptic=()=>send('selection');
  document.addEventListener('click',e=>{
    if (e.isTrusted && e.target.closest('.sidebar-tools a:not([aria-current]),.close-tool,.effort-options label,[data-theme-toggle],[data-glow-toggle]')) window.triggerHaptic();
  });
  window.print=()=>send('print');
  if(!navigator.share) {
    Object.defineProperty(navigator,'share',{configurable:true,value:async data=>{
      if(!data.text)throw Error('Choose something to share.');
      send('share',{text:data.text});
    }});
  }
  window.RBPhone={
    timer: navigator.userAgent.includes('RBTimer/1') ? (action,end) => {
      if (['timerAlert','timerCancel','timerStatus'].includes(action)) send(action,{end});
    } : null,
    async prepare() {await ensureKitchen();return true;},
    receive(data) {
      if(!data || typeof data.text!=='string' || !data.text.trim()) return false;
      const field=data.kind==='receipt' ? $('#pantryList') :
        data.kind==='link' ? $('#recipeImportForm input[name=url]') :
        data.kind==='text' ? $('#importText') : null;
      if(!field || field.disabled || (field.maxLength>0 && data.text.length>field.maxLength)) return false;
      if(field.value && !confirm('Replace the current text with the item you chose?')) return false;
      field.value=data.text;
      field.dispatchEvent(new Event('input',{bubbles:true}));
      field.scrollIntoView({block:'center'});
      showToast('Review before continuing.');
      return true;
    },
    async checklist(period, edits) {
      try {
        const result=await request('/api/kitchen/offline?days='+encodeURIComponent(period),edits||undefined);
        return JSON.stringify(result);
      } catch(error) {
        return JSON.stringify({error:error.message});
      }
    }
  };
  for(const button of $$('[data-phone]')){
    const action=button.dataset.phone;
    if(action==='storeLab' && !navigator.userAgent.includes('RBStoreLab/'))continue;
    button.hidden=false;
    button.addEventListener('click',()=>submit(button,async()=>{
      if(['recipe','receipt','offline'].includes(action)) await ensureKitchen();
      hide();
      send(action,{period:$('#period')?.value||''});
    },''));
  }
  const ready=()=>send('ready',{guest:document.body.classList.contains('guest-mode')});
  document.addEventListener('DOMContentLoaded',ready);
  document.addEventListener('rb-guest',ready);
})();
