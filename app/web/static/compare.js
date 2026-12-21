(() => {
  'use strict';
  const { $, $$, esc, request, copyText, submit } = window.RB;
  const form = $('#compareModels'), output = $('#compareResults');
  if (!form?.elements.permission) return;
  const usage = $('#compareUsage'), permission = form.elements.permission, button = $('#compareButton');
  let left = Number(usage.dataset.left);
  const models = () => $$('[data-model]').filter(s => s.value);
  function recipients() {
    const selected = models();
    const count = selected.length;
    usage.textContent = left === null ? 'Couldn’t refresh usage. Reload to check your limits.' :
      left+' personal request'+(left===1?'':'s')+' available now';
    permission.checked = false;
    permission.disabled = !count || count > left;
    $('#recipient').textContent = !count ? 'Choose a model first.' :
      count > left ? 'This selection exceeds your available requests.' :
      'Send to '+selected.map(m => m.dataset.label).join(', ')+' · '+count+' paid request'+(count===1?'':'s')+'.';
    button.textContent = count > 1 ? 'Compare '+count+' models' : count ? 'Try one model' : 'Compare';
    button.disabled = permission.disabled;
  }
  $$('[data-model]').forEach(el => el.onchange = recipients);
  form.elements.prompt.oninput = () => { permission.checked = false; };
  recipients();
  form.onsubmit = async (event) => {
    event.preventDefault();
    const prompt = form.elements.prompt.value.trim();
    if (button.disabled || !permission.checked || !models().length) return;
    if (!prompt) {
      $('#compareStatus').textContent = 'Enter a recipe request first.';
      form.elements.prompt.focus();
      return;
    }
    const selected = models().map(m => ({model:m.value,provider:m.name,name:m.selectedOptions[0].textContent}));
    await submit(button, async () => {
      const controls = [...form.querySelectorAll('input, select, textarea, [data-dictate]')];
      controls.forEach(el => el.disabled = true);
      try {
        const review = selected.map(({model,provider}) => ({model,provider}));
        await request('/settings/compare', {review, permission:true});
        output.replaceChildren();
        await Promise.all(selected.map(async choice => {
          const panel = document.createElement('section');
          panel.className = 'panel stack tight';
          panel.innerHTML = '<h2>'+esc(choice.name)+'</h2><p role="status">Writing a recipe…</p>';
          output.append(panel);
          try {
            const result = await request('/settings/compare', {prompt,model:choice.model,provider:choice.provider,permission:true});
            panel.querySelector('p').textContent = result.seconds+' s · Serves '+result.servings;
            const items = rows => rows.map(row=>'<li>'+esc(row)+'</li>').join('');
            panel.insertAdjacentHTML('beforeend','<h3>'+esc(result.title)+'</h3><ul>'+items(result.ingredients)+'</ul><ol>'+items(result.steps)+'</ol><button class="button soft" type="button">Copy recipe</button>');
            const copy = panel.querySelector('button');
            copy.onclick = () => submit(copy,async()=>{
              const text = [result.title,'Serves '+result.servings,'Ingredients', ...result.ingredients,'Steps', ...result.steps].join('\n');
              await copyText(text);
              window.showToast('Recipe copied.');
            },'Copying…');
          } catch (e) {
            panel.querySelector('p').textContent = e.message;
          }
        }));
      } finally {
        try { left = (await request('/settings/compare?usage=1')).left; }
        catch { left = null; }
        controls.forEach(el => el.disabled = false);
      }
    },'Comparing…',$('#compareStatus'));
    recipients();
  };
})();
