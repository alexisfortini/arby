(() => {
  'use strict';
  const { $, $$, icon, esc, store, request, submit, done, show } = window.RB;
  const viewer=document.body.dataset.role==='viewer';
  const page=$('#cookingPage'), instant=page.dataset.instant==='yes';
  const data=JSON.parse($('#cookingData').textContent);
  const scope=document.body.dataset.account+':'+document.body.dataset.kitchen;
  const localKey='rb-now:'+scope;
  const finish=$('#finishMeal'), status=$('#cookStatus'), next=$('#nextStep');
  let items=data.meals, selected=0, view='step', step=0, meal, saving=false;
  RB.startCookingTimer=(seconds,label)=>{
    const source=instant ? {now:true,recipe:meal?.name} : {date:meal?.date,key:meal?.meal_type};
    const prefix=view==='step' && meal?.instructions.length?'Step '+(step+1)+' · ':'';
    const fallback=meal?.name?prefix+meal.name:'Kitchen timer';
    const item=RB.timer.start(seconds,source,label?.trim()||fallback);
    if(item) showToast(item.name+' · '+RB.timer.time(item),'success',2200,{label:'Timers',run:()=>show('timerSheet')});
    return item;
  };
  if(instant) {
    try {
      const raw = data.recipe || JSON.parse(store.get(localKey));
      if (raw?.name) {
        const recipe = {...raw, ingredients:raw.ingredients || [], instructions:raw.instructions || []};
        if (data.recipe) store.set(localKey,JSON.stringify(recipe));
        items=[{...recipe,meal:recipe,completed:false,step_keys:recipe.instructions.map((_,i)=>'step'+i),
                ingredient_keys:recipe.ingredients.map((_,i)=>'item'+i)}];
      }
    } catch {}
  }
  if(!items.length) {$('#cookBlank').hidden=false;return;}
  $('#cookWork').hidden=false;
  const checked=new Set([...(data.steps||[]),...(data.ingredients||[])]);
  if(instant) {
    try {
      const previous=JSON.parse(store.get(localKey+'-progress'));
      if(previous?.recipe===JSON.stringify(items[0].meal)) previous.done.forEach(k=>checked.add(k));
    } catch {}
  }
  const parts=kind=>kind==='step'?meal.instructions:meal.ingredients;
  function list(kind) {
    const texts=parts(kind);
    if(!texts.length) return '<p class="menu-item muted">No '+(kind==='step'?'steps':'ingredients')+' listed.</p>';
    return texts.map((text,i)=>{
      const id=meal[kind+'_keys'][i];
      return `<label class="check menu-item"><input type="checkbox" data-check="${kind}" value="${esc(id)}" ${checked.has(id)?'checked':''}><span>${kind==='step'?i+1+'. ':''}${esc(text)}</span></label>`;
    }).join('');
  }
  // Offer only clear, short durations, never temperatures or bare quantities.
  // "1 hour 20 minutes" is one timer. "2–3 minutes" offers both choices.
  function durations(text) {
    const tokens=/\b(\d{1,4}(?:[.]\d+)?)(?:\s*(?:to|[-–—])\s*(\d{1,4}(?:[.]\d+)?))?\s*(hours?|hrs?|minutes?|mins?|seconds?|secs?)\b/gi;
    const times=[];
    let offset=0, previous=0;
    for(const part of text.matchAll(tokens)) {
      const unit={h:3600,m:60,s:1}[part[3][0].toLowerCase()];
      const gap=text.slice(offset,part.index);
      offset=part.index+part[0].length;
      if(/[/¼½¾]\s*$/.test(gap)) {previous=0;continue;}
      if(!part[2] && unit<previous && /^\s*(?:and\s*)?$/i.test(gap)) {
        times[times.length-1]+=Math.round(Number(part[1])*unit);
      } else {
        times.push(Math.round(Number(part[1])*unit));
        if(part[2])times.push(Math.round(Number(part[2])*unit));
      }
      previous=part[2]?0:unit;
    }
    return [...new Set(times)].filter(n=>n>=1 && n<=86400).slice(0,5);
  }
  const stepTimers=$('#stepTimers');
  function stepTimes(text) {
    const choices=durations(text);
    stepTimers.replaceChildren();
    for(const seconds of choices) {
      const button=document.createElement('button');
      button.type='button';
      const label=[Math.floor(seconds/3600),Math.floor(seconds%3600/60),seconds%60]
        .map((value,i)=>value?value+[' hr',' min',' sec'][i]:'').filter(Boolean).join(' ');
      button.setAttribute('aria-label','Start '+label+' timer');
      button.className='button outline-btn';
      button.innerHTML=icon('timer')+label;
      button.onclick=()=>RB.startCookingTimer(seconds);
      stepTimers.append(button);
    }
    stepTimers.hidden=!choices.length;
  }
  function updateStep() {
    const total=meal.instructions.length;
    $('#stepCounter').textContent='Step '+(step+1)+' of '+total;
    $('#stepProgress').max=total||1;
    $('#stepProgress').value=meal.step_keys.filter(id=>checked.has(id)).length;
    const current=meal.instructions[step]||'';
    if ($('#currentStep').textContent!==current) {
      $('#currentStep').textContent=current;
      stepTimes(current);
    }
    $('#prevStep').disabled=saving || step===0;
    const last=step===total-1;
    const canLog=last && !viewer && !meal.completed;
    finish.hidden=canLog && view==='step';
    if(!saving) next.innerHTML=canLog ? finish.innerHTML :
      last?'Review '+icon('check'):'Next '+icon('arrow-right');
  }
  function switchView(value) {
    view=meal.instructions.length?value:'all';
    $('#cookTabs').hidden=!meal.instructions.length;
    $('#focusStep').hidden=view!=='step';
    $('#cookOverview').hidden=view==='step';
    $$('[data-view]').forEach(el=>el.setAttribute('aria-pressed',String(view===el.dataset.view)));
    if(view!=='step') voice.stop();
    updateStep();
  }
  function load(i) {
    voice.stop();
    selected=i;
    meal=items[i];
    const index=meal.step_keys.findIndex(id=>!checked.has(id));
    step=Math.max(0,index);
    $('#cookTitle').textContent=meal.name;
    const mins=(meal.meal.prep_minutes||0)+(meal.meal.cook_minutes||0);
    $('#cookMeta').textContent=[meal.date_formatted,meal.meal_title,meal.meal.servings?(meal.meal.servings+' serving'+(meal.meal.servings===1?'':'s')):'',mins?mins+' min':''].filter(Boolean).join(' · ');
    $('#showIngredients').hidden=!meal.ingredients.length;
    $('#checkIngredients').innerHTML=$('#allIngredients').innerHTML=list('ingredient');
    $('#checkSteps').innerHTML=list('step');
    $('#cookNotes').hidden=!meal.meal.notes;
    $('#cookNotes p').textContent=meal.meal.notes||'';
    const edit=$('#cookEditor'), back=$('#cookBack');
    if(instant) {
      edit.hidden=true;
      back.href=meal.recipe_id?'/library/view/'+encodeURIComponent(meal.recipe_id):
        meal.starter?'/inspiration/'+encodeURIComponent(meal.starter):'/library';
      $('span',back).textContent=meal.recipe_id||meal.starter?'Recipe':'Recipes';
    } else {
      edit.href='/calendar/edit?date='+meal.date+'&meal_type='+encodeURIComponent(meal.meal_type);
      back.href='/calendar?date='+meal.date;
    }
    finish.innerHTML=icon('check')+(instant?'Log for today':meal.completed?'Mark unfinished':'Mark done');
    status.textContent='';
    if(viewer){
      edit.hidden=true;
      finish.innerHTML=icon('check')+(instant?'Back to recipes':'Back to plan');
      status.textContent='View only. Your checkmarks last until you leave this screen.';
    }
    switchView(index<0?'all':'step');
  }
  let queue=Promise.resolve();
  function setDone(kind,id,yes) {
    const sync=state=>{
      if(state) checked.add(id); else checked.delete(id);
      $$('[data-check]').filter(n=>n.value===id).forEach(el=>el.checked=state);
      updateStep();
    };
    if(checked.has(id)===yes) return queue;
    sync(yes);
    if(viewer) return queue;
    if(instant) {
      store.set(localKey+'-progress', JSON.stringify({recipe:JSON.stringify(meal.meal),done:[...checked]}));
      return queue;
    }
    queue=queue.then(async()=>{
      try {
        const result=await request('/api/plan/cook/toggle_'+kind,{[kind==='step'?'step_id':'item_id']:id, checked:yes});
        sync(result.checked??result.completed);
      } catch(error) {sync(!yes);showToast(error.message,'error');}
    });
    return queue;
  }
  $('#switchMeal')?.addEventListener('change',e=>load(Number(e.target.value)));
  document.addEventListener('change',e=>{
    const input=e.target.closest('[data-check]');
    if(input) setDone(input.dataset.check,input.value,input.checked);
  });
  $$('[data-view]').forEach(el=>el.onclick=()=>switchView(el.dataset.view));
  function move(delta,spoken=false) {
    if(saving || view!=='step') return;
    if(delta>0 && step===meal.instructions.length-1) {
      // A spoken “next” never posts a meal or reopens a completed one.
      if(spoken) return voice.last(next.textContent.trim());
      if(!viewer && !meal.completed) return log(next);
      setDone('step',meal.step_keys[step],true);
      switchView('all');
      finish.scrollIntoView({block:'center'});
      finish.focus({preventScroll:true});
      return;
    }
    if(delta>0) setDone('step',meal.step_keys[step],true);
    step=Math.max(0,step+delta);
    updateStep();
    $('#currentStep').scrollIntoView({block:'nearest'});
    voice.step();
  }
  const voice=RB.cookingGuide({
    instruction:()=>$('#stepCounter').textContent+'. '+meal.instructions[step],
    ingredients:()=>meal.ingredients.length?meal.ingredients.join('. '):'No ingredients listed.',
    move:delta=>move(delta,true),
    durations:()=>durations(meal.instructions[step])
  });
  $('#prevStep').onclick=()=>move(-1);
  next.onclick=()=>move(1);
  function log(button) {
    if(saving) return;
    if(viewer) return location.assign(instant?'/library':'/calendar?date='+meal.date);
    voice.stop();
    submit(button, async()=>{
      saving=true;
      let saved=false;
      const controls=$$('#switchMeal, [data-view], #prevStep, #nextStep, #finishMeal, [data-check], #listenStep, #readStep');
      controls.forEach(el=>el.disabled=true);
      try {
        const now=new Date();
        const payload=instant?{op:'log',recipe:meal.meal,time:now.toTimeString().slice(0,5)}:
          {op:'complete',date:meal.date,key:meal.meal_type,version:meal.version,completed:!meal.completed};
        if(button===next) setDone('step',meal.step_keys[step],true);
        await queue;
        const result=await request('/api/kitchen/entry',payload);
        if(instant) {store.remove(localKey);store.remove(localKey+'-progress');}
        done(instant?'Logged for today.':meal.completed?'Reopened.':'Marked done.',result,'/calendar?date='+result.date);
        saved=true;
      } finally {
        if(!saved) {
          saving=false;
          controls.forEach(el=>el.disabled=false);
          updateStep();
        }
      }
    },'Saving…',status);
  }
  finish.onclick=()=>log(finish);
  load(selected);
  window.addEventListener('pageshow',event=>{if(event.persisted && saving) location.reload();});
})();
