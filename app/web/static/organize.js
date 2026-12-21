/* Each edit stays on screen until one version-checked transaction succeeds. */
(() => {
  'use strict';
  const { $, $$, esc, icon, submit, done, request } = window.RB;
  const list=$('#arrangeList'), form=$('#rearrange'), save=$('#saveWeek');
  const start=$('#windowStart').value, span=Number($('#windowDays').value);
  const undo=$('#undoPlanEdit'), previous=$('#reusePlan'), shift=$('#moveAll'), status=$('#editorNotice');
  const snapshot=[], originals=new Map();
  let items=[], serial=0, lastInput='', locked=false, imported=false, loaded=false;
  const add=(day,n)=>{
    const value=new Date(day+'T12:00:00');
    value.setDate(value.getDate()+n);
    return localDateISO(value);
  };
  const format=day=>new Date(day+'T12:00:00').toLocaleDateString(undefined,{weekday:'short',month:'short',day:'numeric'});
  const plus=(key,title,symbol)=>`<button type="button" class="round quiet" data-cmd="${key}" title="${title}" aria-label="${title}">${icon(symbol)}</button>`;
  const record=(row,target,op)=>({id:++serial,date:row.date,key:row.key,version:row.version,
    name:row.name||'',label:row.label||'',time:row.time||'',target,op});
  function altered(row) {
    const origin=originals.get(row.id);
    return !origin || ['name','label','time','target','op'].some(k=>origin[k]!==row[k]);
  }
  function update() {
    const n=items.filter(altered).length;
    save.disabled=locked || !n;
    undo.disabled=locked || !snapshot.length;
    shift.disabled=locked || !items.some(row=>row.op!=='delete');
    previous.disabled=!loaded || locked || imported;
    $('#changeCount').textContent=n===0?'No changes':n===1?'1 change':n+' changes';
  }
  function remember() {
    snapshot.push({items:items.map(r=>({...r})),imported});
    if(snapshot.length>25)snapshot.shift();
    lastInput='';
  }
  function draw(focus,editing=false) {
    const grouped=new Map();
    for(let i=0;i<span;i++) grouped.set(add(start,i),[]);
    for(const row of items){
      if(row.op==='delete')continue;
      if(!grouped.has(row.target))grouped.set(row.target,[]);
      grouped.get(row.target).push(row);
    }
    list.innerHTML=[...grouped.keys()].sort().map(day=>{
      const rows=grouped.get(day);
      const content=rows.map(row=>{
        const caption=[row.time && new Date('2000-01-01T'+row.time).toLocaleTimeString([],{hour:'numeric',minute:'2-digit'}),row.label].filter(Boolean).join(' · ')||'Details';
        return `<article class="arrange-row${altered(row)?' changed':''}" data-uid="${row.id}">
          <input class="item-title" name="name" value="${esc(row.name)}" required maxlength="200" autocomplete="off" aria-label="Entry name" placeholder="Meal, snack or drink…">
          <div class="tools">
            <button class="text-action" type="button" data-cmd="details" aria-expanded="false" title="Edit date, time or label">${icon('clock')}<span>${esc(caption)}</span></button>
            ${plus('earlier','Move one day earlier','chevron-left')}${plus('later','Move one day later','chevron-right')}
            ${plus('copy','Duplicate this entry','copy')}${plus('remove','Remove this entry','x')}
          </div>
          <div class="fields" hidden>
            <label class="field">Day<input name="target" type="date" required value="${esc(row.target)}"></label>
            <label class="field">Time<input name="time" type="time" value="${esc(row.time)}"></label>
            <label class="field">Label<input name="label" maxlength="80" autocomplete="off" value="${esc(row.label)}" placeholder="Optional…"></label>
          </div>
        </article>`;
      }).join('');
      return `<section class="organize-day" data-for="${day}"><div class="actions spread"><h2>${esc(format(day))}</h2>
        <button class="text-action" type="button" data-add="${day}" aria-label="Add on ${esc(format(day))}">${icon('plus')} Add</button></div>
        ${content?'<div class="ios-grouped-list">'+content+'</div>':'<p class="arrange-empty">Open day</p>'}</section>`;
    }).join('');
    window.renderLucide();
    update();
    if(focus){
      const target=$('[data-uid="'+focus+'"]');
      if(target){
        target.scrollIntoView({block:'nearest'});
        const control=$(editing?'.item-title':'[data-cmd=later]',target);
        control.focus({preventScroll:true});
        if(editing)control.select();
      }
    }
  }
  const entry=node=>items.find(row=>row.id===Number(node.dataset.uid));
  list.addEventListener('input',event=>{
    const input=event.target, node=input.closest('[data-uid]');
    if(locked || !node || !input.name)return;
    const row=entry(node), key=row.id+'-'+input.name;
    if(lastInput!==key) {remember();lastInput=key;}
    if(input.name!=='target' || input.value) row[input.name]=input.value;
    node.classList.toggle('changed',altered(row));
    update();
  });
  list.addEventListener('focusout',()=>{lastInput='';});
  list.addEventListener('change',event=>{
    const input=event.target,node=input.closest('[data-uid]');
    if(!node || locked)return;
    if(input.name==='target' && input.value)draw(entry(node).id);
    if(['time','label'].includes(input.name)){
      const row=entry(node);
      $('[data-cmd=details] span',node).textContent=[row.time,row.label].filter(Boolean).join(' · ')||'Details';
    }
  });
  list.onclick=event=>{
    const button=event.target.closest('button');
    if(!button || locked)return;
    if(button.dataset.add){
      remember();
      const row=record({},button.dataset.add,'new');
      items.push(row); draw(row.id,true); return;
    }
    const node=button.closest('[data-uid]'), row=entry(node), command=button.dataset.cmd;
    if(command==='details'){
      const box=$('.fields',node);
      box.hidden=!box.hidden;
      button.setAttribute('aria-expanded',String(!box.hidden));
      return;
    }
    remember();
    if(command==='remove'){
      if(row.op==='edit')row.op='delete';
      else items.splice(items.indexOf(row),1);
      draw();return;
    }
    if(command==='copy'){
      const copy=record(row,row.target,row.op==='new'?'new':'duplicate');
      items.splice(items.indexOf(row)+1,0,copy);draw(copy.id,true);return;
    }
    row.target=add(row.target,command==='earlier'?-1:1);
    draw(row.id);
    status.textContent=row.name+' → '+format(row.target);
  };
  undo.onclick=()=>{
    if(locked || !snapshot.length)return;
    const state=snapshot.pop();
    items=state.items;imported=state.imported;lastInput='';
    status.textContent='Last change undone.';
    draw();
  };
  shift.onclick=()=>{
    if(locked)return;
    remember();
    for(const row of items)if(row.op!=='delete')row.target=add(row.target,1);
    draw();status.textContent='Moved every entry forward one day.';
  };
  const load=async first=>(await request('/api/kitchen/entries?'+new URLSearchParams({start:first,end:add(first,span-1)}))).entries;
  previous.onclick=async()=>{
    if(locked || imported)return;
    locked=true;update();
    try{
      const old=await load(add(start,-span));
      if(!old.length){status.textContent='No entries in the previous date range.';return;}
      remember();imported=true;
      items.push(...old.map(row=>record(row,add(row.date,span),'duplicate')));
      draw();
      status.textContent='Added '+old.length+' copies to this draft. Your original plan stays in place.';
    }catch(error){status.textContent=error.message;}
    finally{locked=false;update();}
  };
  const warn=event=>{
    if(items.some(altered)){event.preventDefault();event.returnValue='';}
  };
  window.addEventListener('beforeunload',warn);
  form.onsubmit=event=>{
    event.preventDefault();
    if(locked || !items.some(altered))return;
    const changes=items.filter(altered).map(({id,...data})=>data);
    submit(save,async()=>{
      locked=true;
      list.inert=true;
      update();
      try{
        const result=await request('/api/kitchen/rearrange',{changes});
        window.removeEventListener('beforeunload',warn);
        done(result.count===1?'Plan updated.':result.count+' changes saved.',result,'/calendar?date='+result.date);
      } finally { locked=false;list.inert=false;update(); }
    },'Saving…',status);
  };
  load(start).then(rows=>{
    items=rows.map(row=>record(row,row.date,'edit'));
    items.forEach(row=>originals.set(row.id,{...row}));
    status.textContent='';
    loaded=true;
    draw();
  }).catch(e=>status.textContent=e.message);
})();
