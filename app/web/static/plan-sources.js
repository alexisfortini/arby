// Local matching defaults never become permission to send data to a provider.
(() => {
  const panel = document.getElementById('planSources');
  if (!panel) return;
  const {model, mix, providerOptIn} = panel.form.elements;
  const inputs = [...panel.querySelectorAll('[data-ai]')];
  const note = document.getElementById('planSourceNote');
  let mode;
  function sync() {
    const useLibrary = mix.value === '0' || (mix.value !== '100' && panel.dataset.library === '1');
    const next = useLibrary || model.value === 'builtin' ? 'local' : 'ai';
    if (mode !== next) {
      for (const input of inputs) {
        if (mode) input.dataset[mode] = Number(input.checked);
        input.checked = input.dataset[next] === '1';
      }
      mode = next;
    }
    providerOptIn.checked = mode === 'ai';
    const name = model.selectedOptions[0].textContent;
    document.getElementById('draftDestination').textContent = mode === 'ai'
      ? 'Draft with '+name+'. Review shared details in Customize.'
      : useLibrary ? 'From your saved recipes · no AI usage' : 'Built-in suggestions · no AI usage';
    note.textContent = mode === 'ai'
      ? 'Your model receives the request and checked sources. For a shared kitchen, ask members before sharing.'
      : 'These details stay in Arby.';
  }
  model.addEventListener('change', sync);
  mix.addEventListener('change', sync);
  sync();
})();
