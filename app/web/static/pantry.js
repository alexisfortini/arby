(() => {
  'use strict';
  const { $, $$, esc, icon, submit, request, done, show, hide, store } = window.RB;
  const items = JSON.parse($('#pantryData').textContent);
  const rows = $('#pantryRows');
  const edit = $('#editPantry');
  const add = $('#addPantry');
  const filter = $('#pantryFilter');
  const field = $('#pantryList');
  const search=$('#pantrySearch'), find=$('#findPantry');
  const key='arby-pantry:'+document.body.dataset.account+':'+document.body.dataset.kitchen;
  const editable=document.body.dataset.role!=='viewer';
  if (editable) {
    field.value=store.get(key+':draft','');
    field.addEventListener('input',()=>{
      if(field.value) store.set(key+':draft',field.value);
      else store.remove(key+':draft');
    });
  }
  function searchOpen(open) {
    $('#findIngredient').hidden=!open;
    find.setAttribute('aria-expanded',String(open));
    if(!open) search.value='';
  }
  if(rows) {
    let last;
    try { last=JSON.parse(store.get(key)); } catch {}
    const target = new URLSearchParams(location.hash.slice(1)).get('item');
    if(last && !items.some(row=>row.id===target)) {
      search.value=last.search || '';
      for(const choice of $$('select',filter)) {
        if([...choice.options].some(o=>o.value===last[choice.name])) choice.value=last[choice.name];
      }
      searchOpen(!!search.value);
    }
    find.onclick=()=>{
      const open=$('#findIngredient').hidden;
      searchOpen(open);
      if(open) search.focus();
      else render();
    };
    search.addEventListener('keydown',event=>{
      if(event.key==='Escape' && !search.value){searchOpen(false);find.focus();}
    });
  }
  let selected;
  const categories = {
    produce:/apple|banana|berr|lemon|lime|onion|garlic|potato|tomato|carrot|lettuce|spinach|herb|cilantro|avocado|pepper|broccoli|pea|squash|kale|basil|cucumber|grape|orange|fruit|parsley/i,
    protein:/chicken|beef|pork|fish|salmon|shrimp|turkey|tofu|bean|lentil|sausage|ham|tuna|tempeh|steak|meat/i,
    dairy:/milk|cream|cheese|butter|yogurt|egg/i,
    spices:/salt|pepper|paprika|cumin|oregano|cinnamon|sauce|oil|vinegar|soy|mustard|spice/i,
    pantry:/flour|sugar|rice|pasta|noodle|cereal|oat|bread|canned|snack/i
  };
  const iso = window.localDateISO();
  const ago = row => row.expiry_date ? (Date.parse(row.expiry_date)-Date.parse(iso))/86400000 : Infinity;
  const soon = row => ago(row) <= 3 && row.quantity > 0;
  let openingHit = location.hash.startsWith('#item=');
  document.addEventListener('rb-reveal-item',event=>{
    if (!rows || !items.some(row=>row.id===event.detail)) return;
    searchOpen(false);
    filter.reset();
    openingHit = true;
    render();
    openingHit = false;
  });
  function render() {
    if (!rows) return;
    const query = search.value.toLowerCase().trim();
    const {category, order} = Object.fromEntries(new FormData(filter));
    if (!openingHit) {
      if(query || category!=='all' || order!=='new') store.set(key,JSON.stringify({search:search.value,category,order}));
      else store.remove(key);
    }
    const results = items.slice().reverse().filter(row => {
      const text = (row.item + ' ' + (row.brand || '')).toLowerCase();
      return text.includes(query) && (category === 'all' || (category === 'expiring' && soon(row)) ||
        (category==='staple' && row.staple) || (category==='unmeasured' && row.unmeasured) ||
        (category === 'low' && !row.unmeasured && row.quantity<=1) || categories[category]?.test(text));
    });
    if (order === 'alpha') results.sort((a,b) => a.item.localeCompare(b.item));
    if (order === 'date') results.sort((a,b) => ago(a) - ago(b));
    $('#resetFilter').hidden = !query && category==='all' && order==='new';
    const count = items.filter(soon).length;
    $('#useSoon').hidden = !count || !$('#resetFilter').hidden;
    $('#useSoon').textContent = count+' to check';
    $('#pantryCount').textContent = results.length+(results.length === 1 ? ' item' : ' items');
    $('#noItems').hidden = rows.hidden = false;
    if (!results.length) rows.hidden = true;
    else $('#noItems').hidden = true;
    rows.innerHTML = results.map(row => {
      const days = ago(row);
      const date = !Number.isFinite(days) ? '' : days===0 ? 'Dated today' : days===1 ? 'Dated tomorrow' :
        days>1 && days<=3 ? 'Dated in '+days+' days' : new Date(row.expiry_date+'T12:00:00').toLocaleDateString(undefined,{month:'short',day:'numeric',year:'numeric'});
      const detail = [row.staple?'Staple':'', row.brand, row.size_value ? (row.size_value+' '+(row.size_unit || '')) : '', !row.quantity ? 'Out of stock' : ''].filter(Boolean).map(esc);
      if (date) detail.push(`<span class="${soon(row)?'danger':''}">${days<0?'Past date · ':''}${esc(date)}</span>`);
      if (row.unmeasured){
        const label = '<strong>'+esc(row.item)+'</strong>'+(detail.length?'<small>'+detail.join(' · ')+'</small>':'');
        return `<div class="pantry-row" data-item="${esc(row.id)}">${!editable?'<div class="item-info">'+label+'</div>':'<button type="button" data-edit-item>'+label+'</button>'}<span class="on-hand-pill">On hand</span></div>`;
      }
      if (document.body.dataset.role==='viewer') return '<div class="pantry-row" data-item="'+esc(row.id)+'"><div class="item-info"><strong>'+esc(row.item)+'</strong>'+
        (detail.length ? '<small>'+detail.join(' · ')+'</small>' : '')+'</div><strong>'+esc(row.quantity)+' '+esc(row.unit==='ct'?'':row.unit)+'</strong></div>';
      return `<div class="pantry-row" data-item="${esc(row.id)}">
        <button type="button" data-edit-item><strong>${esc(row.item)}</strong>${detail.length ? '<small>'+detail.join(' · ')+'</small>' : ''}</button>
        <div class="stepper"><button class="round quiet" type="button" data-delta="-1" aria-label="Use one ${esc(row.item)}" ${row.quantity<=0?'disabled':''}>${icon('minus')}</button>
        <button class="quantity" type="button" data-edit-item aria-label="Edit ${esc(row.item)}, ${esc(row.quantity)} ${esc(row.unit)}">${esc(row.quantity)} ${esc(row.unit==='ct'?'':row.unit)}</button>
        <button class="round quiet" type="button" data-delta="1" aria-label="Add one ${esc(row.item)}">${icon('plus')}</button></div>
      </div>`;
    }).join('');
    if (editable) $$('.pantry-row',rows).forEach((node,index)=>{
      const item = results[index];
      RB.rowActions(node,[
        {label:'Restock',icon:'shopping-basket',run:button=>restock(item,button)},
        {label:'Delete',icon:'trash-2',danger:true,run:button=>submit(button,
          ()=>save({id:item.id},'Removed from pantry.'),'')}
      ],null,()=>!!node.querySelector('[aria-busy=true]'));
    });
  }
  function openItem(row) {
    selected = row;
    edit.reset();
    for (const el of $$('[name]',edit)) {
      if(el.type==='checkbox')el.checked=Boolean(row?.[el.name]);
      else el.value = row?.unmeasured && el.name==='quantity' ? '' : row?.[el.name] ?? '';
    }
    $('#itemActions').hidden = !row;
    $('details',edit).open = false;
    $('.status',edit).textContent = '';
    show('pantryItem');
    if (!row) edit.elements.item.focus();
  }
  function save(data, label) { return request('/api/kitchen/pantry',data).then(r => {
    if(!data.id) store.remove(key);
    if(data.text===field.value) {store.remove(key+':draft');field.value='';}
    RB.activity?.record('pantry','Pantry',label || (r.count===1?'Item added':r.count+' items added'),'/pantry');
    hide(); done(label || (r.count === 1 ? 'Added to pantry.' : 'Added '+r.count+' items.'), r, '/pantry');
  }); }
  add.addEventListener('submit',e=>{
    e.preventDefault();
    submit(e.submitter,()=>save({text:field.value}), '');
  });
  $$('#pantryPage [data-stock]').forEach(el=>el.addEventListener('click',()=>submit(el,()=>save({text:el.dataset.stock}),'')));
  $('#manualPantry').onclick=()=>openItem();
  $('#typeInstead')?.addEventListener('click',()=>{hide();field.focus();});
  search?.addEventListener('input',render);
  $('#resetFilter')?.addEventListener('click',()=>{searchOpen(false); filter.reset(); render();find.focus({preventScroll:true});});
  $('#useSoon')?.addEventListener('click',()=>{filter.elements.category.value='expiring'; filter.elements.order.value='date'; render();});
  filter?.addEventListener('submit',e=>{e.preventDefault();hide();render();});
  rows?.addEventListener('click',e=>{
    const el=e.target.closest('button');
    if (!el?.closest('[data-item]')) return;
    const row=items.find(i=>i.id===el.closest('[data-item]').dataset.item);
    if (!el.dataset.delta) return openItem(row);
    const controls=$$('button',el.closest('.pantry-row'));
    submit(el, async()=>{
      controls.forEach(b=>b.disabled=true);
      try {
        const result=await request('/pantry/increment/'+encodeURIComponent(row.id),{delta:Number(el.dataset.delta)});
        row.quantity=result.new_quantity;
      } finally {
        render();
        const updated=$$('[data-item]',rows).find(node=>node.dataset.item===row.id);
        if(updated) $(`[data-delta="${el.dataset.delta}"]:not(:disabled)`,updated)?.focus({preventScroll:true});
      }
    },'');
  });
  edit.onsubmit=e=>{
    e.preventDefault();
    const item=Object.fromEntries(new FormData(edit));
    item.staple=edit.elements.staple.checked;
    item.unmeasured=item.quantity==='';
    submit(e.submitter,()=>save(selected?{id:selected.id,item}:{items:[item]},selected?'Ingredient updated.':''),'Saving…',$('.status',edit));
  };
  $('#removePantry').onclick=e=>submit(e.currentTarget,()=>save({id:selected.id},'Removed from pantry.'),'Removing…',$('.status',edit));
  function restock(item,button) {
    return submit(button,async()=>{
      const result=await request('/api/kitchen/shop',{items:[item.item]});
      hide();done('Added to shopping.',result);
    },'');
  }
  $('#restock').onclick=e=>restock(selected,e.currentTarget);
  const scan = $('#scanPantry'), review = $('#scanReview');
  scan?.addEventListener('submit',e=>{
    e.preventDefault();
    submit(e.submitter,async()=>{
      const data=new FormData(scan);
      if(!data.get('image')?.size) data.delete('image');
      const result=await request('/pantry/scan',data);
      review.elements.items.value=result.items.map(i=>[i.quantity,i.unit,i.brand,i.item].filter(x=>x || x===0).join(' ')).join('\n');
      scan.hidden=true;review.hidden=false;
    },'Reading…',$('.status',scan));
  });
  review?.addEventListener('submit',e=>{
    e.preventDefault();
    submit(e.submitter,()=>save({text:review.elements.items.value}),'Adding…',$('.status',review));
  });
  $('#retryScan')?.addEventListener('click',()=>{scan.hidden=false;review.hidden=true;});
  if(new URLSearchParams(location.search).has('add')) field.focus();
  render();
  openingHit = false;
})();
