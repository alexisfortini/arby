(() => {
  'use strict';
  const { $, $$, request, submit, addEntry, store, show } = window.RB;
  const servings=$('#servingForm');
  if(servings){
    const amount=servings.elements.default_servings, scale=servings.elements.scale_suggestions;
    $('#homeServings').addEventListener('close',()=>servings.reset());
    servings.onsubmit=event=>{
      event.preventDefault();
      submit(event.submitter,async()=>{
        const saved=await request('/settings/kitchen',{
          default_servings:amount.valueAsNumber,scale_suggestions:scale.checked
        });
        amount.defaultValue=String(saved.default_servings);
        scale.defaultChecked=saved.scale_suggestions;
        $('#servingsLabel').textContent=amount.defaultValue;
        if($('#homeServings').open)show('homePreferences');
      },'Saving…',$('.status',servings));
    };
  }
  const input=$('#mealHistorySearch');
  if(input) input.oninput=()=>{
    const text=input.value.trim().toLowerCase();
    const records=$$('[data-history-entry]');
    records.forEach(entry=>entry.hidden=!entry.textContent.toLowerCase().includes(text));
    $('#noHistory').hidden=records.some(e=>!e.hidden);
  };
  function recipe(raw) {
    const {name,ingredients,instructions,recipe_id,source,notes,servings}=JSON.parse(raw);
    return {name,ingredients, instructions, recipe_id, source:source||'user',notes,servings};
  }
  for(const button of $$('[data-again]')) button.onclick=()=>{
    const row=recipe(button.dataset.again);
    addEntry({name:row.name,recipe:row});
  };
  for(const button of $$('[data-save-history]')) button.onclick=()=>submit(button,async()=>{
    const row=recipe(button.dataset.saveHistory);
    const result=await request('/api/kitchen/recipe',{recipe:row});
    showToast(result.exists?'Already saved.':'Recipe saved.','success',4500,{label:'Open',url:'/library/view/'+result.id});
  },'');
  for(const button of $$('[data-reflect]')) button.onclick=()=>{
    const note=button.form.elements.feedback.value.trim();
    sendAssistantPrompt('Help me reflect on '+button.dataset.reflect+'. '+(note||'What could I do differently next time?'));
  };
  for(const form of $$('[data-note]')) {
    const field=$('textarea',form), key='rb-note:'+document.body.dataset.account+':'+document.body.dataset.kitchen+':'+field.name;
    const initial=store.get(key);
    if(initial!=null) {field.value=initial;$('.status',form).textContent='Unsaved draft restored.';}
    const controls=$('.note-controls',form);
    let saved=field.defaultValue;
    function updateDraft() {
      controls.hidden=field.value===saved;
      if(controls.hidden) store.remove(key);
      else store.set(key,field.value);
    }
    updateDraft();
    field.oninput=updateDraft;
    $('[data-clear-note]',form).onclick=()=>{field.value='';field.oninput();field.focus();};
    form.onsubmit=event=>{
      event.preventDefault();
      submit(event.submitter,async()=>{
        const value=field.value;
        await request('/api/ideas',{[field.name]:value});
        saved=value;
        updateDraft();
        showToast('Saved.');
      },'Saving…',$('.status',form));
    };
  }
})();
