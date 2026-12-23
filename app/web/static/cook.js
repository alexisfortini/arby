(() => {
  'use strict';
  const { $, $$, icon, esc, store, request, submit, done, show } = window.RB;
  const viewer=document.body.dataset.role==='viewer';
  if ($('#cookingHub')) {
    const active=RB.cookSession.read();
    for (const link of $$('[data-cook-version]')) {
      if (link.getAttribute('href')===active?.href && $('b',link)) $('b',link).textContent='Resume';
    }
    if (!viewer) for (const row of $$('.cook-row')) {
      const {day:date,key}=row.dataset;
      const complete=button=>submit(button,async()=>{
        const version=$('[data-cook-version]',row).dataset.cookVersion;
        const result=await request('/api/kitchen/entry',{op:'complete',date,key,version,completed:true});
        RB.cookSession.finish({date,key});
        done('Marked done.',result,'reload');
      },'');
      const button=$('[data-complete]',row);
      if (button) button.onclick=()=>complete(button);
      RB.rowActions(row,[
        {label:'Plan',icon:'calendar-days',run:()=>location.assign('/calendar?date='+encodeURIComponent(date))},
        {label:'Done',icon:'check',run:complete}
      ]);
    }
    return;
  }
  const page=$('#cookingPage'), instant=page.dataset.instant==='yes';
  const data=JSON.parse($('#cookingData').textContent);
  const scope=document.body.dataset.account+':'+document.body.dataset.kitchen;
  const localKey='rb-now:'+scope;
  const finish=$('#finishMeal'), status=$('#cookStatus'), next=$('#nextStep');
  let items=data.meals, selected=0, view='step', step=0, meal, saving=false;
  let started=false;
  const source=()=>instant ? {now:true,recipe:meal.name,version:RB.cookSession.instantVersion(meal.meal)} : {date:meal.date,key:meal.meal_type};
  RB.startCookingTimer=(seconds,label)=>{
    if(meal && !started){started=true; RB.cookWake.start(); updateStep();}
    const prefix=view==='step' && meal?.instructions.length?'Step '+(step+1)+' · ':'';
    const fallback=meal?.name?prefix+meal.name:'Kitchen timer';
    const item=RB.timer.start(seconds,meal?source():{hub:true},label?.trim()||fallback);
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
  if(!items.length) {
    // A plan entry may have been removed while the cook was away.
    const missing=RB.cookSession.read();
    if (missing?.href===location.pathname+location.search) RB.cookSession.finish(missing.source);
    $('#cookBlank').hidden=false;
    return;
  }
  $('#cookWork').hidden=false;
  const checked=new Set([...(data.steps||[]),...(data.ingredients||[])]);
  let sameRecipe=false;
  if(instant) {
    try {
      const previous=JSON.parse(store.get(localKey+'-progress'));
      sameRecipe=previous?.recipe===JSON.stringify(items[0].meal);
      if(sameRecipe) previous.done.forEach(k=>checked.add(k));
    } catch {}
    if (!sameRecipe && !viewer) store.set(localKey+'-progress',JSON.stringify({recipe:JSON.stringify(items[0].meal),done:[]}));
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
  const cookType=$('#cookType');
  const typeKey='arby-cook-large';
  const setType=large=>{
    cookType.setAttribute('aria-pressed',String(large));
    $('#cookingPage').classList.toggle('large-type',large);
  };
  setType(store.get(typeKey)==='yes');
  cookType.onclick=()=>{
    const large=cookType.getAttribute('aria-pressed')!=='true';
    setType(large);
    store.set(typeKey,large?'yes':'no');
  };
  const stepTimers=$('#stepTimers');
  function timerButtons(text, target, stepIndex) {
    const choices=durations(text);
    target.replaceChildren();
    for(const seconds of choices) {
      const button=document.createElement('button');
      button.type='button';
      const label=[Math.floor(seconds/3600),Math.floor(seconds%3600/60),seconds%60]
        .map((value,i)=>value?value+[' hr',' min',' sec'][i]:'').filter(Boolean).join(' ');
      button.setAttribute('aria-label','Start '+label+' timer');
      button.className='button outline-btn';
      button.innerHTML=icon('timer')+label;
      button.onclick=()=>RB.startCookingTimer(seconds,stepIndex==null?'':'Step '+(stepIndex+1)+' · '+meal.name);
      target.append(button);
    }
    target.hidden=!choices.length;
  }
  function overviewSteps() {
    const container=$('#checkSteps');
    container.innerHTML=list('step');
    for (const [i,row] of [...container.children].entries()) {
      if (!meal.instructions[i]) continue;
      const timers=document.createElement('div');
      timers.className='overview-timers actions';
      timers.setAttribute('aria-label','Timers for step '+(i+1));
      timerButtons(meal.instructions[i],timers,i);
      row.after(timers);
    }
  }
  // Show only literal matches from the recipe. A divided ingredient may be used
  // across steps, so these are labelled recipe totals and never portioned here.
  function stepAmounts(text) {
    const amounts=$('#stepAmounts');
    const words=value=>String(value).toLowerCase().match(/[\p{L}]+/gu)||[];
    const mentioned=new Set(words(text));
    const matches=meal.ingredients.filter(line=>{
      if (!/^\s*[\d¼½¾⅓⅔⅛⅜⅝⅞]/.test(line)) return false;
      const tokens=words(String(line).split(',')[0]).filter(word=>word.length>2 &&
        !/^(cups?|tbsp|tsp|tablespoons?|teaspoons?|ounces?|grams?|pinch|large|small|medium|fresh|chopped|sliced|grated|diced|minced|crushed|cloves?|and|for|the|with|into|from)$/.test(word));
      return tokens.length && tokens.every(token=>mentioned.has(token));
    });
    amounts.hidden=!matches.length;
    amounts.lastElementChild.replaceChildren(...matches.map(line=>{
      const item=document.createElement('li');
      item.textContent=line;
      return item;
    }));
  }
  function updateStep() {
    const total=meal.instructions.length;
    $('#stepCounter').textContent='Step '+(step+1)+' of '+total;
    $('#stepProgress').max=total||1;
    $('#stepProgress').value=meal.step_keys.filter(id=>checked.has(id)).length;
    const track=$('#stepTrack');
    track.hidden=total<1 || total>24;
    $('#stepProgress').classList.toggle('sr-only',!track.hidden);
    if (!track.hidden) {
      track.replaceChildren(...meal.step_keys.map((key,i)=>{
        const segment=document.createElement('span');
        segment.className=i===step?'current':checked.has(key)?'done':'';
        return segment;
      }));
    }
    const current=meal.instructions[step]||'';
    $('#explainStep').dataset.ask='I’m cooking '+meal.name+'. Can you explain step '+(step+1)+' in simple terms?\n\n'+current;
    if ($('#currentStep').textContent!==current) {
      $('#currentStep').textContent=current;
      timerButtons(current,stepTimers);
    }
    stepAmounts(current);
    if (started && !viewer && !saving && !meal.completed && (total || meal.ingredients.length)) {
      RB.cookSession.save({source:source(),name:meal.name,version:meal.version,step,total,view});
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
    // The last viewed step can be checked already, especially after going Back.
    const previous=RB.cookSession.read();
    const resume=previous?.name===meal.name && previous.total===meal.instructions.length &&
      (instant ? previous.source.now && sameRecipe : previous.version===meal.version &&
        previous.source.date===meal.date && previous.source.key===meal.meal_type);
    started=!!resume;
    step=resume?previous.step:Math.max(0,index);
    if (meal.completed) RB.cookSession.finish(source());
    else if (started) RB.cookWake.start();
    $('#cookTitle').textContent=meal.name;
    const mins=(meal.meal.prep_minutes||0)+(meal.meal.cook_minutes||0);
    $('#cookMeta').textContent=[meal.date_formatted,meal.meal_title,meal.meal.servings?(meal.meal.servings+' serving'+(meal.meal.servings===1?'':'s')):'',mins?mins+' min':''].filter(Boolean).join(' · ');
    $('#showIngredients').hidden=!meal.ingredients.length;
    $('#substituteIngredient').dataset.ask='I’m making '+meal.name+'. What can I use instead of ';
    $('#checkIngredients').innerHTML=$('#allIngredients').innerHTML=list('ingredient');
    overviewSteps();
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
    switchView(resume?previous.view:'all');
  }
  let queue=Promise.resolve();
  function setDone(kind,id,yes) {
    const sync=state=>{
      if(state) checked.add(id); else checked.delete(id);
      $$('[data-check]').filter(n=>n.value===id).forEach(el=>el.checked=state);
      updateStep();
    };
    if(checked.has(id)===yes) return queue;
    if (!started && !viewer) RB.cookWake.start();
    started=true;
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
  $$('[data-view]').forEach(el=>el.onclick=()=>{
    if (el.dataset.view==='step' && !viewer && !meal.completed) {
      started=true;
      RB.cookWake.start();
    }
    switchView(el.dataset.view);
  });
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
        RB.cookSession.finish(source());
        RB.cookWake.finish();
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
