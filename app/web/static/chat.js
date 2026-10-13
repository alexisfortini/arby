/* Saved conversations and explicitly reviewed kitchen changes. */
(() => {
  const root = document.getElementById('chatWorkspace');
  if (!root) return;
  const $ = id => document.getElementById(id);
  const messages = $('chatMessages'), input = $('chatInput'), welcome = messages.innerHTML;
  let conversation = null, busy = false, controller = null;
  const draftKey = () => `arby-chat-draft:${root.dataset.user}:${document.body.dataset.kitchen}:${conversation?.id || 'new'}`;
  const status = (text = '', error = false) => { $('chatStatus').textContent = text; $('chatStatus').dataset.error = String(error); };
  const el = (tag, className, text) => { const n = document.createElement(tag); if (className) n.className = className; if (text !== undefined) n.textContent = text; return n; };
  const escape = text => String(text).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  // Only a small, escaped Markdown subset is rendered. Raw HTML is never accepted.
  function inline(text) {
    return escape(text).replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+|\/(?!\/)[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>').replace(/`([^`]+)`/g, '<code>$1</code>').replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>').replace(/\*([^*]+)\*/g, '<em>$1</em>');
  }
  function markdown(text) {
    const container = el('div', 'message-body');
    let code = null, list = null, table = null;
    const lines = String(text).split('\n');
    lines.forEach((line, index) => {
      if (line.startsWith('```')) { if (code) code = null; else { code = el('pre'); container.append(code); } list = null; return; }
      if (code) { code.textContent += line + '\n'; return; }
      if (line.includes('|') && (table || /^\s*\|?\s*:?-{3}/.test(lines[index + 1] || ''))) {
        if (/^\s*\|?\s*:?-{3}/.test(line)) return;
        const header = !table;
        if (!table) { const scroll = el('div', 'message-table'); table = el('table'); scroll.append(table); container.append(scroll); }
        const row = el('tr'); line.replace(/^\s*\||\|\s*$/g, '').split('|').forEach(value => { const cell = el(header ? 'th' : 'td'); cell.innerHTML = inline(value.trim()); row.append(cell); }); table.append(row); return;
      }
      table = null;
      const heading = line.match(/^(#{1,4})\s+(.+)/), item = line.match(/^\s*(?:[-*]|(\d+)\.)\s+(.+)/);
      if (item) { const tag = item[1] ? 'OL' : 'UL'; if (!list || list.tagName !== tag) { list = el(tag.toLowerCase()); container.append(list); } const li = el('li'); li.innerHTML = inline(item[2]); list.append(li); return; }
      list = null;
      if (!line.trim()) return;
      const node = el(heading ? `h${Math.min(4, heading[1].length + 1)}` : line.startsWith('> ') ? 'blockquote' : 'p');
      node.innerHTML = inline(heading ? heading[2] : line.replace(/^> /, ''));
      container.append(node);
    });
    return container;
  }
  async function api(path, options = {}) {
    const response = await fetch(path, { ...options, headers: { 'Content-Type': 'application/json', ...options.headers } });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(response.status === 401 ? 'Your session expired. Sign in again in another tab, then retry; your draft is saved on this device.' : data.message || data.error || `Request failed (${response.status}). Try again.`);
    return data;
  }
  function saveDraft() { try { localStorage.setItem(draftKey(), input.value); $('draftStatus').textContent = 'Draft saved on this device'; } catch { $('draftStatus').textContent = 'Device storage unavailable'; } }
  function restoreDraft() { try { input.value = localStorage.getItem(draftKey()) || ''; } catch { input.value = ''; } }
  async function history() {
    const rows = await api('/api/conversations'); $('conversationList').replaceChildren();
    if (!rows.length) $('conversationList').append(el('p', 'workspace-eyebrow', 'Your conversations will appear here.'));
    rows.forEach(row => { const button = el('button', '', row.title); button.type = 'button'; button.title = row.title; if (row.id === conversation?.id) button.setAttribute('aria-current', 'page'); button.onclick = () => { if (!busy) open(row.id).catch(error => status(error.message, true)); }; $('conversationList').append(button); });
  }
  function button(text, callback, cls = 'workspace-button') { const b = el('button', cls, text); b.type = 'button'; b.onclick = callback; return b; }
  async function copyText(text) {
    try { await navigator.clipboard.writeText(text); status('Copied to clipboard.'); }
    catch { const field = el('textarea'); field.value = text; document.body.append(field); field.select(); const copied = document.execCommand('copy'); field.remove(); status(copied ? 'Copied to clipboard.' : 'Clipboard unavailable. Select the message text to copy it.', !copied); }
  }
  function proposalView(proposal) {
    const box = el('section', 'proposal');
    box.append(el('h3', 'proposal-title', proposal.status === 'pending' ? 'Review proposed changes' : `Proposal ${proposal.status}`));
    const list = el('ul'); proposal.actions.forEach(a => list.append(el('li', '', a.summary))); box.append(list);
    const details = el('details'), summary = el('summary', '', 'Inspect or edit the exact changes'); details.append(summary);
    const editor = el('textarea'); editor.setAttribute('aria-label', 'Proposed changes as JSON'); editor.spellcheck = false; editor.value = JSON.stringify(proposal.actions, null, 2); editor.readOnly = proposal.status !== 'pending'; details.append(editor); box.append(details);
    const editable = structuredClone(proposal.actions);
    editable.forEach(action => {
      const recipe = action.tool === 'set_meal' ? action.payload.meal_data : action.tool === 'save_recipe' ? action.payload.recipe : null;
      if (!recipe) return;
      const review = el('details', 'proposal-recipe'); review.append(el('summary', '', recipe.name || action.summary));
      const fields = el('div', 'proposal-recipe-fields');
      [['name','Recipe name'],['servings','Servings'],['ingredients','Ingredients · one per line'],['instructions','Instructions · one per line'],['notes','Notes']].forEach(([key, title]) => {
        if (!(key in recipe)) return;
        const label = el('label', '', title), field = el(['ingredients','instructions','notes'].includes(key) ? 'textarea' : 'input');
        field.value = Array.isArray(recipe[key]) ? recipe[key].join('\n') : recipe[key] ?? '';
        field.readOnly = proposal.status !== 'pending';
        if (key === 'servings') { field.type = 'number'; field.min = '0.25'; field.max = '1000'; field.step = '0.25'; }
        field.oninput = () => { recipe[key] = ['ingredients','instructions'].includes(key) ? field.value.split('\n').map(s => s.trim()).filter(Boolean) : key === 'servings' ? Number(field.value) : field.value; editor.value = JSON.stringify(editable, null, 2); };
        label.append(field); fields.append(label);
      });
      review.append(fields); box.insertBefore(review, details);
    });
    summary.textContent = 'Advanced: inspect or edit all action fields';
    editor.addEventListener('input', () => { box.querySelectorAll('.proposal-recipe-fields input, .proposal-recipe-fields textarea').forEach(field => field.readOnly = true); summary.textContent = 'Advanced editing active · the JSON below will be applied'; });
    if (proposal.status === 'pending') {
      const controls = el('div', 'proposal-actions');
      async function review(decision) {
        if (busy) return;
        let actions;
        try { actions = JSON.parse(editor.value); } catch { status('The edited changes are not valid JSON. Correct the formatting before applying.', true); editor.focus(); return; }
        setBusy(true); status(decision === 'apply' ? 'Applying reviewed changes…' : 'Dismissing proposal…');
        try {
          conversation = await api(`/api/conversations/${conversation.id}/proposals/${proposal.id}`, { method: 'POST', body: JSON.stringify({ decision, actions }) });
          render(); status(decision === 'apply' ? 'Changes saved. Open Calendar, Pantry, or Library to see them. Undo is available in Conversation options until the next kitchen change.' : 'Proposal dismissed.');
        } catch (error) { status(error.message, true); } finally { setBusy(false); }
      }
      controls.append(button('Apply changes', () => review('apply'), 'workspace-send'), button('Dismiss', () => review('dismiss'))); box.append(controls);
    }
    return box;
  }
  function render() {
    $('conversationTitle').textContent = conversation?.title || 'Your kitchen, in conversation.';
    messages.replaceChildren();
    if (!conversation?.messages.length) { messages.innerHTML = welcome; wireSuggestions(); }
    else conversation.messages.forEach(message => {
      const article = el('article', 'chat-message'); article.dataset.role = message.role;
      const label = el('div', 'chat-message-label', message.role === 'user' ? 'YOU' : 'ARBY');
      label.append(button('Copy', () => copyText(message.content), 'message-copy')); article.append(label, markdown(message.content));
      if (message.proposal) article.append(proposalView(message.proposal)); messages.append(article);
    });
    window.renderLucide?.(); messages.scrollTop = conversation?.messages.length ? messages.scrollHeight : 0;
  }
  function wireSuggestions() { messages.querySelectorAll('[data-prompt]').forEach(b => b.onclick = () => { input.value = b.dataset.prompt; saveDraft(); input.focus(); }); }
  async function open(id) {
    saveDraft(); conversation = await api('/api/conversations/' + encodeURIComponent(id));
    window.history.replaceState({}, '', '/chat?id=' + conversation.id); restoreDraft(); render(); status(); await history();
  }
  function setBusy(value) { busy = value; $('sendChat').disabled = value || $('chatModel').disabled; $('newChat').disabled = value; $('stopChat').hidden = !value || !controller; input.readOnly = value; }
  $('chatComposer').onsubmit = async event => {
    event.preventDefault(); if (busy || !input.value.trim() || $('chatModel').disabled) return;
    const text = input.value.trim(); saveDraft(); setBusy(true); status('Arby is preparing a response. Your kitchen will stay unchanged until you approve a proposal.');
    try {
      if (!conversation) { conversation = await api('/api/conversations', { method: 'POST', body: '{}' }); saveDraft(); window.history.replaceState({}, '', '/chat?id=' + conversation.id); }
      controller = new AbortController(); setBusy(true);
      const selection = {}; root.querySelectorAll('[data-context]').forEach(c => selection[c.dataset.context] = c.checked);
      conversation = await api(`/api/conversations/${conversation.id}/messages`, { method: 'POST', signal: controller.signal, body: JSON.stringify({ message: text, model_id: $('chatModel').value, context: selection }) });
      input.value = ''; saveDraft(); try { localStorage.removeItem(`arby-chat-draft:${root.dataset.user}:${document.body.dataset.kitchen}:new`); } catch {}
      render(); await history(); status();
    } catch (error) { status(error.name === 'AbortError' ? 'Stopped waiting. The provider may still finish and save the reply. Reopen this conversation before sending again. No proposed changes are applied automatically.' : error.message, error.name !== 'AbortError'); }
    finally { controller = null; setBusy(false); input.focus(); }
  };
  $('stopChat').onclick = () => controller?.abort();
  input.addEventListener('input', saveDraft);
  input.addEventListener('keydown', event => { if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) { event.preventDefault(); $('chatComposer').requestSubmit(); } });
  $('newChat').onclick = () => { if (busy) return; saveDraft(); conversation = null; window.history.replaceState({}, '', '/chat'); restoreDraft(); render(); history().catch(e => status(e.message, true)); status(); input.focus(); };
  function setFocus(active) {
    document.body.classList.toggle('chat-focus', active);
    $('focusChat').setAttribute('aria-label', active ? 'Exit full screen' : 'Open full screen');
    $('focusChat').setAttribute('aria-pressed', String(active));
    $('focusChat').title = active ? 'Exit full screen (Esc)' : 'Open full screen';
    $('focusChatLabel').textContent = active ? 'Exit full screen' : 'Full screen';
    $('focusChat').querySelector('svg').setAttribute('data-lucide', active ? 'minimize-2' : 'maximize-2');
    window.renderLucide?.();
  }
  $('focusChat').onclick = () => setFocus(!document.body.classList.contains('chat-focus'));
  document.addEventListener('keydown', e => { if (e.key === 'Escape') { setFocus(false); root.querySelectorAll('details.chat-menu, details.context-picker').forEach(d => d.open = false); } });
  $('renameChat').onclick = async () => {
    if (!conversation || busy) return; const title = prompt('Conversation name', conversation.title); if (!title?.trim()) return;
    try { conversation = await api('/api/conversations/' + conversation.id, { method: 'PATCH', body: JSON.stringify({ title }) }); render(); await history(); } catch (e) { status(e.message, true); }
  };
  $('deleteChat').onclick = async () => {
    if (!conversation || busy || !confirm('Delete this conversation? Applied kitchen changes will stay saved. Export the conversation first if you want a copy.')) return;
    try { await api('/api/conversations/' + conversation.id, { method: 'DELETE' }); try { localStorage.removeItem(draftKey()); } catch {} input.value = ''; $('newChat').click(); status('Conversation deleted.'); } catch (e) { status(e.message, true); }
  };
  $('exportChat').onclick = () => {
    if (!conversation) return; const url = URL.createObjectURL(new Blob([JSON.stringify(conversation, null, 2)], { type: 'application/json' })); const link = el('a'); link.href = url; link.download = 'arby-conversation.json'; link.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
  };
  $('undoChat').onclick = async () => {
    if (busy || !confirm('Undo the most recent applied AI proposal? This is available only if your kitchen has not changed since it was applied.')) return;
    try { await api('/api/workspace/undo', { method: 'POST', body: '{}' }); if (conversation) { conversation = await api('/api/conversations/' + conversation.id); render(); } status('Last applied changes undone.'); } catch (e) { status(e.message, true); }
  };
  const query = new URLSearchParams(location.search); restoreDraft();
  if (query.get('id')) open(query.get('id')).catch(e => status(e.message, true));
  else { if (query.get('prompt')) { input.value = query.get('prompt').slice(0, 12000); saveDraft(); } render(); history().catch(e => status(e.message, true)); }
})();
