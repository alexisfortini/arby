(() => {
  const form = document.getElementById('recipeEditor');
  if (!form) return;
  const $ = id => document.getElementById(id);
  const key = `arby-recipe-draft:${form.dataset.draftKey}:${document.body.dataset.account || ''}:${document.body.dataset.kitchen || ''}`;
  const fields = [['name','Recipe name'],['category','Category'],['protein','Protein / diet'],['servings','Servings'],['prep_minutes','Prep minutes'],['cook_minutes','Cook minutes'],['ingredients','Ingredients'],['instructions','Instructions'],['notes','Notes'],['tags','Tags']];
  let dirty = false, saving = false, proposal = null, proposalBasis = null, undo = null;
  let scaleBasis = Number(form.elements.servings.value), scaleUndo = null, scaling = false;
  const values = () => Object.fromEntries([...new FormData(form)].filter(([name, value]) => !['csrf_token','image_file'].includes(name) && typeof value === 'string'));
  const display = (name, value) => Array.isArray(value) ? value.join(name === 'tags' ? ', ' : '\n') : String(value ?? '');
  function fill(data) {
    Object.entries(data).forEach(([name, value]) => { const field = form.elements.namedItem(name); if (field && !['csrf_token','revision','id','meal_version','date','meal_type'].includes(name) && field.type !== 'file') field.value = display(name, value); });
    scaleBasis = Number(form.elements.servings.value);
    form.dispatchEvent(new Event('input'));
  }
  function store() { dirty = true; try { sessionStorage.setItem(key, JSON.stringify(values())); $('recipeDraftStatus').textContent = 'Unsaved draft kept in this browser tab.'; } catch { $('recipeDraftStatus').textContent = 'Unsaved changes. Device storage is unavailable.'; } }
  form.addEventListener('input', store);
  try {
    const saved = sessionStorage.getItem(key);
    if (saved) {
      $('recipeDraftStatus').textContent = 'An unsaved draft is available. ';
      const restore = document.createElement('button'); restore.type = 'button'; restore.className = 'underline'; restore.textContent = 'Restore draft';
      restore.onclick = () => { try { fill(JSON.parse(saved)); } catch { $('recipeDraftStatus').textContent = 'This draft could not be read. Your saved recipe is unchanged.'; } }; $('recipeDraftStatus').append(restore);
    }
    $('recipePrompt').value = sessionStorage.getItem(key + ':prompt') || '';
  } catch {}
  try {
    const importKey = 'arby-recipe-import:' + document.body.dataset.account + ':' + document.body.dataset.kitchen;
    const imported = sessionStorage.getItem(importKey);
    if (imported && new URLSearchParams(location.search).get('import') === '1') {
      if (!sessionStorage.getItem(key) || confirm('Replace the unsaved new-recipe draft with this import?')) { fill(JSON.parse(imported)); sessionStorage.removeItem(importKey); $('recipeDraftStatus').textContent = 'Imported draft ready. Review the quantities and instructions before saving.'; }
    }
  } catch {}
  const applyScale = async () => {
    if (saving || scaling) return;
    const target = Number(form.elements.servings.value), previous = form.elements.ingredients.value;
    if (!$('autoScaleRecipe').checked && $('recipeUnits').value === 'original') { scaleBasis = target; return; }
    scaling = true; $('saveRecipeButton').disabled = true; form.elements.servings.disabled = true; form.elements.ingredients.readOnly = true;
    try {
      const response = await fetch('/api/recipes/scale',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({ingredients:previous.split('\n'),from_servings:scaleBasis,to_servings:target,units:$('recipeUnits').value})});
      const result = await response.json(); if(!response.ok) throw new Error(result.message || 'Could not scale these quantities.');
      scaleUndo = {servings:scaleBasis,ingredients:previous}; form.elements.ingredients.value = result.ingredients.join('\n'); scaleBasis = target;
      $('undoRecipeScale').hidden = false; $('recipeScaleStatus').textContent = result.notice + (result.unchanged.length ? ' Check unchanged lines: '+result.unchanged.join('; ') : '');
    } catch(error) { form.elements.servings.value = scaleBasis; $('recipeScaleStatus').textContent = error.message; }
    finally { scaling = false; $('saveRecipeButton').disabled = false; form.elements.servings.disabled = false; form.elements.ingredients.readOnly = false; store(); }
  };
  form.elements.servings.addEventListener('change',applyScale); $('recipeUnits').addEventListener('change',applyScale);
  $('undoRecipeScale').onclick = () => { if(saving || scaling || !scaleUndo) return; fill(scaleUndo); scaleBasis = Number(scaleUndo.servings); scaleUndo = null; $('undoRecipeScale').hidden=true; $('recipeScaleStatus').textContent='Original quantities restored.'; };
  $('recipePrompt').addEventListener('input', () => { try { sessionStorage.setItem(key + ':prompt', $('recipePrompt').value); } catch {} });
  document.querySelectorAll('[data-recipe-prompt]').forEach(button => button.onclick = () => { $('recipePrompt').value = button.dataset.recipePrompt; $('recipePrompt').dispatchEvent(new Event('input')); $('recipePrompt').focus(); });
  window.addEventListener('beforeunload', event => { if (dirty || saving) { event.preventDefault(); event.returnValue = ''; } });
  form.addEventListener('submit', async event => {
    event.preventDefault(); if (saving || scaling) return;
    const asCopy = event.submitter?.value === 'copy', data = new FormData(form);
    if (asCopy) data.set('name', String(data.get('name')).slice(0,193) + ' (copy)');
    store(); saving = true;
    const controls = [...form.elements].map(control => [control, control.disabled]);
    controls.forEach(([control]) => control.disabled = true); form.setAttribute('aria-busy', 'true');
    $('recipeSaveStatus').textContent = asCopy ? 'Saving a new copy…' : 'Saving…'; $('recipeSaveStatus').dataset.error = 'false';
    try {
      const response = await fetch(asCopy ? '/library/add' : form.action, {method:'POST',headers:{Accept:'application/json'},body:data});
      const result = await response.json().catch(() => ({}));
      if (!response.ok || result.status !== 'ok' || !result.url) throw new Error(response.status === 401 ? 'Your session expired. Sign in in another tab, then retry. Your draft is kept here.' : result.message || 'The recipe could not be saved. Your edits are still here; please retry.');
      dirty = false; saving = false;
      try { sessionStorage.removeItem(key); sessionStorage.removeItem(key + ':prompt'); } catch {}
      window.location.assign(result.url);
    } catch (error) { saving = false; controls.forEach(([control, disabled]) => control.disabled = disabled); form.removeAttribute('aria-busy'); $('recipeSaveStatus').textContent = error.message; $('recipeSaveStatus').dataset.error = 'true'; }
  });
  document.addEventListener('keydown', event => { if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 's') { event.preventDefault(); form.requestSubmit($('saveRecipeButton')); } });
  $('draftRecipe').onclick = async () => {
    if (saving || scaling) return;
    const prompt = $('recipePrompt').value.trim(); if (!prompt) { $('recipePrompt').focus(); return; }
    $('draftRecipe').disabled = true; $('recipeAIStatus').textContent = 'Preparing a draft… Your edits have not been changed.';
    const baseline = values(), data = {...baseline}; data.ingredients = data.ingredients.split('\n').filter(Boolean); data.instructions = data.instructions.split('\n').filter(Boolean); data.tags = data.tags.split(',').map(s => s.trim()).filter(Boolean);
    try {
      const response = await fetch('/api/library/draft', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({prompt,recipe:data,model_id:$('recipeModel').value})});
      const result = await response.json().catch(() => ({})); if (!response.ok) throw new Error(result.message || 'The draft could not be generated. Check your AI settings.');
      proposal = result; proposalBasis = baseline; const content = $('recipeAIContent'); content.replaceChildren();
      fields.forEach(([name,title]) => {
        if (!(name in result) || display(name,result[name]) === baseline[name]) return;
        const section = document.createElement('section'); section.className = 'recipe-ai-change';
        const label = document.createElement('label'), checkbox = document.createElement('input'); checkbox.type = 'checkbox'; checkbox.checked = true; checkbox.dataset.aiField = name; label.append(checkbox,document.createTextNode(title));
        const body = document.createElement('p'); body.textContent = display(name,result[name]) || '(empty)';
        const old = document.createElement('details'), summary = document.createElement('summary'), before = document.createElement('p'); summary.textContent = 'Previous value'; before.textContent = baseline[name] || '(empty)'; old.append(summary,before);
        section.append(label,body,old); content.append(section);
      });
      $('recipeAIPreview').hidden = false; const hasChanges = content.childElementCount > 0; $('acceptRecipeDraft').disabled = !hasChanges;
      $('recipeAIStatus').textContent = hasChanges ? 'Review the proposed changes, then choose which fields to apply.' : 'The draft matches your current recipe. No changes to apply.';
    } catch (error) { $('recipeAIStatus').textContent = error.message; } finally { $('draftRecipe').disabled = $('recipeModel').disabled; }
  };
  $('acceptRecipeDraft').onclick = () => {
    if (saving || scaling || !proposal) return;
    const selected = [...$('recipeAIContent').querySelectorAll('[data-ai-field]:checked')].map(box => box.dataset.aiField);
    if (!selected.length) { $('recipeAIStatus').textContent = 'Select at least one field to apply.'; return; }
    const current = values();
    if (selected.some(name => current[name] !== proposalBasis[name]) && !confirm('You edited some selected fields after requesting this draft. Replace those fields with the AI version? Cancel to keep your edits.')) return;
    undo = current; fill(Object.fromEntries(selected.map(name => [name,proposal[name]]))); $('undoRecipeDraft').hidden = false; $('recipeAIPreview').hidden = true; $('recipeAIStatus').textContent = 'Selected changes applied to the editor. Review and save when ready.'; form.elements.name.focus();
  };
  $('undoRecipeDraft').onclick = () => { if (saving || scaling || !undo || !confirm('Restore the form to how it was before applying the AI changes? Any edits since then will be replaced.')) return; fill(undo); undo = null; $('undoRecipeDraft').hidden = true; $('recipeAIStatus').textContent = 'Previous form values restored. No saved recipe was changed.'; };
  $('dismissRecipeDraft').onclick = () => { proposal = null; $('recipeAIPreview').hidden = true; $('recipeAIStatus').textContent = 'AI draft discarded. Your edits are unchanged.'; };
})();
