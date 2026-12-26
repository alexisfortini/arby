/* iPhone progressive enhancement. Keep the regular controls usable until a
 * compatible native host has decoded this document's state and acknowledged it. */
(() => {
  const channel = window.webkit?.messageHandlers?.rbPhone;
  if (!channel || !window.RBPhone || window !== top || !navigator.userAgent.includes('RBAgent/1')) return;
  const { $, $$, show, request, renameConversation, deleteConversation } = RB;
  const page = crypto.randomUUID();
  const body = document.body;
  const root = $('#chatWorkspace'), input = $('#chatInput'), model = $('#chatModel'), effort = $('#chatEffort');
  const ready = () => !root || (root.dataset.ready === 'true' && input && model && effort);
  const emit = (kind, data={}) => channel.postMessage({action:'agent', scope:body.dataset.scope || '', page, kind, ...data});
  const thread = () => root ? new URLSearchParams(location.search).get('id') || '' : '';
  const modal = () => !!$('dialog[open]');
  const webComposer = () => !!$('#chatComposer [data-dictate][aria-pressed=true]') ||
    !!root?.classList.contains('voicing') || !!root?.classList.contains('editing');
  let active = false, revision = 0, last = '', pending = false;
  let history = new Map();
  const destinations = new Map();
  let searching;
  function clearSearch() {
    searching?.abort();
    searching = null;
    destinations.clear();
  }
  async function search(query) {
    clearSearch();
    const q = query.trim();
    if (!q || [...q].length > 120) return [];
    const controller = searching = new AbortController();
    const {results} = await request('/api/kitchen/search',{q},{signal:controller.signal,cache:'no-store'});
    if (!active || searching !== controller) return [];
    const hits = [];
    for (const {id,kind,title,detail,url} of results) {
      if (!url?.startsWith('/') || destinations.has(id)) continue;
      const target = new URL(url, location.origin);
      if (target.origin !== location.origin || target.username || target.password) continue;
      destinations.set(id, target.href);
      hits.push({id,kind,title,detail});
    }
    return hits;
  }
  function sync(force=false) {
    if (!ready()) return;
    const state = {
      revision, text:input?.value || '', thread:thread(),
      placeholder:input?.placeholder || '', model:model?.value || '',
      modelLabel:$('#engineLabel')?.textContent || '', effort:effort?.value || '',
      models:[...(model?.options || [])].filter(o=>!o.hidden && !o.disabled).map(o=>({
        id:o.value, name:o.textContent.trim(), provider:o.dataset.provider || '', supportsEffort:o.dataset.effort === '1'
      })),
      efforts:[...(effort?.options || [])].map(o=>o.value),
      initial:$('.ios-navbar .avatar')?.firstChild?.nodeValue?.trim().slice(0,1) || '',
      tool:$('.sidebar-tools [aria-current] span')?.textContent || '',
      busy:!!input?.readOnly, canStop:!!root && !$('#stopChat').hidden,
      ingredients:!!root && !$('#fromIngredients').hidden, voiceAvailable:!!window.ArbyVoice,
      workspace:!!root, chatting:body.classList.contains('chatting'),
      dark:document.documentElement.dataset.theme === 'dark', modal:modal(), webComposer:webComposer()
    };
    const key = JSON.stringify(state);
    if (force || key !== last) {
      last = key;
      emit('state',{state});
    }
  }
  function schedule() {
    if (pending) return;
    pending = true;
    queueMicrotask(()=>{ pending = false; sync(); });
  }
  const observer = new MutationObserver(schedule);
  for (const node of [body,document.documentElement,root,input,...$$('dialog'),$('#fromIngredients'),
    $('#stopChat'),$('#chatComposer [data-dictate]')]) {
    if (node) observer.observe(node,{attributes:true,attributeFilter:['data-theme','class','hidden','open',
      'readonly','aria-pressed','placeholder','data-ready']});
  }
  for (const node of [model, $('#engineLabel')]) {
    if (node) observer.observe(node,{childList:true,subtree:true,attributes:true,characterData:true});
  }
  for (const name of ['rb-composer-change','rb-chat-ready','rb-guest','input','change']) {
    document.addEventListener(name,schedule);
  }
  document.addEventListener('DOMContentLoaded', ()=>sync(true));
  window.addEventListener('pageshow', e=>{
    if (!e.persisted) return;
    deactivate();
    channel.postMessage({action:'ready',scope:body.dataset.scope || '',guest:body.classList.contains('guest-mode')});
    sync(true);
  });
  function deactivate() {
    active = false;
    history.clear();
    clearSearch();
    body.classList.remove('native-agent','native-typing');
    body.style.removeProperty('--native-height');
  }
  window.addEventListener('pagehide',deactivate);
  document.addEventListener('pointerdown', () => {
    if (active && body.classList.contains('native-typing')) emit('blur');
  }, {passive:true,capture:true});

  function change(select, value) {
    const option = [...select.options].find(o=>o.value === value && !o.disabled && !o.hidden);
    if (!option || input.readOnly) return;
    select.value = value;
    select.dispatchEvent(new Event('change',{bubbles:true}));
  }
  function edit(value, version) {
    if (!input || input.readOnly || value.length > input.maxLength || version < revision) return false;
    revision = version;
    if (input.value !== value) {
      input.value = value;
      input.dispatchEvent(new Event('input',{bubbles:true}));
    }
    return true;
  }
  async function list() {
    const rows = await request('/api/conversations');
    history = new Map(rows.map(r=>[r.id,r]));
    return rows.map(({id,title,pinned})=>({id,title:title || 'New chat',pinned:!!pinned}));
  }
  async function perform(token,action,value,version,target) {
    if (page !== token || !ready()) return false;
    if (action === 'activate') {
      active = true;
      body.classList.add('native-agent');
      document.dispatchEvent(new Event('rb-agent-visible'));
      sync(true);
      return true;
    }
    if (!active) return false;
    if (action === 'deactivate') { deactivate(); return true; }
    if (action === 'height') {
      const atEnd = document.documentElement.scrollHeight-window.innerHeight-window.scrollY < 40;
      body.style.setProperty('--native-height',Math.max(0,Math.min(1000,Number(value)))+'px');
      if (atEnd && body.classList.contains('chatting')) window.scrollTo({top:document.documentElement.scrollHeight,behavior:'instant'});
      return true;
    }
    if (action === 'keyboard') { body.classList.toggle('native-typing',value === 'show'); return true; }
    if (action === 'foreground') {
      document.dispatchEvent(new Event('rb-agent-visible'));
      return true;
    }
    if (action === 'history') return list();
    if (action === 'search') return search(value);
    if (action === 'closeSidebar' || action === 'result') {
      const url = action === 'result' && destinations.get(value);
      clearSearch();
      history.clear();
      if (url === location.href && location.hash) window.RB.revealSearchHit();
      else if (url) location.assign(url);
      return true;
    }
    const row = history.get(value);
    try {
      if (action === 'pin' && row) {
        const result = await request('/api/conversations/'+encodeURIComponent(row.id),{pinned:!row.pinned},{method:'PATCH'});
        document.dispatchEvent(new CustomEvent('rb-chat-updated',{detail:result}));
        return list();
      }
      if (action === 'openChat' && row) location.assign('/chat?id='+encodeURIComponent(row.id));
      if (action === 'rename' && row) await renameConversation(row);
      if (action === 'delete' && row) await deleteConversation(row);
      if (action === 'tool') $$('.sidebar-tools a').find(a=>$('span',a).textContent===value)?.click();
      const link = {home:'.ios-navbar .brand',close:'.close-tool',new:'.history-new',settings:'.history-links a[href="/settings"]'}[action];
      if (link) $(link)?.click();
      if (action === 'account') show('accountSheet');
      if (!root || target !== thread()) return true;
      switch (action) {
        case 'threadMenu': show('chatMenu'); break;
        case 'quick': show('quickMenu'); break;
        case 'scan': $('#quickMenu [data-phone=recipe]')?.click(); break;
        case 'preferences': show('homePreferences'); break;
        case 'cancelIngredients': $('#cancelIngredients').click(); break;
        case 'voice': if (!$('#voiceChat').hidden) $('#voiceChat').click(); break;
        case 'stop': if (!$('#stopChat').hidden) $('#stopChat').click(); break;
        case 'model': change(model,value); break;
        case 'effort': if (!$('#effortControl').hidden) change(effort,value); break;
        case 'edit': edit(value,version); break;
        case 'send':
          if (!modal() && !webComposer() && value.trim() && edit(value,version)) $('#chatComposer').requestSubmit();
          break;
      }
      return true;
    } catch (error) {
      if (action === 'pin') throw error;
      showToast(error.message,'error');
      return true;
    } finally { sync(action !== 'edit'); }
  }
  window.RBAgent = Object.freeze({
    get active() { return active; }, perform,
    sidebar:mode=>emit('sidebar',{search:mode==='search'}),
    focus:()=>{ sync(true); emit('focus'); }
  });
})();
