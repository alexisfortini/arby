(() => {
  'use strict';
  const { $, $$, esc, request, submit, show, hide, done, copyText } = RB;
  const form = $('#rangeForm');
  if (!form) return;
  const {start,end,filter,operation,target,change,value,replacement}=form.elements;
  const apply = $('#rangeApply'), status = $('.status',form), options = $('#rangeChoices');
  const date = s => new Date(s+'T12:00:00');
  const format = s => date(s).toLocaleDateString(undefined,{weekday:'short',month:'short',day:'numeric'});
  const shareDate = s => date(s).toLocaleDateString('en-US',{weekday:'short',month:'short',day:'numeric',year:'numeric'});
  const time = s => s ? new Date('2000-01-01T'+s).toLocaleTimeString([],{hour:'numeric',minute:'2-digit'}) : '';
  const addDays = (s,n) => {const d=date(s); d.setDate(d.getDate()+n);return localDateISO(d);};
  const range = (s,e) => s===e ? format(s) : format(s)+' – '+format(e);
  const list = $('#rangeList'), includeRecipes=form.elements.with_recipes;
  let loadingRecipes;
  function formatRecipe(item) {
    const {servings,ingredients=[],instructions=[]}=item.details;
    const lines=[item.name];
    if(servings)lines.push('Serves '+servings);
    if(ingredients.length) lines.push('Ingredients',...ingredients);
    if(instructions.length) lines.push('Steps',...instructions.map((step,i)=>String(i+1)+'. '+step));
    return lines.join('\n');
  }
  if(document.body.dataset.role==='viewer') for(const option of operation.options) option.disabled=option.value!=='share';
  let entries=[], checked=[], exact='', fetching, preference=1, rangeDays=7, busy=false;
  function update() {
    const op=operation.value;
    const first=checked[0]?.date, last=checked.at(-1)?.date;
    for(const node of $$('[data-controls]',form)) node.hidden=!node.dataset.controls.split(' ').includes(op);
    replacement && (replacement.required = op==='replace');
    target.required = ['move','copy'].includes(op);
    value.required = op==='edit' && change.value==='name';
    value.disabled = op!=='edit';
    const n=checked.length, items=n===1?'entry':'entries';
    $('#rangeCount').textContent = fetching ? 'Loading entries…' : entries.length ? `${n} selected · Review entries` : 'No entries here';
    const buttons = {move:'Move',copy:'Copy',edit:'Update',delete:'Remove',replace:'Replace'};
    apply.textContent = op==='share' ? (navigator.share?'Share plan':'Copy plan') : `${buttons[op]} ${n} ${items}`;
    apply.classList.toggle('range-remove',op==='delete');
    const include=op==='share' && checked.some(entry=>entry.has_recipe);
    $('#rangeRecipeOption').hidden=!include;
    if(!include)includeRecipes.checked=false;
    const waiting=includeRecipes.checked && !!loadingRecipes;
    apply.disabled=!n || busy || waiting;
    $('#rangeCopy').disabled=waiting;
    $('#planText').value='';
    $('#rangeCopy').hidden=op!=='share' || !navigator.share || !n;
    let message = n ? range(first,last) : 'Change the dates or check your selection above.';
    if(n && target.required && target.value){
      const shift=Math.round((date(target.value)-date(first))/86400000);
      const finish=addDays(last,shift);
      message+=` → ${range(target.value,finish)}. Your other meals stay in place.`;
    }
    if (n && op==='share') {
      let previous='';
      const lines=[];
      for(const item of checked){
        if(previous!==item.date){ lines.push((previous?'\n':'')+shareDate(item.date)); previous=item.date; }
        lines.push('• '+[time(item.time),item.label,item.name].filter(Boolean).join(' · '));
      }
      message='Only dates, times, labels and names are included.';
      if(waiting) message='Getting your recipes…';
      else if(includeRecipes.checked) {
        const recipes=[...new Set(checked.filter(item=>item.details).map(formatRecipe))];
        if(recipes.length)lines.push('\n— Recipes from Arby —\n'+recipes.join('\n\n'));
        message='Includes serving counts, ingredients and steps. Check the text and share only recipes you have permission to share.';
      }
      $('#planText').value=lines.join('\n');
    } else if(n && op!=='copy' && checked.some(e=>e.completed)) {
      message+=' · Includes finished entries. Cooking history stays as it is.';
    }
    $('#rangeSummary').textContent=message;
  }
  const clockOffset = n => { preference=n; if(checked.length) target.value=addDays(checked[0].date,n); update(); };
  const choices = () => $$('input[type=checkbox]',options);
  function collect() {
    checked=choices().filter(box=>box.checked).map(box=>entries[Number(box.value)]);
    if (preference!==null && checked.length) target.value=addDays(checked[0].date,preference);
    update();
  }
  function rebuild() {
    const query=filter.value.trim().toLocaleLowerCase();
    options.innerHTML=entries.map((item,i)=>{
      const match=exact ? item.name.toLocaleLowerCase()===exact.toLocaleLowerCase() :
        [item.name,item.label].join(' ').toLocaleLowerCase().includes(query);
      if(!match) return '';
      const meta=[format(item.date),time(item.time),item.label,item.completed?'Done':''].filter(Boolean).join(' · ');
      return `<label class="check"><input type="checkbox" value="${i}" checked><span>${esc(item.name)}<small>${esc(meta)}</small></span></label>`;
    }).join('');
    collect();
  }
  includeRecipes.onchange=async()=>{
    loadingRecipes?.abort();
    if(!includeRecipes.checked || entries.every(item=>!item.has_recipe || item.details)){update();return;}
    const controller=new AbortController();
    loadingRecipes=controller;
    status.textContent='';
    update();
    try {
      const query=new URLSearchParams({start:start.value,end:end.value,recipes:'1'});
      const result=await request('/api/kitchen/entries?'+query,undefined,{signal:controller.signal});
      if(loadingRecipes!==controller)return;
      const recipes=new Map(result.entries.map(row=>[row.version,row.details]));
      if(entries.some(row=>row.has_recipe && !recipes.has(row.version)))throw Error('The plan changed. Reopen this selection to share the latest recipes.');
      for(const item of entries)if(item.has_recipe)item.details=recipes.get(item.version);
    } catch(error) {
      if(error.name!=='AbortError') {
        includeRecipes.checked=false;
        status.textContent=error.message;
      }
    } finally {
      if(loadingRecipes===controller){loadingRecipes=null;update();}
    }
  };
  async function load() {
    loadingRecipes?.abort();
    loadingRecipes=null;
    includeRecipes.checked=false;
    fetching?.abort();
    const controller = new AbortController();
    fetching=controller;
    entries=[]; status.textContent=''; rebuild();
    try {
      if (!start.value || !end.value || end.value < start.value) throw new Error('Choose an end date on or after the start.');
      const query=new URLSearchParams({start:start.value,end:end.value});
      const result=await request('/api/kitchen/entries?'+query,undefined,{signal:controller.signal});
      if(fetching===controller) entries=result.entries;
    } catch(error) {
      if(error.name!=='AbortError') status.textContent=error.message;
    } finally {
      if(fetching===controller){ fetching=null; rebuild(); }
    }
  }
  function preset(n) {
    rangeDays=n;
    end.value=addDays(start.value,n-1);
    for(const button of $$('[data-range]')) button.setAttribute('aria-pressed', String(+button.dataset.range===n));
    load();
  }
  for(const button of $$('[data-plan-batch]')) button.onclick=()=>{
    form.reset();
    preference=1;
    exact=button.dataset.entryName || '';
    start.value=button.dataset.entryDate || $('#planPage')?.dataset.date || localDateISO();
    filter.value=exact;
    operation.value = document.body.dataset.role==='viewer' ? 'share' : exact ? 'edit' : 'move';
    change.onchange();
    list.open=false;
    show('planRange');
    preset(exact ? 90 : $('#planPage') ? 7 : 30);
  };
  for(const button of $$('[data-range]')) button.onclick=()=>preset(+button.dataset.range);
  for(const button of $$('[data-offset]')) button.onclick=()=>clockOffset(+button.dataset.offset);
  start.onchange=()=>start.value && rangeDays ? preset(rangeDays) : load();
  end.onchange=()=>{
    rangeDays=0;
    for(const button of $$('[data-range]')) button.setAttribute('aria-pressed','false');
    load();
  };
  filter.oninput=()=>{exact='';rebuild();};
  options.onchange=collect;
  $('#rangeAll').onclick=()=>{for(const box of choices()) box.checked=true;collect();};
  $('#rangeClear').onclick=()=>{for(const box of choices()) box.checked=false;collect();};
  operation.onchange=update;
  target.onchange=()=>{preference=null;update();};
  change.onchange=()=>{
    value.value='';
    value.type=change.value==='time'?'time':'text';
    value.maxLength=change.value==='name'?200:80;
    $('#rangeValue span').textContent=`New ${change.value}`+(change.value==='name'?'':' · Leave blank to clear');
    update();
  };
  async function copy() {
    try { await copyText($('#planText').value);hide();showToast('Plan copied.'); }
    catch { $('#planText').select();status.textContent='Select the plan above and copy it.'; }
  }
  $('#rangeCopy').onclick=copy;
  form.onsubmit=async event=>{
    event.preventDefault();
    if(!checked.length || busy || fetching || (includeRecipes.checked && loadingRecipes)) return;
    const op=operation.value;
    const payload={op,entries:checked.map(({date,key,version})=>({date,key,version}))};
    if(op==='share'){
      if(!navigator.share) return copy();
      try { await navigator.share({title:'My plan',text:$('#planText').value});hide(); }
      catch(error){ if(error.name!=='AbortError') status.textContent='Try copying your plan instead.'; }
      return;
    }
    if(op==='delete' && !confirm(`Remove ${checked.length} selected ${checked.length===1?'entry':'entries'} from your plan?`)) return;
    if(op==='move'||op==='copy') payload.target=target.value;
    if(op==='edit') payload[change.value]=value.value.trim();
    if(op==='replace') payload.recipe_id=replacement.value;
    busy=true;
    await submit(apply,async()=>{
      const result=await request('/api/kitchen/batch',payload);
      hide();
      const url=op==='move'||op==='copy' ? '/calendar?date='+result.date : 'reload';
      done(result.count===1 ? 'Plan updated.' : `${result.count} entries updated.`,result,url);
    },'Saving…',status);
    busy=false;
    update();
  };
})();
