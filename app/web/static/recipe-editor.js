(() => {
  'use strict';
  const { $, $$, esc, request, submit, show, hide, store } = window.RB;
  const form=$('#recipeEditor'), fields=form.elements, params=new URLSearchParams(location.search);
  const scope=document.body.dataset.account+':'+document.body.dataset.kitchen;
  const key='arby-recipe-draft:'+form.dataset.draftKey+':'+scope;
  const draftStatus=$('#recipeDraftStatus'), saveStatus=$('#recipeSaveStatus');
  const prompt=$('#recipePrompt');
  const names={name:'Name',ingredients:'Ingredients',instructions:'Steps',servings:'Servings',
    prep_minutes:'Prep time',cook_minutes:'Cook time',notes:'Notes',category:'Category',
    protein:'Protein or diet',tags:'Tags',image_url:'Image link',source:'Source',source_url:'Source link',
    original_text:'Original text'};
  const capture=()=>Object.fromEntries(Object.keys(names).map(name=>[name,fields.namedItem(name)?.value??'']));
  const text=(name,value)=>Array.isArray(value)?value.join(name==='tags'?', ':'\n'):String(value??'');
  const revision=fields.revision.value+'|'+(fields.meal_version?.value||'');
  let dirty=false, saving=false, scaling=false, scaleUndo, undo, proposal;
  let scaleBasis=Number(fields.servings.value)||2;
  function remember() {
    dirty=true;
    const success=store.set(key,JSON.stringify({revision,data:capture()}));
    draftStatus.textContent=success?'Draft kept in this tab.':'Unsaved changes. Browser storage is unavailable.';
  }
  function fill(data) {
    for(const [k,v] of Object.entries(data)) {
      if(Object.hasOwn(names,k) && fields.namedItem(k)) fields.namedItem(k).value=text(k,v);
    }
    scaleBasis=Number(fields.servings.value)||2;
    if(data.ingredients) $('#autoScaleRecipe').checked=true;
    remember();
  }
  function restore() {
    const saved=store.get(key);
    if(!saved) return;
    try {
      const snapshot=JSON.parse(saved);
      const old=snapshot.revision!==revision;
      draftStatus.textContent=old?'This recipe has changed since your last draft. ':'You have an unsaved draft. ';
      const button=document.createElement('button');
      button.type='button';button.className='inline-link';button.textContent=old?'Review draft':'Restore draft';
      button.onclick=()=>{
        if(old) compare(snapshot.data||snapshot,capture(),false);
        else fill(snapshot.data||snapshot);
      };
      draftStatus.append(button);
    } catch {draftStatus.textContent='Your browser could not read the previous draft.';}
  }
  function loadImport() {
    if(params.get('import')!=='1') return false;
    const importKey='arby-recipe-import:'+scope;
    const raw=store.get(importKey);
    if(!raw) return false;
    try {
      const data=JSON.parse(raw);
      if(store.get(key) && !confirm('Replace the unsaved recipe in this tab with the new import?')) return false;
      fill(data);
      store.remove(importKey);
      draftStatus.textContent='Imported draft. Check quantities and steps before saving.';
      return true;
    } catch {draftStatus.textContent='Couldn’t read the import. Try pasting the recipe instead.';return false;}
  }
  if(!loadImport()) restore();
  if(params.get('assist')==='1') show('editorAI');
  form.addEventListener('input',event=>{if(event.target.name) remember();});
  form.addEventListener('invalid',event=>{
    const closed=event.target.closest('details:not([open])');
    if(closed) closed.open=true;
  },true);
  window.addEventListener('beforeunload',event=>{
    if(saving || (dirty && !store.get(key))) {event.preventDefault();event.returnValue='';}
  });
  document.addEventListener('keydown',event=>{
    if ((event.ctrlKey||event.metaKey) && event.key.toLowerCase()==='s' && !$('dialog[open]')) {
      event.preventDefault();form.requestSubmit($('#saveRecipeButton'));
    }
  });
  form.addEventListener('submit',async event=>{
    event.preventDefault();
    if(saving||scaling) return;
    const asCopy=event.submitter?.value==='copy', data=new FormData(form);
    if(asCopy) data.set('name',data.get('name').slice(0,193)+' (copy)');
    remember();saving=true;
    const controls=[...fields].map(el=>[el,el.disabled]);
    controls.forEach(([el])=>el.disabled=true);
    form.setAttribute('aria-busy','true');
    saveStatus.textContent='Saving…';
    try {
      const result=await request(asCopy?'/library/add':form.action,data);
      if(!result.url) throw Error('Your changes are still here. Please try saving again.');
      dirty=false;saving=false;store.remove(key);store.remove(key+':prompt');
      location.assign(result.url);
    } catch(e) {
      saving=false;
      controls.forEach(([el,disabled])=>el.disabled=disabled);
      form.removeAttribute('aria-busy');
      saveStatus.textContent=e.status===401?'Your session expired. Sign in again and restore this draft.':e.message;
      saveStatus.scrollIntoView({block:'center'});
    }
  });
  const scaleStatus=$('#recipeScaleStatus');
  async function scale() {
    if(saving||scaling) return;
    const value=fields.servings, target=Number(value.value)||2, original=fields.ingredients.value;
    if(!value.checkValidity()) return;
    if(!original.trim() || (!$('#autoScaleRecipe').checked && $('#recipeUnits').value==='original')){
      scaleBasis=target;return;
    }
    scaling=true;
    const previous=scaleBasis;
    fields.ingredients.readOnly=true;value.readOnly=true;$('#recipeUnits').disabled=true;
    try {
      const result=await request('/api/recipes/scale',{ingredients:original.split('\n'),from_servings:previous,
        to_servings:target,units:$('#recipeUnits').value});
      scaleUndo={ingredients:original,servings:previous};
      fields.ingredients.value=result.ingredients.join('\n');
      scaleBasis=target;
      $('#undoRecipeScale').hidden=false;
      scaleStatus.textContent=result.notice+(result.unchanged.length?' Double-check '+result.unchanged.join(', ')+'.':'');
      $('#editorScale').open=true;
    } catch(error) {
      fields.servings.value=previous;
      scaleStatus.textContent=error.message;
      $('#editorScale').open=true;
    } finally {
      scaling=false;fields.ingredients.readOnly=false;value.readOnly=false;$('#recipeUnits').disabled=false;remember();
    }
  }
  fields.servings.addEventListener('change',scale);
  $('#recipeUnits').onchange=scale;
  $('#undoRecipeScale').onclick=()=>{
    if(saving||scaling||!scaleUndo) return;
    fill(scaleUndo);scaleUndo=null;$('#undoRecipeScale').hidden=true;
    $('#recipeUnits').value='original';
    scaleStatus.textContent='Previous quantities restored.';
  };
  function compare(next,baseline,fromPaste=false) {
    const body=$('#recipeAIContent');
    $('#draftReviewStatus').textContent='';
    const entries=Object.keys(names).filter(n=>Object.hasOwn(next,n) && next[n]!=null &&
      text(n,next[n])!==baseline[n] && (!fromPaste || (!!text(n,next[n]).trim() && !['Uncategorized','Unspecified','user'].includes(next[n]))));
    if(!entries.length) {showToast('No new changes to apply.','info');return;}
    proposal={next,baseline};
    body.innerHTML=entries.map(n=>{
      const before=baseline[n],after=text(n,next[n]);
      const canAppend=before && ['ingredients','instructions','notes','tags','original_text'].includes(n);
      return `<section class="recipe-ai-change">
        <label class="check"><input type="checkbox" data-field="${n}" checked>${esc(names[n])}</label>
        ${before?(before.length<160?`<p class="field-before">Current · ${esc(before)}</p>`:`<details><summary>Current value</summary><p class="field-before">${esc(before)}</p></details>`):''}
        <p class="field-change">${esc(after)||'Remove current value'}</p>
        ${canAppend ? `<label class="check"><input type="checkbox" data-append="${n}">Keep both</label>`:''}
      </section>`;
    }).join('');
    const fields=$$('[data-field]',body);
    const lists=$$('[data-append]',body).filter(el=>['ingredients','instructions','tags'].includes(el.dataset.append));
    const all=$('#toggleRecipeFields'),both=$('#appendRecipeFields');
    function refresh() {
      all.textContent=fields.every(el=>el.checked)?'Deselect all':'Select all';
      both.hidden=!lists.length;
      both.textContent=lists.every(el=>el.checked)?'Replace lists':'Combine lists';
    }
    all.onclick=()=>{
      const check=fields.some(el=>!el.checked);
      for(const el of fields)el.checked=check;
      refresh();
    };
    both.onclick=()=>{
      const check=lists.some(el=>!el.checked);
      for(const el of lists){
        el.checked=check;
        if(check)$('[data-field]',el.closest('section')).checked=true;
      }
      refresh();
    };
    body.onchange=e=>{
      if(e.target.dataset.append && e.target.checked)$('[data-field]',e.target.closest('section')).checked=true;
      refresh();
    };
    refresh();
    show('recipeAIPreview');
  }
  $('#acceptRecipeDraft').onclick=()=>{
    if(saving||scaling||!proposal) return;
    const keys=$$('[data-field]:checked',$('#recipeAIContent')).map(el=>el.dataset.field);
    if(!keys.length) {$('#draftReviewStatus').textContent='Select at least one change.';return;}
    const current=capture();
    if(keys.some(n=>current[n]!==proposal.baseline[n]) && !confirm('Replace edits made since the draft was prepared?')) return;
    const changes={};
    for(const n of keys) {
      const keep=$(`[data-append="${n}"]`,$('#recipeAIContent'))?.checked;
      changes[n]=(keep?current[n]+(n==='tags'?', ':'\n'):'')+text(n,proposal.next[n]);
    }
    undo={before:current,changes};
    fill(changes);undo.applied=capture();hide();proposal=null;
    $('#undoRecipeDraft').hidden=false;
    showToast('Changes applied to the draft.');
  };
  $('#undoRecipeDraft').onclick=()=>{
    if(!undo||saving||scaling) return;
    const keys=Object.keys(undo.changes), current=capture();
    if(keys.some(n=>current[n]!==undo.applied[n]) && !confirm('Undo these fields and their recent edits?')) return;
    fill(Object.fromEntries(keys.map(n=>[n,undo.before[n]])));
    undo=null;$('#undoRecipeDraft').hidden=true;
    showToast('Previous fields restored.');
  };
  $('#pasteInEditor').onsubmit=event=>{
    event.preventDefault();
    const input=new FormData(event.currentTarget);input.set('kind','text');
    const baseline=capture();
    submit(event.submitter,async()=>{
      const result=await request('/library/import-review',input);
      compare(result,baseline,true);
    },'Reading…',$('.status',event.currentTarget));
  };
  if(prompt) {
    prompt.value=store.get(key+':prompt','');
    prompt.oninput=()=>store.set(key+':prompt',prompt.value);
    $$('[data-recipe-prompt]').forEach(b=>b.onclick=()=>{
      prompt.value=b.dataset.recipePrompt;prompt.oninput();prompt.focus();
    });
    $('#draftRecipe').onclick=e=>{
      if(!prompt.value.trim()) return prompt.focus();
      const baseline=capture();
      const recipe={...baseline};
      for(const k of ['original_text','source_url','image_url']) delete recipe[k];
      for(const k of ['ingredients','instructions','tags']) recipe[k]=recipe[k].split(k==='tags'?',':'\n').map(s=>s.trim()).filter(Boolean);
      submit(e.currentTarget,async()=>{
        const model=$('#recipeModel').selectedOptions[0];
        const result=await request('/api/library/draft',{model_id:model.value,recipient:model.dataset.recipient,prompt:prompt.value,recipe});
        compare(result,baseline);
      },'Drafting…',$('#recipeAIStatus'));
    };
  }
})();
