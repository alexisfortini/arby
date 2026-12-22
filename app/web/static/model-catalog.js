/* Metadata only. Keep drafts and the current recipient intact during discovery. */
(() => {
  'use strict';
  const { $, $$, request, submit } = window.RB;
  const button = $('#refreshModels');
  const status = $('#modelResult');
  const providers = {google:'Google', openai:'OpenAI', anthropic:'Anthropic', xai:'xAI'};

  function updateChoices(models) {
    const available = new Set(models.map(model => model.id));
    $('#chatModel')?.dispatchEvent(new CustomEvent('arby:models', {
      detail:models.map(model => ({...model, providerName:providers[model.provider] || 'Your provider'}))
    }));
    for (const select of $$('#assistantSettings select')) {
      for (const option of [...select.options]) {
        if (option.selected || ['auto', 'builtin'].includes(option.value)) continue;
        if (!available.has(option.value)) option.remove();
      }
      const known = new Set([...select.options].map(option => option.value));
      for (const model of models) {
        if (known.has(model.id) || model.is_custom || model.included) continue;
        const option = new Option(model.name, model.id);
        option.dataset.recipient = model.recipient;
        option.dataset.provider = providers[model.provider];
        select.add(option);
      }
    }
  }

  async function refresh(automatic) {
    const result = await request('/api/models/refresh', {automatic}, {keepalive:true});
    updateChoices(result.models);
    if (!status) return;
    const errors = result.results.filter(row => row.status !== 'ok');
    if (errors.length) {
      status.textContent = errors.map(row => providers[row.id] + ' · ' + row.msg).join(' ');
    } else if (!automatic) {
      status.textContent = result.results.length ? 'Models updated.' : 'Just checked. Try again in a moment.';
    }
    if (result.changed) {
      const link = document.createElement('a');
      link.href = '/settings?tab=models#modelCatalog';
      link.className = 'inline-link';
      link.textContent = 'View refreshed list';
      status.append(' ', link);
    }
  }

  button?.addEventListener('click', () => submit(button, () => refresh(false), 'Refreshing…', status));
  if (document.currentScript.dataset.refresh === '1') {
    refresh(true).catch(() => {
      if (status) status.textContent = 'Using saved models. Refresh to try again.';
    });
  }
})();
