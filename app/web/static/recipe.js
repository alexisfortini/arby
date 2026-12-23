(() => {
  'use strict';
  const { $, $$, submit, request, esc, store, show, hide, done, ensureKitchen, addEntry, copyText } = window.RB;
  const original=JSON.parse($('#dishData').textContent);
  const saved=$('#recipePage').dataset.saved==='yes';
  const scope=()=>document.body.dataset.account+':'+document.body.dataset.kitchen;
  const dish={...original, ingredients:original.ingredients||[], instructions:original.instructions||[], servings:original.servings||2};
  if (saved) dish.recipe_id=original.id;
  let scaled=false;
  const source=()=>scaled ? {recipe:dish} : saved ? {recipe_id:original.id} : original.starter ? {starter:original.starter} : {recipe:dish};
  const photo=$('.dish-hero img');
  if(photo) {
    const fallback=()=>{photo.hidden=true;photo.closest('.dish-hero').classList.add('without-photo'); photo.closest('figure')?.setAttribute('hidden','');};
    photo.addEventListener('error',fallback); if(photo.complete&&!photo.naturalWidth) fallback();
  }
  $('#planThis').onclick=()=>addEntry({name:dish.name,...source()});
  $('#cookNow')?.addEventListener('click',e=>submit(e.currentTarget,()=>RB.cookNow(dish),'Opening…'));
  $('#saveStarter')?.addEventListener('click',e=>submit(e.currentTarget,async()=>{
    await ensureKitchen();
    const result=await request('/api/kitchen/recipe',source());
    if (!result.exists) RB.activity?.record('recipe',dish.name,'Recipe saved','/library/view/'+encodeURIComponent(result.id));
    done(result.exists?'Already saved.':'Saved to recipes.',result,'/library/view/'+result.id);
  },'Saving…'));
  for(const el of $$('[data-make-own]')) el.onclick=()=>submit(el,async()=>{
    await ensureKitchen();
    if(!store.set('arby-recipe-import:'+scope(),JSON.stringify(dish))) throw new Error('Enable browser storage to make a copy.');
    location.assign('/library/add?import=1');
  });
  const recipeText=()=>[dish.name,dish.servings+(dish.servings===1?' serving':' servings'),
    dish.ingredients.length?'Ingredients\n'+dish.ingredients.join('\n'):'',
    dish.instructions.length?'Steps\n'+dish.instructions.map((s,i)=>(i+1)+'. '+s).join('\n'):'',
    dish.notes,dish.source_url].filter(Boolean).join('\n\n');
  $('#copyRecipe').onclick=e=>submit(e.currentTarget,async()=>{await copyText(recipeText());hide();showToast('Recipe copied.');},'');
  $('#shareRecipe').onclick=async()=>{
    if(!navigator.share) return $('#copyRecipe').click();
    try { await navigator.share({title:dish.name,text:recipeText()});hide(); }
    catch(error) { if(error.name!=='AbortError') showToast('Try copying the recipe instead.','error'); }
  };
  $('#printRecipe').onclick=()=>{hide();window.print();};
  const scale=$('#scaleDish');
  function refresh() {
    $('#yield').textContent=dish.servings+(dish.servings===1?' serving':' servings');
    if($('#ingredientsList')) $('#ingredientsList').innerHTML=dish.ingredients.map(s=>`<li>${esc(s)}</li>`).join('');
    hide();
  }
  $('#resetDish').onclick=()=>{
    dish.servings=original.servings||2;dish.ingredients=original.ingredients||[];scaled=false;
    scale.reset();refresh();
  };
  scale.onsubmit=e=>{
    e.preventDefault();
    submit(e.submitter,async()=>{
      await ensureKitchen();
      const {servings,units}=Object.fromEntries(new FormData(scale));
      const result=await request('/api/recipes/scale',{ingredients:original.ingredients||[],from_servings:original.servings||2,to_servings:servings,units});
      dish.servings=Number(servings);dish.ingredients=result.ingredients;scaled=true;refresh();
      showToast(result.unchanged.length?'Updated. Check lines without a clear amount.':'Quantities updated.','info');
    },'Scaling…',$('.status',scale));
  };
  const ingredientsForm=$('#addIngredients');
  function selection() {
    const count=$$('input:checked',ingredientsForm).length;
    $('#ingredientCount').textContent=count+' of '+dish.ingredients.length+' selected';
    $('#toggleIngredients').textContent=count===dish.ingredients.length?'Deselect all':'Select all';
    $('button[type=submit]',ingredientsForm).disabled=!count;
  }
  ingredientsForm.onchange=selection;
  $('#toggleIngredients').onclick=()=>{
    const all=$$('input',ingredientsForm);
    const check=all.some(input=>!input.checked);
    all.forEach(input=>input.checked=check);
    selection();
  };
  $('#buyIngredients')?.addEventListener('click',()=>{
    $('#ingredientChoices').innerHTML=dish.ingredients.map((ing,i)=>`<label class="menu-item check"><input name="ingredient" type="checkbox" value="${i}" checked><span>${esc(ing)}</span></label>`).join('');
    $('.status',ingredientsForm).textContent='';
    selection();
    show('pickIngredients');
  });
  ingredientsForm.onsubmit=e=>{
    e.preventDefault();
    const items=new FormData(e.currentTarget).getAll('ingredient').map(i=>dish.ingredients[i]);
    submit(e.submitter,async()=>{
      await ensureKitchen();
      if(!items.length) throw new Error('Choose at least one ingredient.');
      const result=await request('/api/kitchen/shop',{items});
      hide();done('Added to shopping.',result,'/plan/grocery');
    },'Adding…',$('.status',e.currentTarget));
  };
  const stars=$$('#recipePage [data-rating]');
  stars.forEach(el=>el.onclick=()=>submit(null,async()=>{
    if(stars.some(s=>s.disabled)) return;
    const rating=el.getAttribute('aria-pressed')==='true'?0:Number(el.dataset.rating);
    stars.forEach(s=>s.disabled=true);
    try {
      await request('/api/library/rate',{id:original.id,rating});
      for(const s of stars) {
        s.setAttribute('aria-pressed',String(Number(s.dataset.rating)===rating));
        s.classList.toggle('lit',Number(s.dataset.rating)<=rating);
      }
      showToast(rating?'Rating saved.':'Rating removed.');
    } finally {stars.forEach(s=>s.disabled=false);}
  }));
})();
