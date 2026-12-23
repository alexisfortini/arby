(() => {
  'use strict';
  const { $, $$, submit, request, show, hide, done, store } = window.RB;
  const page = $('#planPage'), edit = $('#editEntryForm'), draft = $('#planDraft');
  const viewer = document.body.dataset.role==='viewer';
  const rows = $$('[data-entry]');
  const entry = row => ({key: row.dataset.key, date: row.dataset.day, version: row.dataset.version});
  let active, otherRows;
  function changeDate(date, mode) {
    const url = new URL('/calendar', location.origin);
    url.searchParams.set('date',date);
    url.searchParams.set('view',mode || $('#planView').value);
    return url.pathname+url.search;
  }
  function choose(day) {
    page.dataset.date=day;
    for (const button of $$('[data-show-day]')) button.setAttribute('aria-pressed',String(button.dataset.showDay===day));
    for (const block of $$('[data-schedule]')) block.hidden = block.dataset.schedule!==day;
    const title=$('#chosenDay'), selected=new Date(day+'T12:00:00');
    title.textContent = day===title.dataset.today ? 'Today' : selected.toLocaleDateString(undefined,{weekday:'long',month:'short',day:'numeric'});
    $('#calendarMonth').textContent=selected.toLocaleDateString(undefined,{month:'long',year:'numeric'});
    $('#askDay').dataset.ask='What’s on my plan for '+day+'?';
    $('#jumpTo').value=day;
    if ($('#editWeek')) $('#editWeek').href='/calendar/organize?date='+day;
    draft.elements.start.value=day;
    for(const link of $$('a[href^="/calendar/planning"]')) {
      const url=new URL(link.href);
      url.searchParams.set('date',day);
      link.href=url.href;
    }
    $('#planMore input[name="date"]').value=day;
    history.replaceState(history.state,'',changeDate(day));
  }
  function inspect(row){
    const data=JSON.parse(row.dataset.item);
    const {key,date}=entry(row);
    if(viewer) return location.assign('/plan/cook?date='+date+'&key='+encodeURIComponent(key));
    active=row;
    $('#editMatches').dataset.entryName=data.name;
    $('#editMatches').dataset.entryDate=date;
    edit.reset(); $('#editStatus').textContent='';
    for (const panel of $$('details',edit)) panel.open=false;
    for (const name of ['name','label','time','notes']) edit.elements[name].value=data[name] ?? (name==='label' && !key.startsWith('entry_') ? key : '');
    edit.elements.target.value=date;
    edit.elements.is_leftover.checked=Boolean(data.is_leftover);
    $('#startCooking').href=`/plan/cook?date=${date}&key=${encodeURIComponent(key)}`;
    $('#editDetails').href=`/calendar/edit?date=${date}&meal_type=${encodeURIComponent(key)}`;
    $('#viewOriginal').hidden=!data.recipe_id;
    $('#viewOriginal').href='/library/view/'+encodeURIComponent(data.recipe_id || '');
    const picker=$('#otherEntry');
    picker.replaceChildren(new Option('Choose an entry',''));
    otherRows=rows.filter(r=>r!==row && r.dataset.version);
    otherRows.forEach((r,idx)=>{
      const meal=JSON.parse(r.dataset.item);
      picker.append(new Option([r.dataset.day,meal.time,meal.label,meal.name].filter(Boolean).join(' · '),idx));
    });
    const siblings=rows.filter(r=>r.dataset.day===date && r.dataset.version);
    $('[value=up]',edit).disabled=siblings[0]===row;
    $('[value=down]',edit).disabled=siblings.at(-1)===row;
    for (const star of $$('[data-rating]',edit)){
      const n=Number(star.dataset.rating);
      star.classList.toggle('lit', n<=data.rating);
      star.setAttribute('aria-pressed',String(n===data.rating));
    }
    show('entryEdit');
  }
  edit.onsubmit=event=>{
    event.preventDefault();
    const op=event.submitter?.value || 'edit';
    const form=Object.fromEntries(new FormData(edit));
    const payload={...entry(active),op,target:form.target,name:form.name,time:form.time,label:form.label,notes:form.notes,is_leftover:edit.elements.is_leftover.checked};
    if (op==='delete' && !confirm('Remove this entry from your plan?')) return;
    if (op==='replace'){
      if(!form.replacement){$('#editStatus').textContent='Choose a replacement first.';return;}
      payload.recipe_id=form.replacement;
    }
    if (op==='swap'){
      const second=otherRows[form.other];
      if(!second){$('#editStatus').textContent='Choose an entry to swap with.';return;}
      payload.target=second.dataset.day; payload.target_key=second.dataset.key; payload.target_version=second.dataset.version;
    }
    if(op==='copy' && form.target===active.dataset.day && !confirm('Add another copy on this day?')) return;
    submit(event.submitter,async()=>{
      const result=await request('/api/kitchen/entry',payload);
      hide();
      const redirect=page && result.date!==page.dataset.date ? changeDate(result.date) : 'reload';
      done(op==='delete'?'Removed from plan.':op==='copy'?'Entry copied.':'Plan updated.',result,redirect);
    },'Saving…',$('#editStatus'));
  };
  $('#tomorrowCopy').onclick=async event=>{
    const date=new Date(active.dataset.day+'T12:00:00');
    date.setDate(date.getDate()+1);
    await submit(event.currentTarget,async()=>{
      const result=await request('/api/kitchen/entry',{...entry(active),op:'copy',target:localDateISO(date)});
      hide(); done('Copied to the next day.',result,page ? changeDate(result.date) : 'reload');
    },'Copying…',$('#editStatus'));
  };
  $('#saveToRecipes').onclick=event=>submit(event.currentTarget,async()=>{
    const recipe=JSON.parse(active.dataset.item);
    const result=await request('/api/kitchen/recipe',{recipe});
    hide();done(result.exists?'Already saved.':'Saved to recipes.',result);
  },'Saving…',$('#editStatus'));
  $('#askAbout').onclick=()=>{
    const meal=JSON.parse(active.dataset.item);
    const matching=rows.filter(row=>{
      if(row.dataset.day!==active.dataset.day || !row.dataset.version) return false;
      const other=JSON.parse(row.dataset.item);
      return other.name.toLowerCase()===meal.name.toLowerCase() && (!meal.time || other.time===meal.time);
    });
    const order=['first','second','third','fourth','fifth','sixth','seventh','eighth','ninth','tenth'][matching.indexOf(active)];
    const which=matching.length>1 && order ? 'the '+order+' ' : '';
    const time=meal.time ? ' at '+meal.time : '';
    window.sendAssistantPrompt(`Change ${which}“${meal.name}” on ${active.dataset.day}${time} to `);
  };
  for (const star of $$('[data-rating]',edit)) {
    star.onclick=()=>submit(star,async()=>{
      await request('/api/plan/active/rate_meal',{date:active.dataset.day,meal_type:active.dataset.key,rating:Number(star.dataset.rating)});
      hide();done('Rating saved.',{},'reload');
    },'');
  }
  for (const row of rows){
    for(const toggle of $$('[data-inspect]',row)) toggle.onclick=()=>inspect(row);
    const complete = $('[data-done]',row);
    if(complete) complete.onclick=()=>submit(complete,async()=>{
      const completed=complete.getAttribute('aria-pressed')!=='true';
      const result=await request('/api/kitchen/entry',{...entry(row),op:'complete',completed});
      done(completed?'Marked done.':'Back on the plan.',result,'reload');
    },'');
  }
  if(!page) return;
  const strip=$('.date-strip',page), dates=$$('[data-show-day]',strip);
  for(const button of dates) button.onclick=()=>choose(button.dataset.showDay);
  strip.addEventListener('keydown',event=>{
    if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    const index=dates.indexOf(event.target);
    const distance={ArrowLeft:-1,ArrowRight:1,ArrowUp:-7,ArrowDown:7}[event.key];
    if(index<0 || !distance || (Math.abs(distance)>1 && !strip.classList.contains('month'))) return;
    event.preventDefault();
    const target=dates[index+distance];
    if (target) {
      target.focus();
      choose(target.dataset.showDay);
    } else {
      const date=new Date(event.target.dataset.showDay+'T12:00:00');
      date.setDate(date.getDate()+distance);
      location.assign(changeDate(localDateISO(date)));
    }
  });
  // A wide custom date range already scrolls horizontally. Keep both iOS edge gestures free.
  let swipe;
  strip.addEventListener('touchstart',event=>{
    const touch=event.touches[0];
    swipe=event.touches.length===1 && touch.clientX>28 && touch.clientX<innerWidth-28 &&
      strip.scrollWidth<=strip.clientWidth+1 ? touch : null;
  },{passive:true});
  strip.addEventListener('touchcancel',()=>{swipe=null;},{passive:true});
  strip.addEventListener('touchend',event=>{
    if (!swipe) return;
    const dx=event.changedTouches[0].clientX-swipe.clientX,dy=event.changedTouches[0].clientY-swipe.clientY;
    swipe=null;
    if (Math.abs(dx)>Math.max(54,Math.abs(dy)*2)) (dx>0?$('#previousDates'):$('#nextDates')).click();
  },{passive:true});
  $('#jumpTo').onchange=event=>{if(event.target.value) location.assign(changeDate(event.target.value));};
  $('#planView').onchange=event=>location.assign(changeDate(page.dataset.date,event.target.value));
  if(viewer) return;
  const quick=$('#planQuick'), name=$('#quickName');
  const paste=$('#pastePlan'), source=$('#planSource');
  const buffer='rb-plan-notes:'+document.body.dataset.account+':'+document.body.dataset.kitchen;
  const quickBuffer=buffer+':entry';
  name.value=store.get(quickBuffer,'');
  name.addEventListener('input',()=>name.value ? store.set(quickBuffer,name.value) : store.remove(quickBuffer));
  function openPaste(notes=''){
    const previous=store.get(buffer,'');
    const current=notes.trim();
    source.value=current && current!==previous.trim() ? [previous.trim(),current].filter(Boolean).join('\n') : previous;
    paste.elements.start.value=page.dataset.date;
    store.set(buffer,source.value);
    $('.status',paste).textContent=previous?'Your unsaved plan is here.':'';
    show('pasteMenu');
  }
  for(const button of $$('[data-paste-plan]')) button.onclick=()=>openPaste();
  for(const button of $$('[data-repeat-item]')) button.onclick=()=>submit(button,async()=>{
    const result=await request('/api/kitchen/entry',{...entry(button),op:'copy',target:page.dataset.date});
    done('Added to plan.',result,'reload');
  },'');
  for(const label of $$('[data-recent-time]')){
    const d=new Date('2000-01-01T'+label.dataset.recentTime);
    if(!Number.isNaN(d.getTime())) label.textContent=d.toLocaleTimeString([],{hour:'numeric',minute:'2-digit'});
  }
  name.addEventListener('paste',e=>{
    const text=e.clipboardData?.getData('text/plain').trim();
    if(!text || !/\r|\n/.test(text)) return;
    e.preventDefault();
    const start=name.selectionStart, end=name.selectionEnd;
    openPaste(name.value.slice(0,start)+text+name.value.slice(end));
  });
  source.oninput=()=>store.set(buffer,source.value);
  paste.onsubmit=event=>{
    event.preventDefault();
    submit(event.submitter,async()=>{
      const text=source.value, start=paste.elements.start.value;
      if(text.length>source.maxLength) throw new Error('Split this plan into a couple of smaller lists.');
      const result=await request('/api/kitchen/plan/paste',{text,start,match:!!paste.elements.match?.checked});
      if(source.value===text)store.remove(buffer);
      location.assign(result.url);
    },'Reading your plan…',$('.status',paste));
  };
  const selectedRecipe=()=>$$('#savedRecipes option').find(o=>o.value===name.value.trim())?.dataset.recipe;
  quick.onsubmit=event=>{
    event.preventDefault();
    submit(event.submitter,async()=>{
      const result=await request('/api/kitchen/entry',{date:page.dataset.date,name:name.value.trim(),recipe_id:selectedRecipe(),quick:true});
      store.remove(quickBuffer);
      done('Added to plan.',result,'reload');
    },'');
  };
  $('#planTime').onclick=()=>window.RB.addEntry({name:name.value.trim(),date:page.dataset.date,recipe_id:selectedRecipe()});
  $('[data-idea-day]').onclick=()=>{
    draft.elements.start.value=page.dataset.date;
    draft.elements.duration.value=1;
    show('draftPlan');
  };
  function planRequest(){
    const data=Object.fromEntries(new FormData(draft));
    for(const name of ['use_inventory','use_cookbook','use_history','use_ideas','use_calendar','use_preferences','providerOptIn','replace','schedule']) data[name]=draft.elements[name].checked;
    if(data.mix==='0') data.model='builtin';
    data.recipient=Array.from(draft.elements.model.options).find(o=>o.value===data.model)?.dataset.recipient || '';
    return data;
  }
  draft.onsubmit=event=>{
    event.preventDefault();
    const data=planRequest();
    submit(event.submitter,async()=>{
      const result=await request('/api/kitchen/plan',data);
      location.assign(result.url);
    },'Preparing your draft…',$('.status',draft));
  };
  const cost=$('#costPreview');
  draft.addEventListener('input',()=>{if(cost)$('#costResult').textContent='';});
  if(cost) cost.onclick=()=>submit(cost,async()=>{
    const data=planRequest();
    const response=await request('/api/estimate',{...data,model_id:data.model});
    $('#costResult').textContent=response.estimate;
  },'Estimating…',$('.status',draft));
  const query=new URLSearchParams(location.search);
  if(query.has('add')) window.RB.addEntry({date:page.dataset.date});
  if(query.has('draft')) show('draftPlan');
  if(query.has('paste')){
    openPaste();
    history.replaceState({},'',changeDate(page.dataset.date));
  }
})();
