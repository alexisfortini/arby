(() => {
  'use strict';
  const { $, $$, esc, icon, submit, request, done, show, hide, store, copyText } = window.RB;
  const {items, matches, stocked} = JSON.parse($('#groceryData').textContent);
  const key = 'groceries-'+document.body.dataset.account+'-'+document.body.dataset.kitchen;
  const groups = new Map([
    ['Frozen',/frozen|ice cream|sorbet/i],
    ['Oils, Spices & Condiments',/oil|vinegar|salt|black pepper|paprika|cumin|oregano|thyme|rosemary|chili powder|cinnamon|sauce|mustard|mayo|ketchup|spice|peppercorn/i],
    ['Produce',/apple|banana|berr|lemon|lime|orange|onion|garlic|shallot|scallion|potato|tomato|carrot|celery|lettuce|spinach|kale|arugula|herb|cilantro|parsley|basil|avocado|bell pepper|jalapeño|pepper|broccoli|cucumber|zucchini|mushroom|squash|ginger|mint|peach|banana/i],
    ['Meat & Seafood',/chicken|beef|steak|ground meat|pork|bacon|sausage|fish|salmon|tuna|shrimp|turkey|lamb|tofu/i],
    ['Dairy & Refrigerated',/milk|cream|cheese|cheddar|parmesan|mozzarella|butter|yogurt|egg|sour cream/i],
    ['Drinks',/water|soda|juice|lemonade|coffee|tea\b|kombucha|drink/i],
    ['Bakery',/bread|bagels?|buns?|tortilla|sourdough|brioche|muffins?/i]
  ]);
  const aisle = row => row.category || [...groups].find(([,re])=>re.test(row.name))?.[0] || 'Pantry & Dry Goods';
  const url = '/api/kitchen/shop';
  const page = $('#shoppingPage');
  const period = $('#period'), search = $('#shopSearch'), input = $('#shoppingInput');
  const days={0:'today',2:'the next 3 days',6:'the next 7 days',14:'the next 14 days'};
  const edit = $('#changeGrocery'), stock = $('#stockChecked'), list = $('#shopList');
  let group = store.get(key+'-group','meal');
  let hideChecked = store.get(key+'-hide') === 'yes';
  let current, mode, pending = Promise.resolve();
  const itemByID = new Map(items.map(row=>[row.id,row]));
  period.value = store.get(key+'-period','14');
  if(!period.value) period.value='14';
  function range() {
    const today = Date.parse(page.dataset.today);
    return items.filter(row=>row.custom || period.value==='all' ||
      (period.value!=='custom' && Date.parse(row.date) <= today+(period.value==='14'?13:Number(period.value))*86400000));
  }
  function checkbox(row) {
    const label = [
      stocked.includes(row.id) ? 'Stocked' : matches.includes(row.id) ? 'Check pantry' : '',
      group==='aisle' && row.meal_name
    ].filter(Boolean).map(esc).join(' · ');
    return `<div class="shop-row" data-item="${esc(row.id)}">
      <label><input type="checkbox" ${document.body.dataset.role==='viewer'?'disabled':''} ${row.checked?'checked':''}><span>${esc(row.name)}${label?'<small>'+label+'</small>':''}</span></label>
      ${row.custom ? `<button type="button" class="round quiet" data-change aria-label="Edit ${esc(row.name)}">${icon('ellipsis')}</button>` :
      `<a href="/calendar?date=${encodeURIComponent(row.date)}" class="round quiet" aria-label="View ${esc(row.meal_name)} on plan">${icon('chevron-right')}</a>`}
    </div>`;
  }
  function matchedItems(data=range()) {
    const query=search.value.toLocaleLowerCase().trim();
    return query ? data.filter(row=>[row.name,row.meal_name,aisle(row)].join(' ').toLocaleLowerCase().includes(query)) : data;
  }
  function render() {
    const data=range(), filtered=matchedItems(data);
    const query=search.value.trim();
    const visible=filtered.filter(row=>!hideChecked||!row.checked);
    const checked=data.filter(row=>row.checked);
    const count=data.length-checked.length;
    $('#shopContent').hidden=!data.length;
    $('#emptyShop').hidden=!!data.length;
    $('#shopPeriod span').textContent=period.selectedOptions[0].text;
    $('#askShopping').dataset.ask=days[period.value] ? 'What groceries should I buy for '+days[period.value]+'?' :
      period.value==='all'?'Help me organize my upcoming grocery shopping.':'Help me build a shopping list.';
    $('#shopCount').textContent=count ? count+' left of '+data.length : 'All checked';
    $('#shopProgress').max=Math.max(1,data.length);
    $('#shopProgress').value=checked.length;
    $('#shopSearchBox').hidden=data.length<8 && !query;
    $('#doneList').hidden=!!count || !hideChecked || !!query;
    $('#noSearch').hidden=visible.length>0 || !query;
    stock.hidden=!checked.some(row=>!stocked.includes(row.id));
    $('#copyList').disabled=$('#shareList').disabled=!count;
    $('#shareList').hidden=!count;
    $('#shopOnline').hidden=!count;
    $('#copyList').hidden=!count;
    $('#printList').hidden=!visible.length;
    const toCheck=filtered.filter(item=>!item.checked).length;
    $('#checkAll').hidden=!toCheck;
    $('#uncheckAll').hidden=filtered.length===toCheck;
    $('#checkAll span').textContent=query ? 'Check matches ('+toCheck+')' : 'Check all';
    $('#uncheckAll span').textContent=query ? 'Uncheck matches ('+(filtered.length-toCheck)+')' : 'Uncheck all';
    const likely=data.filter(i=>!i.checked && matches.includes(i.id)).length;
    $('#checkPantry').hidden=!likely;
    $('#checkPantry').innerHTML=icon('carrot')+`<span>${likely} possible pantry ${likely===1?'match':'matches'}</span> Review ${icon('chevron-right')}`;
    $$('[data-group]').forEach(el=>el.setAttribute('aria-pressed',String(group===el.dataset.group)));
    $('#toggleDone').textContent=hideChecked?'Show checked':'Hide checked';
    $('#toggleDone').hidden=!checked.length && !hideChecked;
    const sections=new Map();
    for (const row of visible) {
      const name=group==='aisle' ? aisle(row) : row.custom ? 'My items' :
        row.meal_name+' · '+new Date(row.date+'T12:00:00').toLocaleDateString(undefined,{weekday:'short',month:'short',day:'numeric'});
      if (!sections.has(name)) sections.set(name, []);
      sections.get(name).push(row);
    }
    list.innerHTML=[...sections].map(([name,group])=>`<section><h2>${esc(name)}</h2><div class="ios-grouped-list">${group.map(checkbox).join('')}</div></section>`).join('');
    if (document.body.dataset.role!=='viewer') {
      for (const node of $$('.shop-row',list)) {
        const item=itemByID.get(node.dataset.item);
        const actions = item.custom ? [
          {label:'Edit',icon:'pen-line',run:()=>editItem(item)},
          {label:'Delete',icon:'trash-2',danger:true,run:button=>removeItem(item,button)}
        ] : [{label:item.checked?'Uncheck':'Check',icon:'check',run:()=>setChecked([item],!item.checked)}];
        RB.rowActions(node,actions);
      }
    }
  }
  function setChecked(rows,checked) {
    if(!rows.length) return;
    const previous=rows.map(i=>i.checked);
    rows.forEach(i=>i.checked=checked);
    const id=document.activeElement.closest('[data-item]')?.dataset.item;
    const ids=rows.map(row=>row.id);
    render();
    if(id) {
      const node=$$('[data-item]',list).find(n=>n.dataset.item===id);
      if(node) $('input',node).focus({preventScroll:true});
    }
    // Serialize taps so two quick changes never race each other or revert the whole list.
    pending=pending.then(async()=>{
      await request(url,{checked,ids});
      const left=remaining().length;
      RB.activity?.record('shop','Shopping',left ? left+' remaining' : 'List checked','/plan/grocery',300);
    }).catch(error=>{
      rows.forEach((row,i)=>{ if(row.checked===checked) row.checked=previous[i]; });
      render();showToast(error.message,'error');
    });
  }
  $('#addGrocery').onsubmit=e=>{
    e.preventDefault();
    const names=input.value.split(/[,;\n]+/).map(n=>n.trim()).filter(Boolean);
    submit(e.submitter,async()=>{
      await pending;
      const result=await request(url,{items:names});
      RB.activity?.record('shop','Shopping',names.length===1 ? 'Item added' : names.length+' items added','/plan/grocery');
      store.remove(filterKey);
      store.remove(draftKey);
      input.value='';done(names.length===1?'Added to shopping.':'Added '+names.length+' items.',result,'/plan/grocery');
    },'');
  };
  list.onchange=e=>{
    const row=itemByID.get(e.target.closest('[data-item]').dataset.item);
    setChecked([row], e.target.checked);
  };
  list.onclick=e=>{
    const el=e.target.closest('[data-change]');
    if(!el) return;
    editItem(itemByID.get(el.closest('[data-item]').dataset.item));
  };
  function editItem(item) {
    current=item;
    edit.elements.name.value=current.name;
    edit.elements.category.value=current.category || '';
    $('.status',edit).textContent='';
    show('editGrocery');
  }
  edit.onsubmit=e=>{
    e.preventDefault();submit(e.submitter,async()=>{
      await pending;
      const result=await request(url,{edit:current.id,...Object.fromEntries(new FormData(edit))});
      hide();done('Shopping item updated.',result,'reload');
    },'Saving…',$('.status',edit));
  };
  function removeItem(item,button,status=null) {
    return submit(button,async()=>{
      await pending;
      const result=await request(url,{remove:item.id});
      hide();done('Removed from list.',result,'reload');
    },'Removing…',status);
  }
  $('#deleteGrocery').onclick=e=>removeItem(current,e.currentTarget,$('.status',edit));
  $('#checkAll').onclick=()=>{hide();setChecked(matchedItems().filter(r=>!r.checked),true);};
  $('#uncheckAll').onclick=()=>{hide();setChecked(matchedItems().filter(r=>r.checked),false);};
  $('#toggleDone').onclick=$('#viewDone').onclick=()=>{hideChecked=!hideChecked; store.set(key+'-hide',hideChecked?'yes':'no');render();};
  $$('[data-group]').forEach(b=>b.onclick=()=>{group=b.dataset.group; store.set(key+'-group',group); render();});
  period.onchange=()=>{store.set(key+'-period',period.value); hide();render();};
  const draftKey='arby-'+key+'-draft', filterKey='arby-'+key+'-filter';
  input.value=store.get(draftKey,'');
  search.value=store.get(filterKey,'');
  // Reveal this match without replacing the saved shopping filters.
  function revealItem(hit) {
    if (hit.checked) hideChecked = false;
    if (!range().includes(hit)) period.value = 'all';
    search.value = '';
  }
  const hit = itemByID.get(new URLSearchParams(location.hash.slice(1)).get('item'));
  if (hit) revealItem(hit);
  document.addEventListener('rb-reveal-item',event=>{
    const item = itemByID.get(event.detail);
    if (!item) return;
    revealItem(item);
    render();
  });
  input.addEventListener('input',()=>input.value ? store.set(draftKey,input.value) : store.remove(draftKey));
  search.oninput=()=>{
    if(search.value) store.set(filterKey,search.value);
    else store.remove(filterKey);
    render();
  };
  $('#printList').onclick=()=>{hide();window.print();};
  const remaining = () => range().filter(r=>!r.checked);
  const lines = rows => rows.map(r=>r.name).join('\n');
  $('#copyList').onclick=()=>copyText(lines(remaining())).then(()=>showToast('List copied.')).catch(()=>review('shop',true));
  $('#shareList').onclick=async()=>{
    if(!navigator.share) return $('#copyList').click();
    try { await navigator.share({title:'Shopping list',text:lines(remaining())}); }
    catch(e){ if(e.name!=='AbortError') review('shop',true); }
  };
  const reviewAction=$('#reviewAction'), status=$('#reviewStatus');
  function review(kind,copy=false) {
    mode=kind;
    const isShop=mode==='shop', isStock=mode==='stock';
    const selected=isStock ? range().filter(r=>r.checked && !stocked.includes(r.id)) :
      isShop ? remaining() : remaining().filter(r=>matches.includes(r.id));
    $('#listReviewTitle').textContent=isShop?'Shop online':isStock?'Stock your pantry':'Already have these?';
    $('#listHint').textContent=isShop?'Choose what to take to the store.':isStock?'Arby will add these checked items once. Pantry matches start unselected.':'The names match your pantry. Check amounts before marking them off.';
    $('#copyHint').hidden=!isShop;
    $('#shopSelection').innerHTML=selected.map(row=>`<div class="review-item">
      <label class="menu-item check"><input type="checkbox" value="${esc(row.id)}" ${!isStock || !matches.includes(row.id)?'checked':''}><span>${esc(row.name)}${isStock && matches.includes(row.id)?'<small>Already in pantry</small>':''}</span></label>
      ${isShop?`<button type="button" class="round quiet" data-copy-item="${esc(row.id)}" aria-label="Copy ${esc(row.search_term||row.name)} for store search">${icon('copy')}</button>`:''}
    </div>`).join('');
    $('#selectionDetails').open=!isShop || selected.length<=4;
    $('#storeLinks').hidden=!isShop;
    reviewAction.hidden=isShop;
    reviewAction.textContent=isStock?'Add to pantry':'Check off selected';
    $('#copyFallback').hidden=true;
    status.textContent='';
    updateSelection(); show('listReview');
    if(copy) fallbackCopy();
  }
  function selectedRows() {return $$('#shopSelection input:checked').map(el=>itemByID.get(el.value));}
  function updateSelection() {
    const count=selectedRows().length;
    reviewAction.disabled=!count;
    $('#copySelected').disabled=!count;
    $('#copyFallback').hidden=true;
    if($('#instacartGo')) {
      $('#instacartGo').hidden=true;
      $('#instacartDirect').hidden=false;
      $('#instacartDirect').disabled=!count;
    }
    const total=$$('#shopSelection input').length;
    $('#selectedCount').textContent=count+' of '+total+' selected';
    $('#allSelected').hidden=!total;
    $('#allSelected').textContent=count===total?'Clear selection':'Select all';
    status.textContent='';
  }
  $('#shopSelection').onchange=updateSelection;
  $('#allSelected').onclick=()=>{
    const all=$$('#shopSelection input');
    const select=all.some(input=>!input.checked);
    all.forEach(input=>input.checked=select);
    updateSelection();
  };
  $('#shopSelection').onclick=async event=>{
    const button=event.target.closest('[data-copy-item]');
    if(!button) return;
    const row=itemByID.get(button.dataset.copyItem);
    const term=row.search_term||row.name;
    try{
      await copyText(term);
      button.innerHTML=icon('check');
      button.classList.add('copied');
      showToast('Copied “'+term+'”.');
    }catch{fallbackCopy(term);}
  };
  $('#shopOnline').onclick=()=>review('shop');
  stock.onclick=()=>review('stock');
  $('#checkPantry').onclick=()=>review('match');
  reviewAction.onclick=()=>submit(reviewAction,async()=>{
    const rows=selectedRows();
    if (mode==='match') {hide();setChecked(rows,true);return;}
    await pending;
    const result=await request(url,{stock:true,ids:rows.map(i=>i.id)});
    hide();done(result.count ? 'Added '+result.count+' to pantry.' : 'Already in pantry.',result,'reload');
  },'Updating…',status);
  function fallbackCopy(content) {
    const wrap=$('#copyFallback'), text=$('textarea',wrap);
    wrap.hidden=false;
    text.value=typeof content==='string'?content:lines(selectedRows());text.focus();text.select();
  }
  $('#copySelected').onclick=()=>copyText(lines(selectedRows())).then(()=>showToast('List copied.')).catch(fallbackCopy);
  $$('[data-retailer]').forEach(link=>link.onclick=e=>{
    const selected=selectedRows();
    if(!selected.length) {e.preventDefault();showToast('Choose at least one item.','info');return;}
    copyText(lines(selected)).then(()=>showToast('List copied.')).catch(fallbackCopy);
  });
  $('#instacartDirect')?.addEventListener('click',e=>submit(e.currentTarget,async()=>{
    await pending;
    const ids=selectedRows().map(i=>i.id);
    const result=await request('/api/connectors/instacart',{ids});
    if(JSON.stringify(ids)!==JSON.stringify(selectedRows().map(i=>i.id))) return;
    $('#instacartGo').href=result.url;
    $('#instacartGo').hidden=false;
    $('#instacartDirect').hidden=true;
    $('#instacartGo').focus();
  },'Making your list…',status));
  if(new URLSearchParams(location.search).has('add')) input.focus();
  render();
})();
