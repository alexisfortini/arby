/* Saved conversations and explicitly reviewed kitchen changes. */
(() => {
  const root = document.getElementById('chatWorkspace');
  if (!root) return;
  const $ = id => document.getElementById(id);
  const messages = $('chatMessages'), input = $('chatInput');
  // Anchor notices to the composer so wrapping, the keyboard and safe areas
  // can change its height without obscuring the send or dictation controls.
  root.querySelector('.composer-dock').prepend($('toastContainer'));
  let conversation = null, busy = false, controller = null;
  const draftKey = () => `arby-chat-draft:${document.body.dataset.account}:${document.body.dataset.kitchen}:${conversation?.id || 'new'}`;
  const status = (text = '', error = false) => { $('chatStatus').textContent = text; $('chatStatus').dataset.error = String(error); };
  const el = (tag, className, text) => { const n = document.createElement(tag); if (className) n.className = className; if (text !== undefined) n.textContent = text; return n; };
  // Parse one token at a time. Never re-interpret link URLs, labels, or code as HTML.
  function inline(text, preview) {
    const tokens=/\[([^\]\n]{1,500})\]\((https?:\/\/[^\s)]+|\/(?![\\/])[^\s)]*)\)|`([^`]+)`|\*\*([^*]+)\*\*|\*([^*]+)\*/gi;
    const fragment=document.createDocumentFragment();
    let offset=0;
    for(const match of text.matchAll(tokens)) {
      const [raw,label,href,code,strong,em]=match;
      fragment.append(text.slice(offset,match.index));
      offset=match.index+raw.length;
      if(href) {
        let target;
        try {target=new URL(href,location.origin);} catch {}
        if(!target || !['https:','http:'].includes(target.protocol) || target.username || target.password) {
          fragment.append(raw);
          continue;
        }
        // The preview is provisional. Links become interactive on receipt.
        if (preview) {
          fragment.append(el('span', 'preview-link', label));
          continue;
        }
        const link=el('a',null,label);
        link.href=target.href;
        if(target.origin!==location.origin) {
          link.rel='noopener noreferrer';
          link.target='_blank';
        }
        fragment.append(link);
      } else {
        fragment.append(el(code?'code':strong?'strong':'em',null,code || strong || em));
      }
    }
    fragment.append(text.slice(offset));
    return fragment;
  }
  function markdown(text, preview=false) {
    const container = el('div', 'message-body');
    const add = (parent, tag, value) => {
      const node = el(tag);
      node.append(inline(value, preview));
      parent.append(node);
      return node;
    };
    let code = null, table = null;
    const lists = [];
    const itemPattern = /^(\s*)(?:[-*+•]|(\d{1,4})[.)])\s+(.+)/;
    const lines = String(text).split(/\r?\n/);
    lines.forEach((line, index) => {
      if (line.startsWith('```')) {
        code = code ? null : el('pre');
        if (code) container.append(code);
        lists.length = 0;
        table = null;
        return;
      }
      if (code) { code.append(line + '\n'); return; }
      if (line.includes('|') && (table || /^\s*\|?\s*:?-{3}/.test(lines[index + 1] || ''))) {
        if (/^\s*\|?\s*:?-{3}/.test(line)) return;
        lists.length = 0;
        const header = !table;
        if (!table) { const scroll = el('div', 'message-table'); table = el('table'); scroll.append(table); container.append(scroll); }
        const row = el('tr');
        for (const value of line.replace(/^\s*\||\|\s*$/g, '').split('|')) {
          const cell = add(row, header ? 'th' : 'td', value.trim());
          if (header) cell.scope = 'col';
        }
        table.append(row);
        return;
      }
      table = null;
      if (!line.trim()) return;
      const item = line.match(itemPattern);
      if (item) {
        // Keep ingredients under the right option and steps numbered even
        // when the model leaves blank lines between them.
        const indent = Math.min(item[1].length, 8), tag = item[2] ? 'ol' : 'ul';
        while (lists.length && lists.at(-1).indent > indent) lists.pop();
        if (lists.at(-1)?.indent === indent && lists.at(-1).node.localName !== tag) lists.pop();
        if (lists.at(-1)?.indent !== indent) {
          const node = el(tag);
          if (item[2]) node.start = Number(item[2]);
          (lists.at(-1)?.node.lastElementChild || container).append(node);
          lists.push({indent, node});
        }
        add(lists.at(-1).node, 'li', item[3]);
        return;
      }
      lists.length = 0;
      const heading = line.match(/^(#{1,4})\s+(.+)/);
      if (heading) add(container, 'h' + Math.min(4, heading[1].length + 1), heading[2]);
      else if (line.startsWith('> ')) add(container, 'blockquote', line.slice(2));
      else if (/^\*\*[^*]{1,80}\*\*:?$/.test(line) ||
               (line.endsWith(':') && line.length <= 48 && itemPattern.test(lines[index+1] || ''))) {
        add(container, 'h3', line);
      } else {
        // Some models return several bold dish names and their descriptions
        // in one paragraph. Respect the names without splitting quantities.
        const options = line.replace(/([.!?])\s+(?=\*\*[^*]{1,70}\*\*\s+[—–]\s)/g, '$1\n');
        for (const option of options.split('\n')) add(container, 'p', option);
      }
    });
    return container;
  }
  const {icon, request, submit, ensureKitchen, store, show, hide, copyText, done, cookNow} = window.RB;
  const model = $('chatModel');
  const effort = $('chatEffort');
  const modelPicker = $('modelPicker');
  const modelPopover = $('modelPopover');
  const modelChoices = $('modelChoices');
  const effortControl = $('effortControl');
  const modelOptions = new Map([...model.options].map(option => [option.value, option]));
  const effortLevels = new Set([...effort.options].map(option => option.value));
  const sourceToggle = $('toggleChatSources');
  const userScope = () => document.body.dataset.account+':'+document.body.dataset.kitchen;
  const settingsKey = () => 'arby-chat-choices-v2:'+userScope()+':'+(conversation?.id || 'new');
  const turnKey = () => 'arby-chat-turn:'+userScope();
  const freshChatKey = () => 'arby-started-fresh:'+userScope();
  function freshChatTime() {
    const key = freshChatKey();
    const fallback = store.get(key, '0');
    try { return Number(localStorage.getItem(key) ?? fallback) || 0; }
    catch { return Number(fallback) || 0; }
  }
  function setFreshChatTime(time) {
    const key = freshChatKey();
    try {
      if (time) localStorage.setItem(key, String(time));
      else localStorage.removeItem(key);
      store.remove(key);
    } catch {
      if (time) store.set(key, String(time));
      else store.remove(key);
    }
  }
  const checks = [...document.querySelectorAll('[data-context]')];
  const sourceOptions = () => Object.fromEntries(checks.map(c => [c.dataset.context,c.checked]));
  const external = () => model.value !== 'builtin';
  const destination = () => model.selectedOptions[0];
  // Voice stays with the chosen recipient. Its latency setting never changes
  // the effort selected in the composer or stored in the conversation draft.
  const modelEffort = (live=false) => {
    if (destination()?.dataset.effort !== '1') return null;
    const helium = ['gemini-helium','arby-included','arby-included:google:gemini-helium'].includes(model.value);
    return live && helium ? 'low' : effort.value;
  };
  const recipient = () => destination()?.dataset.recipient || '';
  const defaultSources = mode => Object.fromEntries(checks.map(c => [c.dataset.context, c.dataset[mode] === '1']));
  const lastReply = () => conversation?.messages?.at(-1);
  function selectModel(id) {
    const option = modelOptions.get(id) || modelOptions.get('builtin');
    if (!option.parentNode) model.add(option);
    model.value = option.value;
  }
  function showCuratedModels() {
    const current = model.value;
    const history = lastReply()?.model;
    for (const [id, option] of modelOptions) {
      if (id === current || id === history || option.dataset.curated === '1') {
        option.hidden = false;
        if (!option.parentNode) model.add(option);
      } else {
        option.remove();
      }
    }
  }
  model.addEventListener('arby:models', event => {
    const refreshed = new Set(event.detail.map(option => option.id));
    const current = model.value;
    const keep = new Set([current, root.dataset.default, lastReply()?.model]);
    for (const [id, option] of modelOptions) {
      if (id === 'builtin' || refreshed.has(id)) continue;
      if (keep.has(id)) {
        option.dataset.curated = '0';
        continue;
      }
      option.remove();
      modelOptions.delete(id);
    }
    for (const info of event.detail) {
      const option = modelOptions.get(info.id) || new Option(info.name, info.id);
      option.dataset.curated = info.curated ? '1' : '0';
      if (!option.selected || !modelOptions.has(info.id)) {
        option.dataset.recipient = info.recipient;
        option.dataset.provider = info.providerName;
        option.dataset.privateModel = info.is_custom || info.included ? '1' : '0';
        option.dataset.effort = info.effort ? '1' : '0';
      }
      modelOptions.set(info.id, option);
    }
    showCuratedModels();
    // Discovery can introduce a model in the middle of the shortlist.
    // Keep server ordering without switching the recipient under the user.
    for (const info of event.detail) {
      const option = modelOptions.get(info.id);
      if (option?.parentNode) model.append(option);
    }
    model.value = current;
    if (modelPopover.matches(':popover-open')) renderModelChoices();
  });
  function renderModelChoices() {
    const restoreFocus = modelChoices.contains(document.activeElement);
    const buttons = [...model.options].map(option => {
      const button = el('button', 'model-choice');
      button.type = 'button';
      button.dataset.model = option.value;
      button.setAttribute('aria-pressed', String(option.selected));
      button.autofocus = option.selected;
      button.innerHTML = icon('check');
      button.prepend(el('span', '', option.textContent));
      return button;
    });
    modelChoices.replaceChildren(...buttons);
    if (restoreFocus) modelChoices.querySelector('[aria-pressed=true]')?.focus({preventScroll:true});
  }
  function positionModelPopover() {
    const viewport = window.visualViewport;
    const viewportLeft = viewport?.offsetLeft || 0;
    const viewportTop = viewport?.offsetTop || 0;
    const viewportWidth = viewport?.width ?? document.documentElement.clientWidth;
    const viewportBottom = viewportTop + (viewport?.height ?? window.innerHeight);
    const anchor = modelPicker.getBoundingClientRect();
    const width = Math.min(320, viewportWidth - 24);
    const above = anchor.top - viewportTop - 20;
    const below = viewportBottom - anchor.bottom - 20;
    const opensAbove = above >= below;
    const left = Math.max(viewportLeft + 12, Math.min(anchor.left, viewportLeft + viewportWidth - width - 12));
    modelPopover.style.width = width + 'px';
    modelPopover.style.left = left + 'px';
    modelPopover.style.top = opensAbove ? 'auto' : anchor.bottom + 8 + 'px';
    modelPopover.style.bottom = opensAbove ? window.innerHeight - anchor.top + 8 + 'px' : 'auto';
    modelPopover.style.maxHeight = Math.max(0, opensAbove ? above : below) + 'px';
  }
  modelPopover.addEventListener('beforetoggle', event => {
    const open = event.newState === 'open';
    modelPicker.setAttribute('aria-expanded', String(open));
    if (open) {
      renderModelChoices();
      positionModelPopover();
    }
  });
  function repositionModelPopover() {
    if (modelPopover.matches(':popover-open')) positionModelPopover();
  }
  window.addEventListener('resize', repositionModelPopover);
  window.addEventListener('scroll', repositionModelPopover, {passive:true});
  window.visualViewport?.addEventListener('resize', repositionModelPopover);
  window.visualViewport?.addEventListener('scroll', repositionModelPopover);
  modelChoices.addEventListener('click', event => {
    const option = event.target.closest('[data-model]');
    if (!option) return;
    selectModel(option.dataset.model);
    model.dispatchEvent(new Event('change'));
  });
  effortControl.addEventListener('change', event => {
    effort.value = event.target.value;
    effort.dispatchEvent(new Event('change'));
  });
  const transferring = () => {
    const last=lastReply();
    if (!external() || !last) return false;
    return last.model !== model.value ||
      (last.recipient ? last.recipient!==recipient() : destination()?.dataset.privateModel==='1');
  };
  let approvedTransfer, afterTransfer;
  const transferKey = () => JSON.stringify([lastReply()?.id, model.value, recipient()]);
  function allowSend(continueSending) {
    if (!transferring() || approvedTransfer===transferKey()) return true;
    afterTransfer = continueSending;
    $('chatTransfer').hidden=false;
    $('freshThread').focus();
    return false;
  }
  function closeTransfer() {
    $('chatTransfer').hidden=true;
    afterTransfer=null;
  }
  let currentMode, choices;
  function summarizeSources(){
    const count=checks.filter(check=>check.checked).length;
    sourceToggle.checked=count===checks.length && count>0;
    sourceToggle.indeterminate=count>0 && count<checks.length;
    $('sourceCount').textContent=sourceToggle.checked?'All on':count?count+' of '+checks.length+' on':'Off';
    $('sharedSourceNote').hidden=!external() || document.body.dataset.account===document.body.dataset.kitchen;
  }
  function updateEngine(persist=true) {
    showCuratedModels();
    const mode = external() ? 'ai' : 'local';
    if (mode !== currentMode) {
      if (currentMode) choices[currentMode] = sourceOptions();
      for (const c of checks) c.checked = choices[mode][c.dataset.context] === true;
      currentMode = mode;
    }
    const label = destination()?.textContent || 'Built-in';
    // The full model and provider stay available in the picker and accessible name.
    $('engineLabel').textContent = label
      .replace(/^(Included · )?Gemini (?:4 )?(Neon|Hydrogen|Helium|Carbon)$/i, '$1$2')
      .replace(/^GPT-[\d.]+ (Astra|Sol|Terra)$/i, '$1')
      .replace(/^Claude (Sonnet|Opus|Fable) [\d.]+$/i, '$1');
    modelPicker.title = label;
    modelPicker.setAttribute('aria-label', label + ' model settings');
    effortControl.hidden = !modelEffort();
    for (const choice of effortControl.querySelectorAll('input')) choice.checked = choice.value === effort.value;
    $('threadLabel').textContent = 'Share recent messages and the current draft with '+label+' to continue this conversation.';
    const provider=destination()?.dataset.provider || 'Your provider';
    $('engineInfo').textContent = external() ?
      provider+' receives your message, recent chat, draft, style and selected sources.' :
      'Built-in keeps your kitchen details in Arby.';
    summarizeSources();
    if (!persist) return;
    choices[currentMode] = sourceOptions();
    if (conversation) store.set(settingsKey(), JSON.stringify(engineSettings()));
  }
  function engineSettings() {
    return {model:model.value, effort:modelEffort(), sources:choices, defaults:defaultSources('ai'), recipient:recipient()};
  }
  function restoreEngine(){
    approvedTransfer=null;
    selectModel(root.dataset.default);
    effort.value = 'medium';
    currentMode = null;
    choices = {local:defaultSources('local'),ai:defaultSources('ai')};
    if (conversation) {
      const reply = conversation.messages?.filter(m => m.role==='assistant').at(-1);
      const last = reply?.model;
      // A model change must be deliberate on an existing thread.
      if (last && last !== model.value) selectModel(external() ? last : 'builtin');
      const typedEffort = reply?.typed_effort ?? reply?.effort;
      if (effortLevels.has(typedEffort)) effort.value = typedEffort;
      try {
        const saved = JSON.parse(store.get(settingsKey()));
        // Older chats stored "auto" plus the resolved target. A chat can
        // explicitly pin an available model even if the default is Built-in.
        const target = saved?.model === 'auto' ? saved.target : saved?.model;
        const option = modelOptions.get(target);
        if (option && target === last && (saved.recipient || '') === (option.dataset.recipient || '')) {
          selectModel(target);
          if (effortLevels.has(saved.effort)) effort.value = saved.effort;
          if (saved.sources?.local) choices.local = saved.sources.local;
          if (saved.sources?.ai && JSON.stringify(saved.defaults)===JSON.stringify(choices.ai)) choices.ai = saved.sources.ai;
        }
      } catch {}
    }
    updateEngine(false);
  }
  model.onchange = () => {
    modelOptions.set(model.value, destination());
    approvedTransfer=null;
    closeTransfer();
    updateEngine();
    if (modelPopover.matches(':popover-open')) renderModelChoices();
  };
  effort.onchange = () => updateEngine();
  $('chatSources').onchange = event => {
    if (event.target===sourceToggle) for(const check of checks) check.checked=sourceToggle.checked;
    updateEngine();
  };
  $('chatSources').addEventListener('close',()=>$('chooseChatSources').open=false);
  $('allowThread').onclick=()=>{
    if (!transferring()) {closeTransfer();return;}
    approvedTransfer=transferKey();
    const next=afterTransfer;
    closeTransfer();
    next?.();
  };
  $('cancelTransfer').onclick=()=>{closeTransfer();modelPicker.focus({preventScroll:true});};
  const desktopHint=matchMedia('(pointer:fine) and (min-width:800px)');
  const dictation=document.querySelector('#quickMenu [data-dictate="chatInput"]');
  const voiceShortcut=document.querySelector('#quickMenu [data-voice-chat]');
  function focusDraft() {
    if (window.RBAgent?.active) window.RBAgent.focus();
    else input.focus();
  }
  function primaryAction(){
    document.dispatchEvent(new Event('rb-composer-change'));
    const hasText=!!input.value.trim();
    $('sendChat').hidden=busy || !hasText;
    $('voiceChat').hidden=busy || hasText || !window.ArbyVoice;
    $('stopChat').hidden=!busy || !controller;
    voiceShortcut.hidden=!window.ArbyVoice || !hasText;
  }
  function size(){
    const expanded=root.classList.contains('editing');
    input.style.removeProperty('height');
    if (!expanded && input.value && input.scrollHeight > input.clientHeight) {
      input.style.height = input.scrollHeight+'px';
    }
    const expand=$('expandComposer');
    expand.hidden=busy || (!expanded && input.scrollHeight<=input.clientHeight+1 && input.value.length<100);
    if (expand.getAttribute('aria-expanded')!==String(expanded)) {
      expand.setAttribute('aria-expanded',String(expanded));
      expand.setAttribute('aria-label',expanded?'Collapse editor':'Expand editor');
      expand.title=expand.getAttribute('aria-label');
      expand.innerHTML=icon(expanded?'minimize-2':'maximize-2');
    }
    primaryAction();
    $('useSuggestedQuestion').hidden = !desktopHint.matches || !canUseSuggestedQuestion();
    if (ingredientsBox.hidden) input.placeholder = conversation?.messages?.length ? 'Ask a follow-up…' :
      desktopHint.matches ? input.dataset.suggestion : originalPlaceholder;
  }
  const originalPlaceholder=input.placeholder;
  const ingredientsBox=$('fromIngredients');
  desktopHint.addEventListener('change',size);
  function collapseEditor(){
    root.classList.remove('editing');
    size();
  }
  $('expandComposer').onclick=()=>{
    if (root.classList.contains('editing')) collapseEditor();
    else {
      root.classList.add('editing');
      size();
      input.focus({preventScroll:true});
    }
  };
  function canUseSuggestedQuestion(){
    return !busy && ingredientsBox.hidden && !input.value && !conversation?.messages?.length;
  }
  function useSuggestedQuestion(){
    if (!canUseSuggestedQuestion()) return false;
    input.value = input.dataset.suggestion;
    draft();
    focusDraft();
    input.setSelectionRange(input.value.length, input.value.length);
    return true;
  }
  function useIngredients(active){
    ingredientsBox.hidden=!active;
    input.placeholder=active?'Rice, mushrooms, a little ginger…':originalPlaceholder;
    input.setAttribute('aria-label',active?'Ingredients to use, no pantry changes':'Ask Arby or paste a recipe');
    if(active)store.set(draftKey()+':ingredients','yes');
    else store.remove(draftKey()+':ingredients');
    size();
  }
  $('cancelIngredients').onclick=()=>{useIngredients(false);focusDraft();};
  function draft(){
    if (!input.value) store.remove(draftKey());
    else store.set(draftKey(), input.value);
    size();
  }
  function button(title, action, className='quiet'){
    const node = el('button',className,title);
    node.type = 'button';
    node.onclick = action;
    return node;
  }
  function link(label, path) {
    const a = el('a','button soft small',label);
    a.href = path;
    return a;
  }
  function localURL(path, allowed) {
    if (typeof path !== 'string' || !path.startsWith('/')) return null;
    try {
      const url = new URL(path, location.origin);
      return url.origin === location.origin && allowed.test(url.pathname) ? url : null;
    } catch { return null; }
  }
  const replyButtonPath = /^\/(?:library(?:\/(?:add|import-review|(?:view|cook)\/[\w-]{1,100}))?|calendar|plan\/grocery|pantry|cooking|settings)$/;
  const pendingRatings = new Map();
  function showRating(group, message) {
    const pending = pendingRatings.has(message.id);
    const choice = pending ? pendingRatings.get(message.id) : message.rating;
    for (const control of group.querySelectorAll('[data-rating]')) {
      control.setAttribute('aria-pressed', String(choice === control.dataset.rating));
      control.setAttribute('aria-disabled', String(pending));
    }
  }
  async function rateReply(message, vote) {
    if (pendingRatings.has(message.id)) return;
    const thread = conversation.id;
    const rating = message.rating === vote ? null : vote;
    // A new turn can redraw the entire transcript during this save.
    const refresh = () => {
      if (conversation?.id !== thread) return;
      const reply = conversation.messages.find(row => row.id === message.id);
      const group = messages.querySelector(`[data-reply="${CSS.escape(message.id)}"]`);
      if (reply && group) showRating(group, reply);
    };
    pendingRatings.set(message.id, rating);
    refresh();
    try {
      const url = `/api/conversations/${encodeURIComponent(thread)}/messages/${encodeURIComponent(message.id)}/rating`;
      const result = await request(url, {rating}, {keepalive:true});
      const reply = conversation?.id === thread && conversation.messages.find(row => row.id === message.id);
      if (reply) reply.rating = result.rating;
    } catch (error) {
      if (conversation?.id === thread) showToast(error.message, 'error');
    } finally {
      pendingRatings.delete(message.id);
      refresh();
    }
  }
  function responseTools(message, hasRecipes) {
    const tools = el('div', 'chat-response-tools');
    const actions = el('div', 'chat-response-actions');
    actions.setAttribute('role', 'group');
    actions.setAttribute('aria-label', 'Suggested actions');
    // Older chats stored only the discovery flag for this shortcut.
    const choices = Array.isArray(message.buttons) ? message.buttons : (message.discovery && !hasRecipes ?
      [{label:'Browse recipes', url:'/library'}] : []);
    for (const choice of choices.slice(0,4)) {
      if (!choice || typeof choice.label!=='string' || !choice.label.trim()) continue;
      if (choice.requires_edit && document.body.dataset.role==='viewer') continue;
      const url = localURL(choice.url, replyButtonPath);
      if (url) {
        actions.append(link(choice.label, url.href));
      } else if (['chatSources','foodPreferences','timerSheet'].includes(choice.sheet)) {
        const control = button(choice.label, () => show(choice.sheet), 'button soft small');
        control.setAttribute('aria-haspopup', 'dialog');
        control.setAttribute('aria-controls', choice.sheet);
        actions.append(control);
      } else if (typeof choice.search==='string' && choice.search) {
        actions.append(button(choice.label, () => {
          store.set('rb-recipe-search:'+userScope(), choice.search);
          location.assign('/library');
        }, 'button soft small'));
      } else if (typeof choice.prompt==='string' && choice.prompt) {
        const control = el('button', 'button soft small', choice.label);
        control.type = 'button';
        control.dataset.prompt = choice.prompt;
        actions.append(control);
      }
    }
    if (actions.childElementCount) tools.append(actions);
    const copyButton = button('', () => copy(message.content), 'message-copy');
    copyButton.innerHTML = icon('copy');
    copyButton.setAttribute('aria-label', 'Copy response');
    copyButton.title = 'Copy response';
    const controls = el('div', 'message-controls');
    controls.setAttribute('role', 'group');
    controls.setAttribute('aria-label', 'Response controls');
    controls.append(copyButton);
    if (message.id) {
      controls.dataset.reply = message.id;
      for (const [vote, label, symbol] of [['up','Helpful',icon('thumbs-up')], ['down','Not helpful',icon('thumbs-down')]]) {
        const rate = button('', () => rateReply(message, vote), 'message-rating');
        rate.dataset.rating = vote;
        rate.setAttribute('aria-label', label);
        rate.title = label;
        rate.innerHTML = symbol;
        controls.append(rate);
      }
      showRating(controls, message);
    }
    tools.append(controls);
    return tools;
  }
  const number = new Intl.NumberFormat(undefined, {maximumFractionDigits: 2});
  function recipePhoto(path, className) {
    // A saved message can still refer to an old generic cover.
    const url = localURL(path, /^\/media\/recipe_images\/[^/]+$/);
    if (!url) return null;
    const photo = el('img', className);
    photo.width = 64;
    photo.height = 64;
    photo.alt = '';
    photo.loading = 'lazy';
    photo.referrerPolicy = 'no-referrer';
    photo.onerror = () => photo.remove();
    photo.src = url.href;
    return photo;
  }
  function savedChoices(rows) {
    if (!Array.isArray(rows) || !rows.length) return null;
    const list = el('ul', 'saved-options-list');
    list.setAttribute('role', 'list');
    for (const recipe of rows.slice(0, 6)) {
      if (!recipe || typeof recipe.name !== 'string' || !recipe.name.trim()) continue;
      const recipeURL = localURL(recipe.recipe_url, /^\/(?:library\/view\/[^/]+|inspiration\/[\w-]+)$/);
      if (!recipeURL) continue;
      const card = el('li', 'saved-option'), open = el('a', 'saved-option-open');
      open.href = recipeURL.href;
      const photo = recipePhoto(recipe.image_url, 'saved-option-photo');
      if (photo) open.append(photo);
      const body = el('div', 'saved-option-body');
      body.append(el('h3', '', recipe.name));
      const cook = Number(recipe.cook_minutes), prep = Number(recipe.prep_minutes), servings = Number(recipe.servings);
      const time = (Number.isFinite(cook) && cook > 0 ? cook : 0) + (Number.isFinite(prep) && prep > 0 ? prep : 0);
      const facts = [
        recipe.source_label === 'From your PDF library' ? 'PDF' :
          recipe.source_label === 'From your saved links' ? 'Saved link' :
          recipe.source_label === 'Starter recipe' ? 'Starter recipe' : '',
        time ? number.format(time) + ' min' : '',
        Number.isFinite(servings) && servings > 0 ? 'Serves ' + number.format(servings) : '',
        typeof recipe.match_note === 'string' ? recipe.match_note : ''
      ].filter(Boolean);
      if (facts.length) body.append(el('p', 'saved-option-meta', facts.join(' · ')));
      open.append(body);
      card.append(open);
      const cookURL = localURL(recipe.cook_url, /^\/(?:plan\/cook|library\/cook(?:\/[^/]+)?)$/);
      if (cookURL) {
        const action = el('a', 'saved-option-cook', 'Cook');
        action.href = cookURL.href;
        action.setAttribute('aria-label', 'Cook ' + recipe.name);
        card.append(action);
      } else open.insertAdjacentHTML('beforeend', icon('chevron-right'));
      list.append(card);
    }
    if (!list.childElementCount) return null;
    const group = el('section', 'saved-options');
    group.setAttribute('aria-label', list.querySelector('a[href*="/inspiration/"]') ? 'Starter recipes' : 'Saved recipes');
    group.append(list);
    return group;
  }
  function copy(value){
    copyText(value).then(()=>showToast('Copied.')).catch(e=>showToast(e.message,'error'));
  }
  function details(name){
    const node = el('details','fold');
    const summary = el('summary','',name);
    summary.insertAdjacentHTML('beforeend',icon('chevron-down'));
    node.append(summary);
    return node;
  }
  function field(parent,title,obj,key,type='text'){
    const wrap = el('label','',title);
    const node = el(type === 'lines' || type === 'area' ? 'textarea' : 'input');
    if (node.tagName === 'INPUT') node.type = type;
    else node.rows = Math.min(10, Math.max(3, obj[key]?.length || 0));
    node.autocomplete = 'off'; node.name = key;
    if (type === 'number') { node.step = 'any'; node.min = '0'; }
    if (key === 'name') node.maxLength = 200;
    node.value = Array.isArray(obj[key]) ? obj[key].join('\n') : obj[key] ?? '';
    node.oninput = () => {
      obj[key] = type === 'lines' ? node.value.split('\n').map(s=>s.trim()).filter(Boolean) :
        type === 'number' ? Number(node.value) : node.value;
    };
    wrap.append(node); parent.append(wrap); return node;
  }
  function shortDay(value, clock, label) {
    const d = new Date(value+'T12:00:00');
    if (!Number.isFinite(d.getTime())) return 'Choose a day';
    const date = value === localDateISO() ? 'Today' :
      new Intl.DateTimeFormat(undefined, {weekday:'short', month:'short', day:'numeric'}).format(d);
    const at = clock ? new Date(value+'T'+clock).toLocaleTimeString([], {hour:'numeric',minute:'2-digit'}) : '';
    return [date,at,label].filter(Boolean).join(' · ');
  }
  const recipeFor = a => a.payload.meal_data || a.payload.recipe;
  function targetLink(action) {
    const p = action.payload;
    if (action.tool === 'save_recipe') return link('Open recipe','/library/view/'+encodeURIComponent(p.saved_id || p.recipe_id));
    if (/pantry/.test(action.tool)) return link('Open pantry','/pantry');
    if (/grocer/.test(action.tool)) return link('Shopping list','/plan/grocery');
    if (/preferences|ideas|remember_fact/.test(action.tool)) return link('View preferences','/ideas');
    return link('Open plan','/calendar?date='+encodeURIComponent(p.saved_date || p.date || p.date1 || localDateISO()));
  }
  const localEdits = new Map();
  const advancedToggle=$('advancedChat');
  advancedToggle.checked=store.get('rb-advanced-chat')==='true';
  advancedToggle.onchange=()=>{
    store.set('rb-advanced-chat',String(advancedToggle.checked));
    messages.querySelectorAll('.advanced-data').forEach(editor=>{
      editor.hidden=!advancedToggle.checked && editor.dataset.custom!=='true';
    });
    hide();
    showToast(advancedToggle.checked?'Advanced editing is visible.':'Standard editing is visible.');
  };
  const editKey = proposal => 'rb-proposal:'+userScope()+':'+proposal.id;
  function forgetEdit(proposal){
    localEdits.delete(editKey(proposal));
    store.remove(editKey(proposal));
  }
  function readEdit(proposal){
    const key=editKey(proposal);
    try {return JSON.parse(localEdits.get(key)||store.get(key));} catch {return null;}
  }
  function followup(){
    const latest=conversation?.messages.at(-1)?.proposal;
    if(latest?.status!=='pending') return;
    const edit=readEdit(latest);
    if(!edit) return;
    const chosen=edit.raw!=null?JSON.parse(edit.raw):edit.actions.filter((_,i)=>!edit.skipped.includes(i));
    return {id:latest.id,actions:chosen};
  }
  function repeatOverview(actions) {
    if (actions.length < 4) return null;
    const meal = recipeFor(actions[0]);
    if (!meal?.name) return null;
    const key = JSON.stringify(meal);
    // A shared name is not enough. Keep differences in servings, timing,
    // ingredients or instructions visible before anyone approves the batch.
    if (!actions.every(({tool,payload}) => tool==='add_meal' && !payload.log && payload.date &&
        JSON.stringify(payload.meal_data)===key)) return null;
    const dates = actions.map(a=>a.payload.date).sort();
    if (new Set(dates).size !== dates.length) return null;
    const overview = details('');
    overview.className='repeat-overview';
    const summary = overview.querySelector('summary');
    const label = el('div');
    label.append(el('h3','',meal.name),
      el('p','proposal-muted',dates.length+' dates · '+shortDay(dates[0])+' – '+shortDay(dates.at(-1),meal.time)));
    summary.prepend(label);
    return overview;
  }
  function proposalView(proposal){
    const box = el('section','proposal');
    const pending = proposal.status === 'pending';
    box.setAttribute('aria-label', pending ? 'Review draft' : 'Kitchen changes');
    if (proposal.status === 'superseded') {
      const history = details('Earlier draft');
      const summary = proposal.actions.map(action=>recipeFor(action)?.name || action.summary);
      history.append(el('p','proposal-muted',[...new Set(summary)].join(' · ')));
      if (document.body.dataset.role!=='viewer') {
        history.append(button('Restore draft',event=>submit(event.currentTarget,async()=>{
          if (busy) return;
          conversation=await request('/api/conversations/'+conversation.id+'/proposals/'+proposal.id,{decision:'restore'});
          render();
        }), 'text-action'));
      }
      box.classList.add('proposal-history');
      box.append(history);
      return box;
    }
    if(!pending)forgetEdit(proposal);
    const prior=pending?readEdit(proposal):null;
    const actions = prior?.actions || JSON.parse(JSON.stringify(proposal.actions));
    const skipped = new Set(prior?.skipped);
    if (skipped.size) box.classList.add('selecting');
    const recipeIndex=actions.findIndex(a=>a.tool==='save_recipe');
    const dinnerIndex=actions.findIndex(a=>['add_meal','set_meal'].includes(a.tool));
    const pairedName = recipeIndex>=0 && dinnerIndex>=0 && actions.length===2 &&
      recipeFor(actions[recipeIndex])?.name===recipeFor(actions[dinnerIndex])?.name ?
      recipeFor(actions[recipeIndex])?.name : '';
    if (pending) box.append(el('p','draft-state','Unsaved draft'));
    if (pending && pairedName) box.append(el('h3','proposal-dish',pairedName));
    const edited = el('div','actions spread edited-draft');
    const note=el('small','','Your edits are in this tab.');
    edited.hidden=!prior;
    edited.append(note,button('Reset edits',()=>{
      forgetEdit(proposal);box.replaceWith(proposalView(proposal));
    },'text-action'));
    if(pending && actions.length===1)box.append(edited);
    const body = el('div','proposal-body');
    const summaryCount=el('span','','');
    const checks=[], selectAll=button('',()=>{
      const include=skipped.size>0;
      checks.forEach((check,idx)=>{
        check.checked=include;
        check.closest('.proposal-row').dataset.disabled=String(!include);
        if(include)skipped.delete(idx); else skipped.add(idx);
      });
      sync();
    },'text-action');
    const advanced = details('Advanced editing');
    const raw = el('textarea','json');
    raw.spellcheck = false; raw.readOnly = !pending;
    raw.setAttribute('aria-label','Kitchen changes as JSON');
    function saveEdit(custom=null) {
      const serialized=JSON.stringify({actions,skipped:[...skipped],raw:custom});
      localEdits.set(editKey(proposal),serialized);
      const kept=store.set(editKey(proposal),serialized);
      edited.hidden=false;
      note.textContent=kept?'Your edits are in this tab.':'Save before leaving this page.';
    }
    function sync(initial=false) {
      raw.value=JSON.stringify(actions.filter((a,i)=>!skipped.has(i)),null,2);
      if(actions.length>1){
        summaryCount.textContent=(actions.length-skipped.size)+' of '+actions.length+' selected';
        selectAll.textContent=skipped.size?'Select all':'Clear all';
      }
      const saveBoth=box.querySelector('[data-save-both]');
      if(saveBoth) saveBoth.textContent=skipped.size?'Save changes':'Save both';
      if(!initial)saveEdit();
    }
    sync(true);
    advanced.append(raw);
    function advancedMode() {
      advanced.dataset.custom='true';
      body.inert = true; body.style.opacity = '.58';
      advanced.querySelector('summary').textContent='Using the changes below';
    }
    if(prior?.raw!=null){raw.value=prior.raw;advancedMode();}
    raw.oninput=()=>{advancedMode();saveEdit(raw.value);};
    if (!pending) {
      box.classList.add('proposal-receipt');
      const label=({applied:'Saved',dismissed:'Dismissed',undone:'Undone'})[proposal.status] || 'Draft';
      const names=[...new Set(actions.map(a=>recipeFor(a)?.name || a.summary))];
      box.append(el('h3','proposal-title',names.length===1 ? names[0] : label),
        el('p','proposal-muted receipt-status',names.length===1 ? label : names.join(' · ')));
    }
    if (actions.length>1 && pending) {
      const selection=el('div','proposal-count');
      summaryCount.setAttribute('aria-live','polite');
      selection.append(summaryCount,selectAll); body.append(selection);
      if (actions.every(a=>a.tool==='add_meal')) {
        const shift=el('div','shift-draft');
        shift.append(el('span','','Move selected'));
        const move = days => {
          const entries=actions.flatMap((a,i)=>skipped.has(i)?[]:[a.payload]);
          if (!entries.length) return showToast('Select at least one item first.','info');
          const dates=entries.map(p=>new Date(p.date+'T12:00:00'));
          if(dates.some(d=>!Number.isFinite(d.getTime())))return showToast('Check the dates before moving.','info');
          dates.forEach((d,i)=>{
            d.setDate(d.getDate()+days);
            entries[i].date=localDateISO(d);
          });
          sync();
          const replacement=proposalView(proposal);
          replacement.classList.add('selecting');
          const open=[...box.querySelectorAll('.choice-content')].map(d=>d.open);
          box.replaceWith(replacement);
          replacement.querySelectorAll('.choice-content').forEach((d,i)=>d.open=open[i]);
          replacement.querySelector(days===1?'[data-later]':'[data-earlier]').focus({preventScroll:true});
        };
        for(const [days,label,name] of [[-1,'−1 day','earlier'],[1,'+1 day','later']]) {
          const adjust=button(label,()=>move(days),'button soft small');
          adjust.dataset[name]='';
          shift.append(adjust);
        }
        body.append(shift);
      }
    }
    const extraActions=[];
    let cookShortcut;
    actions.forEach((action, idx)=>{
      const row = el('div','proposal-row');
      const p = action.payload, recipe = recipeFor(action);
      const line = el('div','proposal-line');
      if (pending && actions.length>1) {
        const check = el('input');
        check.type='checkbox'; check.checked=!skipped.has(idx);
        row.dataset.disabled=String(!check.checked);
        check.setAttribute('aria-label','Include '+action.summary);
        check.onchange=()=>{ if (check.checked) skipped.delete(idx); else skipped.add(idx); row.dataset.disabled=String(!check.checked); sync(); };
        const hit=el('label','choice-hit');
        hit.append(check); line.append(hit); checks.push(check);
      }
      const photo = recipePhoto(recipe?.image_url, 'thumb');
      if (photo) line.append(photo);
      const info = el('div');
      const title = el('h3','',recipe?.name || action.summary);
      const caption = el('p','proposal-muted');
      const meta = () => {
        if (recipe) title.textContent=recipe.name;
        if(action.tool==='add_pantry') title.textContent=p.item;
        if (p.to_date) caption.textContent = shortDay(p.date,p.original?.time,p.original?.label)+' → '+shortDay(p.to_date,p.time);
        else if (action.tool==='swap_meals' && p.original && p.other) {
          caption.textContent = shortDay(p.date1,p.original.time,p.original.label)+' ↔ '+shortDay(p.date2,p.other.time,p.other.label);
        }
        else if (p.original && !recipe) caption.textContent = shortDay(p.date,p.original.time,p.original.label);
        else if (p.date) caption.textContent = shortDay(p.date,recipe?.time,recipe?.label)+(p.log?' · Log as done':'');
        else if(action.tool === 'add_pantry') caption.textContent = 'Pantry · '+p.quantity+' '+(p.unit || 'ct');
        else caption.textContent = action.tool==='save_recipe' ? 'Recipe library' : '';
        if (pairedName && recipe) {
          title.textContent = action.tool==='save_recipe' ? 'Recipe library' :
            p.date===localDateISO() && /dinner/i.test(recipe.label || '') ? 'Tonight' : shortDay(p.date,recipe.time,recipe.label);
          caption.textContent = recipe.servings ? number.format(recipe.servings)+' '+(recipe.servings===1?'serving':'servings') : '';
        } else if (recipe?.servings && recipe.ingredients?.length) {
          caption.textContent = [caption.textContent,'Serves '+number.format(recipe.servings)].filter(Boolean).join(' · ');
        }
      };
      meta(); info.append(title,caption);
      if (action.tool==='set_meal' && pending) info.append(el('p','danger',p.original?.name ? 'Replaces '+p.original.name : 'Replaces an entry in your plan.'));
      const changes=proposal.comparisons?.[idx];
      if (pending && changes && !pairedName && changes.name!==recipe?.name) info.append(el('p','proposal-muted','Updates '+changes.name));
      line.append(info); row.append(line);
      if (recipe) {
        const panel = details('Recipe details');
        const form = el('div','form-stack tight');
        if (pending) {
          if (p.date){
            const dateFields = el('div','fields');
            if(action.tool!=='set_meal') field(dateFields,'Day',p,'date','date');
            field(dateFields,'Time',recipe,'time','time');
            form.append(dateFields); field(form,'Label',recipe,'label');
          }
          field(form,'Name',recipe,'name');
          const group = el('div','fields');
          let basis = Number(recipe.servings);
          const servings = field(group,'Servings',recipe,'servings','number');
          servings.min=.25;
          field(group,'Category',recipe,'category'); form.append(group);
          const amounts=field(form,'Ingredients',recipe,'ingredients','lines');
          const resize=button('', e=>submit(e.currentTarget, async()=>{
            if (busy || !basis || !servings.checkValidity()) return;
            const target = Number(servings.value);
            const before = amounts.value;
            const result = await request('/api/recipes/scale',{ingredients:before.split('\n'),from_servings:basis,to_servings:target});
            if (!form.isConnected || busy || before!==amounts.value || target!==Number(servings.value)) return;
            amounts.value=result.ingredients.join('\n');
            basis=target;
            amounts.dispatchEvent(new Event('input',{bubbles:true}));
            resize.hidden=true;
            showToast(result.unchanged.length ? 'Some quantities need a manual check.' : 'Quantities scaled. Check cooking times.');
          }),'text-action');
          resize.hidden=true;
          group.after(resize);
          servings.addEventListener('input',()=>{
            resize.hidden=!(basis && amounts.value && Number(servings.value)>0 && basis!==Number(servings.value));
            resize.textContent='Scale ingredients from '+basis+' to '+servings.value;
          });
          field(form,'Steps',recipe,'instructions','lines');
          field(form,'Notes',recipe,'notes','area');
          if (changes) {
            const diff=details('Review changes');
            diff.open=false;
            const readable=value=>Array.isArray(value)?value.join('\n'):String(value ?? '');
            for(const [key,previous] of Object.entries(changes.before)) {
              const pair=el('div','change-pair');
              pair.append(el('strong','',key.replaceAll('_',' ')),el('p','before',readable(previous)||'Empty'));
              const revised=el('p','',readable(recipe[key])||'Empty');
              let input=form.querySelector('[name="'+key+'"]');
              if(!input) input=field(form,key.replaceAll('_',' '),recipe,key,
                Array.isArray(previous)?'lines':typeof previous==='number'?'number':'text');
              const keep=button('Keep original',()=>{
                input.value=readable(previous);
                input.dispatchEvent(new Event('input',{bubbles:true}));
              },'text-action');
              const refresh=()=>{
                revised.textContent=input.value||'Empty';
                keep.hidden=input.value===readable(previous);
              };
              input.addEventListener('input',refresh);
              refresh();
              pair.append(revised,keep);
              diff.append(pair);
            }
            if (Object.keys(changes.before).length) form.append(diff);
          }
          if(document.body.dataset.role!=='viewer') form.append(button('Open full recipe editor',()=>{
            const key = 'arby-recipe-import:'+userScope();
            if (store.set(key, JSON.stringify(recipe))) location.assign('/library/add?import=1');
            else showToast('Device storage is unavailable. Edit the recipe here.','error');
          },'text-action'));
        } else {
          for(const [tag,key] of [['ul','ingredients'],['ol','instructions']]){
            if(!recipe[key]?.length) continue;
            const list=el(tag, tag==='ul' ? 'ingredient-list' : 'step-list');
            for (const item of recipe[key]) list.append(el('li','',item));
            form.append(el('h4','',tag==='ul' ? 'Ingredients' : 'Steps'),list);
          }
          if (recipe.notes) form.append(el('p','',recipe.notes));
        }
        if (recipe.original_text) { const source=details('Original text'); source.append(el('p','preserve',recipe.original_text)); form.append(source); }
        row.classList.add('recipe-choice');
        const summary=panel.querySelector('summary');
        summary.firstChild.remove();
        if (pending && actions.length>1) row.prepend(line.firstChild);
        summary.prepend(line);
        panel.className='choice-content';
        panel.append(form);
        row.append(panel);
        if (pending && proposal.checks?.[idx]) {
          row.append(el('p','recipe-check',proposal.checks[idx]));
        }
        if(pending && actions.length===1 && (recipe.ingredients?.length || recipe.instructions?.length)){
          cookShortcut=button('Cook now',e=>submit(e.currentTarget,()=>cookNow(recipe),'Opening…'),'text-action');
          if (action.tool==='add_meal' && document.body.dataset.role!=='viewer') {
            const save=button('Save recipe',event=>submit(event.currentTarget,async()=>{
              const result=await request('/api/kitchen/recipe',{recipe});
              const url='/library/view/'+encodeURIComponent(result.id);
              done(result.exists?'Already saved.':'Saved to recipes.',result);
              RB.activity?.record('recipe',recipe.name,'Recipe saved',url);
              save.replaceWith(link('View saved recipe',url));
            }), 'text-action');
            extraActions.push(save);
          }
          if (action.tool==='save_recipe' && document.body.dataset.role!=='viewer') {
            extraActions.push(button('Add to plan',()=>RB.addEntry({recipe,name:recipe.name}), 'text-action'));
          }
        }
      } else if (pending && action.tool==='move_meal') {
        const panel=details('Change date or time'), fields=el('div','fields');
        field(fields,'Move to',p,'to_date','date');
        field(fields,'Time',p,'time','time');
        panel.append(fields);
        row.append(panel);
      } else if (pending && ['add_pantry','add_groceries','update_preferences','update_ideas','remember_fact'].includes(action.tool)) {
        const panel=details('Edit');
        const form=el('div','form-stack');
        if (action.tool==='add_pantry') {
          field(form,'Item',p,'item');
          const group=el('div','fields');
          field(group,'Amount',p,'quantity','number');field(group,'Unit',p,'unit');form.append(group);
        } else if (action.tool==='add_groceries') field(form,'Shopping list',p,'items','lines');
        else if (action.tool==='remember_fact') {
          panel.open=true;
          field(form,'Food preference',p,'fact','area').maxLength=2000;
        }
        else for (const key of Object.keys(p)) field(form,key.replaceAll('_',' '),p,key,typeof p[key]==='number'?'number':'area');
        panel.append(form); row.append(panel);
      }
      row.addEventListener('input',()=>{meta();sync();});
      body.append(row);
    });
    const overview = pending && !prior && !Object.values(proposal.checks || {}).some(Boolean) && repeatOverview(actions);
    function showDates() {
      if (!overview) return;
      overview.open=true;
      overview.querySelector('summary').hidden=true;
    }
    if(!pending){
      const saved=details('Details');
      saved.append(body);box.append(saved);
    } else if (overview) {
      overview.append(body);
      box.append(overview);
      body.addEventListener('input',showDates,{once:true});
    }else box.append(body);
    function menu(options) {
      const more = details('');
      more.className='proposal-more';
      more.name='proposal-actions';
      const trigger=more.querySelector('summary');
      trigger.innerHTML=icon('ellipsis');
      trigger.setAttribute('aria-label','More actions');
      const entries=el('div','proposal-more-list');
      entries.append(...options);
      more.append(entries);
      more.addEventListener('keydown',event=>{
        if (event.key !== 'Escape' || !more.open) return;
        event.preventDefault();
        more.open=false;
        trigger.focus({preventScroll:true});
      });
      return more;
    }
    if (pending) {
      const tools = el('div','proposal-actions');
      async function review(decision, node) {
        if (busy) return;
        let chosen;
        if(decision==='apply') {
          try { chosen = JSON.parse(raw.value); } catch {status('Check the advanced edits or reload this conversation.',true); return;}
          if (!Array.isArray(chosen) || !chosen.length || chosen.some(a=>typeof a?.tool!=='string')) { status('Select something to save, or dismiss this draft.',true); return; }
          if (chosen.some(a => /^(delete|remove)_/.test(a.tool)) && !confirm('Remove the selected items from your kitchen?')) return;
        }
        setBusy(true);status();
        try {
          await submit(node, async()=>{
            conversation=await request(`/api/conversations/${conversation.id}/proposals/${proposal.id}`,{decision,actions:chosen});
            render();
            if (decision==='dismiss') showToast('Draft dismissed.');
            if (decision==='apply') {
              const updated=conversation.messages.find(m=>m.proposal?.id===proposal.id)?.proposal;
              if (updated) recordActivity(updated);
            }
          },decision==='apply'?'Saving…':'Dismissing…');
        } finally {setBusy(false);}
      }
      const verb = actions.every(a=>a.tool==='remember_fact') ? 'Save preference' :
        actions.every(a=>a.tool==='add_meal'&&a.payload.log) ? 'Log as done' :
        actions.every(a=>a.tool==='move_meal') ? 'Move' :
        actions.every(a=>a.tool==='swap_meals') ? 'Swap' :
        actions.every(a=>a.tool==='remove_meal') ? 'Remove from plan' :
        actions.every(a=>a.tool==='set_meal') ? 'Replace' :
        actions.every(a=>a.tool==='mark_cooked' && a.payload.completed!==false) ? 'Mark done' :
        actions.every(a=>a.tool==='add_meal') ? 'Add to plan' :
        actions.every(a=>a.tool==='save_recipe'&&a.payload.recipe_id) ? 'Update recipe' :
        actions.every(a=>a.tool==='save_recipe') ? 'Save recipe' :
        actions.every(a=>a.tool==='add_pantry') ? 'Add to pantry' :
        actions.every(a=>a.tool==='add_groceries') ? 'Add to shopping' :
        actions.length===2 && actions.some(a=>a.tool==='save_recipe') && actions.some(a=>a.tool==='add_meal') ? 'Save both' : 'Save changes';
      const apply=button(verb,e=>review('apply',e.currentTarget),'button primary small');
      if (verb==='Save both') {
        apply.dataset.saveBoth='';
        if(skipped.size) apply.textContent='Save changes';
      }
      const edit=button(actions.length>1?'Edit choices':'Details',e=>{
        e.currentTarget.closest('details.proposal-more')?.removeAttribute('open');
        showDates();
        box.classList.add('selecting');
        const panels=body.querySelectorAll('details');
        if (panels.length && actions.length===1) {
          panels[0].open=true;
          panels[0].querySelector('summary')?.focus();
        } else body.querySelector('input,summary')?.focus();
      },'text-action');
      const dismiss=button('Dismiss draft',e=>review('dismiss',e.currentTarget),'text-action');
      tools.append(apply,cookShortcut || edit,menu([...(cookShortcut?[edit]:[]),...extraActions,dismiss]));
      box.append(tools);
      if(actions.length>1){edited.classList.add('below-actions');box.append(edited);}
      if (document.body.dataset.role==='viewer') tools.replaceChildren(el('p','muted','Ask the kitchen owner for permission to save changes.'));
    } else if (proposal.status==='applied'){
      const tools=el('div','proposal-actions');
      const meal=actions.find(a=>a.payload.saved_key);
      const target=targetLink(meal || actions[0]);
      if(meal) tools.append(link('Cook now','/plan/cook?'+new URLSearchParams({
        date:meal.payload.saved_date || meal.payload.date,key:meal.payload.saved_key
      })));
      tools.append(target);
      const seen=new Set([target.pathname.startsWith('/library/view/') ? '/library' : target.pathname]);
      const additional=[];
      for (const action of actions) {
        const destination=targetLink(action);
        const page=destination.pathname.startsWith('/library/view/')?'/library':destination.pathname;
        if (seen.has(page)) continue;
        seen.add(page);
        additional.push(destination);
      }
      if(document.body.dataset.role!=='viewer') {
        const undoAction=button('Undo',()=>undo(proposal.id),'text-action');
        if (meal) additional.unshift(undoAction);
        else tools.append(undoAction);
      }
      if (additional.length) tools.append(menu(additional));
      box.append(tools);
    }
    box.append(advanced);
    advanced.className = 'advanced-data';
    advanced.hidden=!advancedToggle.checked && advanced.dataset.custom!=='true';
    return box;
  }
  document.addEventListener('click', event => {
    const menu = messages.querySelector('.proposal-more[open]');
    if (menu && !menu.contains(event.target)) menu.open=false;
  });
  function recordActivity(proposal) {
    const action=proposal.actions.find(a=>a.payload.saved_key) || proposal.actions[0];
    const payload=action.payload;
    const kind=payload.date||payload.date1||payload.saved_date?'plan':
      action.tool==='save_recipe'?'recipe':action.tool.includes('pantry')?'pantry':
      action.tool.includes('grocer')?'shop':null;
    if (!kind) return;
    const food=recipeFor(action);
    const when=payload.saved_date || payload.date;
    const detail = {
      plan:when ? [shortDay(when),food?.servings && number.format(food.servings)+' servings'].filter(Boolean).join(' · ') : 'Plan updated',
      recipe:'Recipe saved',pantry:'Pantry updated',shop:'Shopping list updated'
    };
    RB.activity?.record(kind,food?.name || action.summary,detail[kind],targetLink(action).href);
    RB.activity?.refresh();
  }
  // The transcript is replaced after a turn or a card edit. Announce only
  // new answers, never a token, the entire history, or a second live voice.
  const replyNotice=el('div','sr-only reply-notice');
  replyNotice.setAttribute('role','status');
  replyNotice.setAttribute('aria-atomic','true');
  messages.after(replyNotice);
  const distanceFromEnd = () => document.documentElement.scrollHeight - window.scrollY - innerHeight;
  const nearChatEnd = () => distanceFromEnd() <= 8;
  const latestButton = button('', () => {
    const still = document.documentElement.hasAttribute('data-still') || matchMedia('(prefers-reduced-motion: reduce)').matches;
    window.scrollTo({top:document.documentElement.scrollHeight,behavior:still?'instant':'smooth'});
  }, 'jump-latest');
  latestButton.hidden=true;
  latestButton.innerHTML=icon('arrow-down');
  latestButton.setAttribute('aria-label','Jump to latest message');
  latestButton.setAttribute('aria-controls',messages.id);
  root.querySelector('.composer-dock').append(latestButton);
  function updateJump() {
    const hideButton = $('chatLive').hidden || distanceFromEnd() < 100;
    if (latestButton.hidden !== hideButton) latestButton.hidden=hideButton;
  }
  const transcriptSize = new ResizeObserver(updateJump);
  transcriptSize.observe(messages);
  transcriptSize.observe(latestButton.parentElement);
  window.addEventListener('scroll',updateJump,{passive:true});
  window.addEventListener('resize',updateJump);
  function render(queued='', position='reply'){
    const readingY = window.scrollY;
    const items=conversation?.messages || [];
    const active=!!items.length || !!queued;
    $('chatLive').hidden=!active;
    if (active) root.classList.remove('editing');
    document.body.classList.toggle('chatting',active);
    document.body.classList.toggle('first-turn-pending',Boolean(queued) && items.length===0);
    if (queued) $('toastContainer').querySelector('.rb-toast:not(:has(a,button))')?.remove();
    replyNotice.textContent = '';
    const fragment = document.createDocumentFragment();
    for (const msg of [...items,...(queued?[{role:'user',content:queued}]:[])]) {
      const article = el('article','chat-message');
      article.dataset.role=msg.role;
      if (msg.id) article.dataset.message=msg.id;
      article.setAttribute('aria-label', msg.role==='assistant' ? 'Assistant response' : 'Your message');
      if (msg.role==='assistant') {
        if (msg.proposal?.status!=='superseded') article.append(markdown(msg.content));
        const options = savedChoices(msg.choices);
        if (options) article.append(options);

      } else if(msg.content.length>320 || /^[\[{]/.test(msg.content) || msg.content.split('\n').length>5){
        const folded=el('details','pasted-message');
        const label=/^[\[{]/.test(msg.content)?'Pasted recipe data':msg.content.split('\n')[0].slice(0,60);
        const summary=el('summary','',label+(label.length===60?'…':''));
        summary.insertAdjacentHTML('beforeend',icon('chevron-down'));
        folded.append(summary,el('p','message-body',msg.content));
        article.append(folded);
      } else article.append(el('p','message-body',msg.content));
      if (msg.proposal) article.append(proposalView(msg.proposal));
      if (msg.role==='assistant' && msg.proposal?.status!=='superseded') {
        const controls=responseTools(msg, !!msg.choices?.length);
        const overflow=article.querySelector('.proposal-more-list');
        const suggestions=controls.querySelector('.chat-response-actions');
        if(overflow && suggestions) {
          overflow.append(...suggestions.children);
          suggestions.remove();
        }
        article.append(controls);
      }
      fragment.append(article);
    }
    if (queued) {
      const pending = el('div','pending-reply');
      pending.setAttribute('aria-hidden','true');
      pending.append(el('i'),el('i'),el('i'));
      if (!root.classList.contains('voicing')) replyNotice.textContent='Thinking…';
      fragment.append(pending);
    }
    messages.replaceChildren(fragment);
    size();
    // A preview becoming a finished answer must not rewind the reader.
    if (active && position!=='reply') {
      const top = position==='end' ? document.documentElement.scrollHeight : readingY;
      if (window.scrollY!==top) window.scrollTo({top,behavior:'instant'});
      return;
    }
    // Position the new reply before the next paint. Deferring the jump by a
    // frame can undo an immediate scroll to the actions on a short phone.
    if (active) {
      const latest=queued ? messages.lastElementChild?.previousElementSibling : messages.lastElementChild;
      if(!latest) return;
      latest.scrollIntoView({block:'start'});
      // When a normal-sized draft almost fits, keep its actions clear of
      // the sticky composer. Long answers still start at the first line.
      const end=latest.querySelector('.proposal-actions')?.getBoundingClientRect().bottom;
      const top=document.querySelector('.composer-dock').getBoundingClientRect().top;
      const clipped=end-top+16;
      if(clipped>0 && clipped<90) window.scrollBy(0,clipped);
    }
  }
  // Friendly display text is separate from the stable IDs used by the ranking service.
  const ideaTitles = {
    'Dinner in 20':'Dinner in 20 minutes', 'Use leftovers':'Use up my leftovers',
    'One pot':'Make a one-pot dinner', 'My recipes':'Pick from my recipes',
    '15 minutes':'Something ready in 15 minutes', 'Breakfast':'Try a new breakfast',
    'Quick lunch':'Make a quick lunch', 'Dinner ideas':'Help me choose dinner',
    'Dinner for 2':'Dinner for two', 'Meatless':'Try a meatless meal',
    'Snack ideas':'Make a snack to share', 'Dessert':'Something sweet',
    'Plan dinners':'Plan my next three dinners', 'Plan lunches':'Plan lunches for the week',
    'Cool drink':'Mix a refreshing drink', 'Coffee break':'Make an iced coffee',
    'Mocktail':'Mix a citrus mocktail', 'Pasta night':'Pick a pasta for tonight',
    'Fresh salad':'Make a crunchy salad', 'Cozy soup':'Find a warming soup'
  };
  const curatedCards = new Map([...$('quickChoices').content.children].map(node=>[node.textContent.trim(),node]));
  const picksKey = 'arby-ideas:'+userScope();
  let rotation=0;
  function showPicks(fresh, ranking){
    const cards=new Map(curatedCards);
    const ideas=[];
    for (const label of (ranking?.ideas || []).slice(0,12)) {
      if (typeof label!=='string' || label.length>34 || cards.has(label)) continue;
      const card=el('button');
      card.type='button';
      card.dataset.prompt=label;
      card.innerHTML=icon('sparkles');
      card.append(el('span','',label));
      cards.set(label,card);
      ideas.push(label);
    }
    const labels=ranking?.labels || [...curatedCards.keys()];
    const count=ranking?.personal_count ?? Number($('quickChoices').dataset.personalCount);
    let previous=[];
    try {
      const saved=JSON.parse(store.get(picksKey));
      if (Array.isArray(saved?.labels)) previous=saved.labels.filter(label=>cards.has(label));
      fresh ||= !saved?.open;
    } catch {}
    let picks=previous;
    if (fresh || picks.length!==3) {
      const pool=labels.filter(label=>cards.has(label) && !previous.includes(label));
      const relevant=labels.slice(0,count).find(label=>pool.includes(label));
      picks=ideas.filter(label=>!previous.includes(label)).slice(0,3);
      if (relevant && picks.length<3) picks.push(relevant);
      if (relevant) pool.splice(pool.indexOf(relevant),1);
      while (pool.length && picks.length<3) {
        const index=previous.length ? Math.floor(Math.random()*pool.length) : 0;
        picks.push(pool.splice(index,1)[0]);
      }
    }
    $('quickPicks').replaceChildren(...picks.map(label=>{
      const card = cards.get(label);
      card.dataset.idea = label;
      if (Object.hasOwn(ideaTitles,label)) card.querySelector('span').textContent = ideaTitles[label];
      return card;
    }));
    $('quickActions').hidden=false;
    store.set(picksKey,JSON.stringify({labels:picks,open:true}));
  }
  function closePicks(){
    const labels=[...$('quickPicks').children].map(node=>node.dataset.idea);
    if (labels.length) store.set(picksKey,JSON.stringify({labels,open:false}));
  }
  async function loadPicks(resume){
    const timeout=new AbortController();
    const timer=setTimeout(()=>timeout.abort(),resume?1100:1800);
    try {
      const data=await request('/api/quick-suggestions'+(resume?'?resume=1':''),undefined,{signal:timeout.signal});
      if (data.account===document.body.dataset.account && data.kitchen===document.body.dataset.kitchen &&
          Array.isArray(data.labels)) return data;
    } catch { /* Keep new chats usable on a slow or interrupted connection. */ }
    finally { clearTimeout(timer); }
  }
  async function refreshPicks(){
    const ticket=++rotation;
    $('quickActions').hidden=true;
    const ranking=await loadPicks(false);
    if (ticket===rotation && !conversation) showPicks(true,ranking);
  }
  // Keep a shuffled set across visits. The only saved values are illustration
  // IDs, independent of the user's chats, account and suggestion history.
  const produce = root.querySelector('.chef-produce');
  const drawings = [...produce.querySelectorAll('defs > g[id]')].map(group=>group.id);
  const artKey = 'arby-produce';
  let seen = [];
  function rotateDrawing() {
    try {
      const saved = JSON.parse(localStorage.getItem(artKey));
      if (Array.isArray(saved)) seen = saved.filter(id=>drawings.includes(id));
    } catch { /* Keep rotating within this page when storage is unavailable. */ }
    const last = seen.at(-1);
    if (drawings.every(id=>seen.includes(id))) seen = [];
    const pool = drawings.filter(id=>id!==last && !seen.includes(id));
    const next = last ? pool[Math.floor(Math.random()*pool.length)] : drawings[0];
    produce.querySelector('use').setAttribute('href','#'+next);
    seen.push(next);
    try { localStorage.setItem(artKey,JSON.stringify(seen)); } catch {}
  }
  let seenQuotes = [];
  function rotateGreeting() {
    const heading = $('heroQuote'), credit = $('quoteCredit');
    const returnKey = 'arby-home:'+document.body.dataset.account+':'+document.body.dataset.kitchen;
    const quotes = JSON.parse(heading.dataset.greetings);
    const title = ([lead, accent]) => lead + ' ' + accent;
    const show = ([lead, accent, author]) => {
      heading.replaceChildren(lead + ' ', el('span', '', accent));
      credit.textContent = author;
    };
    if (document.body.classList.contains('agent-return')) {
      let previous;
      try { previous=JSON.parse(store.get(returnKey)); } catch {}
      const quote=quotes.find(item=>title(item)===previous?.title);
      if (quote && drawings.includes(previous.art)) {
        produce.querySelector('use').setAttribute('href','#'+previous.art);
        show(quote);
        return;
      }
    }
    rotateDrawing();
    const key = 'arby-chef-quote-cycle';
    const titles = new Set(quotes.map(title));
    try {
      const saved = JSON.parse(store.get(key));
      if (Array.isArray(saved)) seenQuotes = saved.filter(text=>titles.has(text));
    } catch { /* Use the current page's rotation if storage is unavailable. */ }
    const last = seenQuotes.at(-1);
    const seenTitles = new Set(seenQuotes);
    if (seenTitles.size === titles.size) {
      seenQuotes = [];
      seenTitles.clear();
    }
    const choices = quotes.filter(quote=>!seenTitles.has(title(quote)) && title(quote)!==last);
    const quote = choices[Math.floor(Math.random() * choices.length)];
    show(quote);
    seenQuotes.push(title(quote));
    store.set(key, JSON.stringify(seenQuotes));
    store.set(returnKey, JSON.stringify({title:title(quote),art:seen.at(-1)}));
  }
  let lastSuggestion;
  document.addEventListener('click',e=>{
    const prompt = e.target.closest('[data-prompt]');
    if(prompt && !busy) {
      hide();
      if (prompt.closest('#quickActions,.chat-response-actions')) {
        const existing = input.value === lastSuggestion?.combined ? lastSuggestion.original : input.value;
        const text = prompt.dataset.prompt;
        const combined = existing ? text + '\n' + existing : text;
        if (combined.length > input.maxLength) {
          status('Shorten your draft to add a suggestion.',true);
          return;
        }
        lastSuggestion = {original:existing, combined};
        useIngredients(false);
        input.value = combined;
        draft();
        focusDraft();
        input.setSelectionRange(text.length,text.length);
        return;
      }
      const ingredients=prompt.hasAttribute('data-ingredients');
      if(ingredients && (root.dataset.pantry!=='1' || !sourceOptions().pantry || input.value.trim())) {
        useIngredients(true);
        focusDraft();
        return;
      }
      if(input.value.trim()){
        // Keep a partial recipe, dictation or instructions intact. Let the user
        // review the combined prompt before sending anything to their provider.
        useIngredients(false);
        const combined=prompt.dataset.prompt+'\n'+input.value;
        if(combined.length<=input.maxLength) { input.value=combined;draft(); }
        focusDraft();
        return;
      }
      useIngredients(false);
      input.value=prompt.dataset.prompt;
      $('chatComposer').requestSubmit();
    }
  });
  function setBusy(on) {
    busy=on; input.readOnly=on;
    primaryAction();
    voiceShortcut.disabled=on;
    dictation.disabled=on;
    if (on && modelPopover.matches(':popover-open')) modelPopover.hidePopover();
    modelPicker.disabled=model.disabled=effort.disabled=on;
    for (const id of ['renameChat','exportChat','undoChat','deleteChat']) $(id).disabled=on || !conversation;
    $('chatComposer').setAttribute('aria-busy',String(on));
  }
  function pendingTurn() {
    try {
      const turn=JSON.parse(store.get(turnKey()));
      if (/^[a-f0-9]{32}$/.test(turn?.id) && Date.now()-turn.started<86400000) return turn;
    } catch {}
    return null;
  }
  function forgetTurn(turn) {
    if (turn?.id && pendingTurn()?.id===turn.id) store.remove(turnKey());
  }
  async function waitForTurn(turn, signal) {
    // A new page may arrive before the first POST reaches the server. Only
    // poll for its receipt here. Retrying a generation can incur another fee.
    const since=Date.now();
    let delay=500;
    let errors=0;
    status('Checking your reply…');
    while (true) {
      let result;
      try {
        result=await request('/api/conversations/turns/'+turn.id, undefined, {signal,cache:'no-store'});
        errors=0;
      } catch(error) {
        if (error.status===400) forgetTurn(turn);
        if (signal.aborted || ++errors>=4 || (error.status>=400 && error.status<500)) throw error;
      }
      if (result?.status==='done') return result.conversation;
      if (result?.status==='failed' || (result?.status==='missing' && Date.now()-since>6000)) {
        forgetTurn(turn);
        throw new Error('No reply saved. You can try again.');
      }
      if (Date.now()-since>250000) throw new Error('Check your chat history for this reply.');
      await new Promise(resolve=>setTimeout(resolve,delay));
      if (signal.aborted) throw new DOMException('Stopped waiting','AbortError');
      delay=Math.min(delay*1.5,4000);
    }
  }
  // The original POST remains authoritative. A separate read-only stream can
  // disappear when the page closes without cancelling the paid generation.
  function watchPreview(turn, parent) {
    const node=messages.querySelector('.pending-reply');
    if (!turn.preview || !node) return ()=>{};
    const observer=new AbortController();
    const {signal}=observer;
    const stop=()=>observer.abort();
    parent.addEventListener('abort',stop,{once:true});
    let frame, content='';
    const paint=()=>{
      frame=null;
      if (!node.isConnected || signal.aborted || !content) return;
      const pinned=nearChatEnd();
      node.classList.add('receiving');
      node.replaceChildren(markdown(content, true));
      if (pinned) window.scrollTo({top:document.documentElement.scrollHeight,behavior:'instant'});
    };
    async function read(){
      for (const delay of [650,950]) {
        await new Promise(resolve=>setTimeout(resolve,delay));
        if (signal.aborted || !node.isConnected) return;
        const response=await fetch('/api/conversations/turns/'+turn.id+'/preview',{signal,cache:'no-store'});
        if (response.status===204) continue;
        if (!response.ok || !response.body || !response.headers.get('content-type')?.includes('application/x-ndjson')) return;
        const reader=response.body.getReader(), decode=new TextDecoder();
        let buffer='';
        while (!signal.aborted && node.isConnected) {
          const {value,done}=await reader.read();
          if (done) break;
          buffer+=decode.decode(value,{stream:true});
          const lines=buffer.split('\n');
          buffer=lines.pop();
          for (const line of lines) {
            const part=JSON.parse(line);
            if (typeof part!=='string' || !part) continue;
            if (!content) status();
            content+=part;
            frame??=requestAnimationFrame(paint);
          }
        }
        return;
      }
    }
    read().catch(()=>{}); // The validated result or receipt still arrives independently.
    return ()=>{parent.removeEventListener('abort',stop);stop();if(frame) cancelAnimationFrame(frame);};
  }
  function showReply(turn, result, preserveDraft=turn.live) {
    const streamed = messages.querySelector('.pending-reply.receiving');
    const position = !nearChatEnd() ? 'preserve' : streamed ? 'end' : 'reply';
    const previousKey=draftKey();
    conversation=result;
    if (turn.started >= freshChatTime()) setFreshChatTime(null);
    if (turn.thread==='new') {
      closePicks();
      window.history.replaceState({},'','/chat?id='+conversation.id);
      store.set(settingsKey(), JSON.stringify(turn.settings));
      if (preserveDraft) {
        // Keep a draft edited after stopping or while speaking to Arby.
        draft();
        useIngredients(!ingredientsBox.hidden);
      }
    }
    if (!preserveDraft || turn.thread==='new') {
      store.remove(previousKey);
      store.remove(previousKey+':ingredients');
    }
    forgetTurn(turn);
    restoreEngine();
    status(Number.isFinite(result.credits_left)
      ? result.credits_left + ' beta credits left this month. Built-in is free.' : '');
    render('',position);
    if (position==='reply') messages.lastElementChild?.classList.add('arrived');
    if (!turn.live) {
      const latest = messages.lastElementChild;
      const answer = latest?.querySelector('.message-body')?.innerText.trim() || '';
      const summary = answer.length > 240 ? answer.slice(0,240).replace(/\s+\S*$/, '') + '…' : answer;
      const action = latest?.querySelector('.proposal-actions .primary');
      replyNotice.textContent = [summary || 'Response ready.', action && 'Draft ready to review.'].filter(Boolean).join(' ');
    }
    return conversation.messages.at(-1);
  }
  async function resumeTurn(turn, hasHandoff=false) {
    controller=new AbortController();
    setBusy(true);
    const preserveDraft=hasHandoff || turn.live || (input.value.trim()!=='' && input.value.trim()!==turn.typed);
    if(!preserveDraft) input.value='';
    render(turn.typed || '');
    const stopPreview=watchPreview(turn,controller.signal);
    try {
      const result=await waitForTurn(turn,controller.signal);
      return showReply(turn,result,preserveDraft);
    } catch(error) {
      if(!preserveDraft) {
        input.value=turn.typed;
        useIngredients(turn.ingredients);
        draft();
      }
      render();
      status(error.name==='AbortError'?'Stopped waiting. Check your chats for the reply.':error.message,true);
    } finally {stopPreview();controller=null;setBusy(false);size();}
  }
  async function send(typed, live=false) {
    if(busy || !typed || !allowSend(live?()=>send(typed,true):()=>$('chatComposer').requestSubmit())) return;
    const previous=pendingTurn();
    if(!live && previous?.typed===typed && previous.thread===(conversation?.id || 'new') &&
        (conversation || previous.started>=freshChatTime())) {
      return resumeTurn(previous);
    }
    const asIngredients=!live && !ingredientsBox.hidden && !/^https?:\/\/\S+$/i.test(typed);
    const text=asIngredients?'What can I make with '+typed:typed;
    if(text.length>input.maxLength){status('Shorten this list a little before sending.',true);return;}
    let proposal_edit;
    try {proposal_edit=followup();}
    catch {status('Check the advanced edits or reset the draft to continue.',true);return;}
    const originalKey=draftKey(); draft();
    controller=new AbortController(); setBusy(true);
    status();
    let stopPreview;
    try{
      await ensureKitchen();
      if (!live && /^https?:\/\/\S+$/i.test(text)){
        if (document.body.dataset.role==='viewer') throw new Error('Switch to My kitchen to import this link.');
        if (document.body.classList.contains('guest-mode')) throw new Error('Sign in to import a website, or paste the recipe text here.');
        const data=new FormData(); data.set('kind','link'); data.set('url',text);
        const result=await request('/library/import-review',data,{signal:controller.signal});
        if(!store.set('arby-recipe-import:'+userScope(),JSON.stringify(result))) throw new Error('Enable browser storage to import this link.');
        store.remove(originalKey); location.assign('/library/add?import=1'); return;
      }
      updateEngine();
      const id=Array.from(crypto.getRandomValues(new Uint8Array(16)),byte=>byte.toString(16).padStart(2,'0')).join('');
      const turn={id,thread:conversation?.id || 'new',started:Date.now(),live,typed:live?'':typed,
        ingredients:asIngredients,settings:engineSettings(),preview:external() && !live && !!window.ReadableStream};
      store.set(turnKey(), JSON.stringify(turn));
      if (!live){useIngredients(false);input.value='';}
      render(text);
      stopPreview=watchPreview(turn,controller.signal);
      const payload={
        preview:turn.preview,request_id:id,message:text,model_id:model.value,proposal_edit,context:{...sourceOptions(),today:localDateISO(),
          providerOptIn:external(),expectedModel:model.value,expectedRecipient:recipient(),effort:modelEffort(live),live,
          typedEffort:live ? turn.settings.effort : undefined,
          shareThread:transferring() && approvedTransfer===transferKey() ? lastReply().id : null}
      };
      // keepalive lets the browser finish uploading a normal message during
      // navigation. Large pasted recipes exceed the browser's 64 KiB quota.
      const keepalive=new Blob([JSON.stringify(payload)]).size<=64000;
      let result;
      try {
        result=await request('/api/conversations/'+turn.thread+'/messages',payload,{signal:controller.signal,keepalive});
      } catch(error) {
        if(controller.signal.aborted) throw error;
        if(error.status>=400 && error.status<500) {
          forgetTurn(turn);
          throw error;
        }
      }
      if (!result || result.status==='pending') result=await waitForTurn(turn,controller.signal);
      return showReply(turn,result);
    } catch(error){
      if (!live){ input.value=typed; useIngredients(asIngredients); draft(); }
      render();
      status(error.name==='AbortError'?'Stopped waiting. Check your chats for the reply.':error.message,true);
    } finally {stopPreview?.();controller=null;setBusy(false);size();}
  }
  // The image never leaves this page. Only explicitly inserted text becomes a draft.
  const photo = $('photoDraft'), file = $('chatPhoto'), review = photo.querySelector('details');
  const scanText = review.querySelector('p');
  const thumbnail = new Image(44,44);
  thumbnail.alt = '';
  const clearPreview = () => {
    if (thumbnail.src) URL.revokeObjectURL(thumbnail.src);
    thumbnail.removeAttribute('src');
    thumbnail.remove();
    review.open = false;
    scanText.textContent = '';
    photo.hidden = review.hidden = $('insertPhotoText').hidden = true;
  };
  const removePhoto = () => {
    photo.querySelector('[data-stop-scan]').click();
    clearPreview();
    file.value = '';
  };
  $('attachPhoto').onclick = () => { hide(); file.click(); };
  file.addEventListener('change', () => {
    const image = file.files[0];
    if (!image) return;
    clearPreview();
    if (image.size <= 18000000 && /^image\/(jpeg|png|webp|heic|heif)$/i.test(image.type)) {
      thumbnail.src = URL.createObjectURL(image);
      photo.prepend(thumbnail);
    }
    photo.hidden = false;
  }, {capture:true});
  photo.addEventListener('rb-printed',event=>{
    scanText.textContent = event.detail;
    review.hidden = $('insertPhotoText').hidden = false;
    review.open = true;
  });
  $('removePhoto').onclick = () => { removePhoto(); focusDraft(); };
  $('insertPhotoText').onclick = () => {
    const text = [input.value,scanText.textContent].filter(Boolean).join('\n');
    if (text.length > input.maxLength) {status('Shorten the draft before inserting this text.',true);return;}
    input.value = text;
    removePhoto();
    draft();
    focusDraft();
  };
  addEventListener('pagehide',removePhoto);
  $('chatComposer').onsubmit=event=>{
    if (!photo.hidden) {
      event.preventDefault();
      showToast('Insert the scanned text or remove the photo before sending.','info');
      return;
    }
    event.preventDefault();
    if ($('chatComposer').querySelector('.mic[aria-pressed=true]')) return;
    send(input.value.trim());
  };
  let voice;
  if (window.ArbyVoice) {
    voice=window.ArbyVoice({
      allowSend:()=>allowSend(()=>$('voiceChat').click()),
      onExit:size,
      ask: async text => {
        const reply = await send(text,true);
        if (!reply) throw new Error($('chatStatus').textContent || 'Try again in chat.');
        return reply;
      },
      cancel: () => controller?.abort(),
      engine: () => {
        if (!external()) return 'Built-in · No AI credits used';
        const level = [...effort.options].find(option => option.value === modelEffort(true))?.textContent;
        return [destination().textContent, level, 'Each turn uses AI'].filter(Boolean).join(' · ');
      }
    });
  }
  $('stopChat').onclick=()=>controller?.abort();
  $('useSuggestedQuestion').onclick=useSuggestedQuestion;
  input.oninput=draft;
  input.onkeydown=event=>{
    if(event.key==='Escape' && root.classList.contains('editing')){
      event.preventDefault();
      collapseEditor();
      return;
    }
    if (event.key==='Tab' && !event.repeat && !event.isComposing &&
        !event.shiftKey && !event.ctrlKey && !event.altKey && !event.metaKey &&
        useSuggestedQuestion()) {
      event.preventDefault();
      return;
    }
    if(event.key==='Enter' && !event.isComposing && !event.shiftKey &&
        (event.metaKey || event.ctrlKey || matchMedia('(pointer:fine)').matches)){
      event.preventDefault();$('chatComposer').requestSubmit();
    }
  };
  // Start after the welcome is visible. WKWebView may have finished loading
  // the stylesheet several seconds before SwiftUI removes its opening cover.
  function moveEmber(){
    if (document.hidden) {
      document.addEventListener('visibilitychange',moveEmber,{once:true});
      return;
    }
    if (!root.dataset.ready || document.body.classList.contains('chatting') ||
        root.matches('.voicing,.editing') || document.querySelector('dialog[open]') ||
        document.documentElement.hasAttribute('data-still')) return;
    const background = document.querySelector('.ember-wash');
    if (!background) return;
    // A foreground event or New can arrive during the previous animation.
    // Replace only this decorative layer so neither scroll nor drafts change.
    const next = background.cloneNode();
    next.classList.add('moving');
    next.addEventListener('animationend',()=>next.classList.remove('moving'),{once:true});
    next.addEventListener('animationcancel',()=>next.classList.remove('moving'),{once:true});
    background.replaceWith(next);
  }
  let returningHome = document.body.classList.contains('agent-return');
  function homeVisible(){
    if (!returningHome) moveEmber();
    returningHome = false;
  }
  document.addEventListener('rb-agent-visible',homeVisible);
  function startFreshChat(){
    if (busy) return;
    closeTransfer();
    voice?.end();
    removePhoto();
    draft();
    conversation=null;
    setFreshChatTime(Date.now());
    window.history.pushState({rbThread:true},'','/chat');
    input.value=store.get(draftKey()) || '';
    useIngredients(store.get(draftKey()+':ingredients')==='yes');
    restoreEngine();
    collapseEditor();
    document.body.classList.remove('agent-return');
    rotateGreeting();
    refreshPicks();
    lastSuggestion=null;
    status();focus(false);render();
    moveEmber();
    window.scrollTo({top:0,behavior:'instant'});
  }
  document.querySelector('#historySheet .history-new')?.addEventListener('click', event=>{
    if (busy || event.button || event.metaKey || event.ctrlKey || event.altKey || event.shiftKey) return;
    event.preventDefault();
    hide();
    startFreshChat();
    if (!event.detail && !window.RBAgent?.active) $('askHistory').focus({preventScroll:true});
  });
  $('freshThread').onclick=()=>{
    const target=model.value;
    const level=effort.value;
    const carry=input.value;
    const asIngredients=!ingredientsBox.hidden;
    startFreshChat();
    selectModel(target);
    effort.value=level;
    updateEngine(false);
    if (carry && !input.value) {
      input.value=carry;
      useIngredients(asIngredients);
      draft();
    }
    focusDraft();
  };
  window.addEventListener('popstate',()=>{
    if(new URLSearchParams(location.search).get('id')!==(conversation?.id || null)) location.reload();
  });
  function focus(active){
    document.body.classList.toggle('chat-focus',active);
    const control=$('focusChat');
    control.setAttribute('aria-pressed',String(active));
    control.setAttribute('aria-label',active?'Exit full screen':'Full screen');
    control.title=active?'Exit full screen':'Full screen';
    control.innerHTML=icon(active?'minimize-2':'maximize-2')+'<span>'+control.title+'</span>';
  }
  $('focusChat').onclick=()=>{hide();focus(!document.body.classList.contains('chat-focus'));};
  document.addEventListener('keydown',event=>{
    if (event.defaultPrevented || event.key!=='Escape') return;
    if (modelPopover.matches(':popover-open')) {
      event.preventDefault();
      modelPopover.hidePopover();
      modelPicker.focus({preventScroll:true});
    } else if (!document.querySelector('dialog[open]')) {
      focus(false);
    }
  });
  document.addEventListener('rb-chat-updated',({detail})=>{
    if (conversation?.id!==detail.id) return;
    if (detail.title) {
      conversation.title=detail.title;
      conversation.title_source=detail.title_source;
    }
    if (typeof detail.pinned==='boolean') conversation.pinned=detail.pinned;
  });
  document.addEventListener('rb-chat-deleted',({detail})=>{
    if (conversation?.id!==detail) return;
    for(const row of conversation.messages) if(row.proposal)forgetEdit(row.proposal);
    location.replace('/chat?new=1');
  });
  $('renameChat').onclick=async()=>{
    if(!conversation || busy) return;
    await submit($('renameChat'),async()=>{
      if (await window.RB.renameConversation(conversation)) hide();
    },'');
  };
  $('exportChat').onclick=()=>{
    if(!conversation) return;
    const url=URL.createObjectURL(new Blob([JSON.stringify(conversation,null,2)],{type:'application/json'}));
    const a=el('a');a.href=url;a.download='arby-conversation.json';a.click();
    setTimeout(()=>URL.revokeObjectURL(url),1000);hide();
  };
  $('deleteChat').onclick=async()=>{
    if(!conversation || busy) return;
    await submit($('deleteChat'),()=>window.RB.deleteConversation(conversation),'');
  };
  async function undo(id){
    if(busy) return;
    hide();
    try{
      await request('/api/workspace/undo',{proposal_id:id});
      conversation=await request('/api/conversations/'+conversation.id);
      RB.activity?.clear();
      render();showToast('Change undone.');
    } catch(error){showToast(error.message,'error');}
  }
  $('undoChat').onclick=()=>{if(confirm('Undo the last saved suggestion across all chats?')) undo();};
  async function start(){
    const query=new URLSearchParams(location.search);
    const promptKey='rb-prompt:'+document.body.dataset.account+':'+document.body.dataset.kitchen;
    let prepared='';
    if (!query.has('new')) {
      try {
        const item=JSON.parse(store.get(promptKey));
        if (item && item.thread===(query.get('id')||'') && Date.now()-item.at<60000 && typeof item.text==='string') prepared=item.text;
      } catch {}
    }
    store.remove(promptKey);
    const pending=pendingTurn();
    const fresh=query.get('new')==='1';
    if (fresh) {
      window.history.replaceState({},'','/chat');
      setFreshChatTime(Date.now());
    }
    const freshAt=freshChatTime();
    restoreEngine();
    const resume=!fresh && pending && !query.has('prompt') && !query.has('add') &&
      (query.has('id') || pending.started>=freshAt) &&
      (!query.has('id') || query.get('id')===pending.thread);
    const target=query.get('id') || (resume && pending.thread!=='new' ? pending.thread : null);
    // Restore explicit handoffs and unsent text before waiting on the ranking
    // request. A late result must never replace edits, including an empty draft.
    const handoff = prepared || query.get('prompt');
    const restoreNow = !target && !resume;
    const initialDraft = restoreNow && (handoff || store.get(draftKey()));
    function restoreDraft(text) {
      if (input.value) return;
      input.value = (text || '').slice(0,input.maxLength);
      if (!handoff && store.get(draftKey()+':ingredients')==='yes') useIngredients(true);
      if (handoff) {
        const existing=store.get(draftKey());
        // While a turn is pending its sent text doubles as a retry draft.
        // Keep only genuine unsent edits alongside a new kitchen question.
        if (existing && existing!==input.value && !(resume && existing.trim()===pending.typed)) {
          const combined=existing+'\n'+input.value;
          input.value=combined.length<=input.maxLength ? combined : existing;
          if (combined.length>input.maxLength) status('Your current draft is too long to add this suggestion.',true);
        }
        draft();
        focusDraft();
      } else size();
    }
    if (restoreNow) restoreDraft(initialDraft);
    let ranking;
    if(target){
      setBusy(true);status('Opening your chat…');
      try {
        conversation=await request('/api/conversations/'+encodeURIComponent(target));
        if(!query.has('id')) window.history.replaceState({},'','/chat?id='+conversation.id);
        status();
      }
      catch(e){
        if(e.status===400)forgetTurn(pending);
        status(e.message,true);
      }
      finally {setBusy(false);}
    } else if (!resume) {
      const home=location.pathname==='/' || location.pathname==='/welcome';
      const canResume=home && !fresh && !freshAt && !prepared &&
        !query.has('prompt') && !query.has('add') && !initialDraft;
      const initialModel=model.value;
      ranking=await loadPicks(canResume);
      if (canResume && !freshChatTime() && ranking?.conversation?.messages?.length && !input.value &&
          document.activeElement!==input && model.value===initialModel && !document.querySelector('dialog[open], :popover-open')) {
        conversation=ranking.conversation;
        window.history.replaceState({},'','/chat?id='+encodeURIComponent(conversation.id));
      }
    }
    if (conversation) restoreEngine();
    if(!conversation?.messages?.length){
      showPicks(fresh,ranking);
      rotateGreeting();
    }
    if (!restoreNow || conversation) restoreDraft(handoff || store.get(draftKey()));
    if(resume && (!target || conversation)) {
      await resumeTurn(pending, Boolean(prepared));
      return;
    }
    render();
    if(query.get('add')) show('quickMenu');
  }
  start().finally(()=>{
    root.dataset.ready='true';
    document.dispatchEvent(new CustomEvent('rb-chat-ready'));
    if (!window.RBPhone || !navigator.userAgent.includes('RBAgent/1')) homeVisible();
  });
})();
