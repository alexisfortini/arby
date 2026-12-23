(() => {
  'use strict';
  const { $, $$, esc, icon, submit, request, store, show, hide, done, addEntry, displayPick } = window.RB;
  const book=$('#myRecipes'), form=$('#filterRecipes'), query=$('#recipeSearch'), bulk=$('#bulkTools');
  const cards=$$('.library-recipe',book), view=$('#viewLibrary'), select=$('#selectRecipes');
  const ideas=$('#libraryPage .inspire'), browse=$('#browseIdeas'), starters=$('#starterCollection');
  const quick=$('.cookbook-filters'), shortcuts=$$('[data-filter]',quick);
  const scope=document.body.dataset.account+':'+document.body.dataset.kitchen;
  const filterKey=history.state?.filterKey || 'rb-library-'+Math.random().toString(36).slice(2);
  // Make the session key available even when switching tabs before the
  // debounced filter snapshot runs. No search text goes into a URL.
  if(!history.state?.filterKey) {
    try {history.replaceState({...history.state,filterKey},'');} catch {}
  }
  let saved;
  try {saved=JSON.parse(store.get(filterKey));} catch {}
  let expanded=false, appliedSort='', rememberTimer;
  if(saved?.scope===scope) {
    query.value=saved.query;
    expanded=saved.expanded;
    if(starters) starters.open=!!saved.starters;
    for(const select of $$('select',form)) {
      const choice=saved.filters[select.name];
      if([...select.options].some(o=>o.value===choice))select.value=choice;
    }
  }
  const chatSearchKey='rb-recipe-search:'+scope;
  const fromChat=store.get(chatSearchKey);
  if(fromChat) {
    query.value=fromChat;
    store.remove(chatSearchKey);
  }
  // Keep private search text in this tab's history entry, out of server URLs.
  function remember() {
    clearTimeout(rememberTimer);
    const library={scope,expanded,starters:!!starters?.open,query:query.value,filters:Object.fromEntries(new FormData(form))};
    if(library.query || library.starters || expanded || Object.entries(library.filters).some(([k,v])=>v && !(k==='sort' && v==='recent'))) {
      store.set(filterKey,JSON.stringify(library));
    } else store.remove(filterKey);
  }
  window.addEventListener('pagehide',remember);
  window.addEventListener('pageshow',event=>{if(event.persisted)display();});
  const visible=()=>cards.filter(c=>!c.hidden);
  const fits=(data,{minutes,rating,source})=>
    (!minutes || (Number(data.minutes)>0 && Number(data.minutes)<=Number(minutes))) &&
    (!rating || Number(data.rating)>=Number(rating)) && (!source || data.pdf==='1');
  const selected=()=>cards.filter(c=>$('input',c).checked).map(c=>c.dataset.id);
  const viewKey='rb-recipes-layout';
  let list=store.get(viewKey,book.dataset.defaultView)==='list', selecting=false;
  const canEdit = document.body.dataset.role!=='viewer';
  function prepareCard(card) {
    if (!canEdit) return;
    RB.rowActions(card,[
      {label:'Edit',icon:'pen-line',run:()=>location.assign('/library/edit/'+encodeURIComponent(card.dataset.id))},
      {label:'Delete',icon:'trash-2',danger:true,run:button=>submit(button,async()=>{
        if (!confirm('Move “'+card.dataset.name+'” to Recently deleted?')) return;
        await request('/library/batch/delete',{ids:[card.dataset.id]});
        done('Moved to Recently deleted.',null,'reload');
      },'')}
    ],null,()=>!list || selecting);
  }
  cards.forEach(prepareCard);
  const count=()=>{
    const n=selected().length;
    $('#selectedRecipes').textContent=n+' selected';
    $('#selectAll').textContent=visible().length && visible().every(c=>$('input',c).checked) ? 'Deselect all' : 'Select all';
    $('#selectAll').disabled=!visible().length;
    $$('button.round',bulk).forEach(b=>b.disabled=n===0);
  };
  function display() {
    const text=query.value.trim().toLowerCase();
    const options=Object.fromEntries(new FormData(form));
    const {category,protein,sort,rating,source,minutes}=options;
    const filtering=!!(text||category||protein||rating||source||minutes);
    $('#askSearch').dataset.ask=text ? 'What could I make with '+query.value.trim()+'?' : 'Suggest a recipe for me.';
    for(const button of shortcuts) {
      const name=button.dataset.filter;
      const active=options[name]===button.value;
      button.setAttribute('aria-pressed',String(active));
      // Only offer shortcuts that narrow this cookbook.
      const matches=cards.filter(c=>fits(c.dataset,{[name]:button.value})).length;
      button.hidden=!active && (!matches || matches===cards.length);
    }
    quick.hidden=shortcuts.every(button=>button.hidden);
    const terms=text.split(/\s+/);
    for(const card of cards) {
      const data=card.dataset;
      card.hidden=!!((category && category!==data.category) || (protein && protein!==data.protein) ||
        !fits(data,options) || !terms.every(term=>data.search.toLowerCase().includes(term)));
      if(card.hidden) $('input',card).checked=false;
    }
    if(appliedSort!==sort){
      cards.sort((a,b)=>sort==='alpha'?a.dataset.name.localeCompare(b.dataset.name):
        sort==='rating'?Number(b.dataset.rating)-Number(a.dataset.rating):Number(a.dataset.order)-Number(b.dataset.order));
      const fragment=document.createDocumentFragment();
      for(const card of cards) fragment.append(card.closest('.row-actions') || card);
      book.append(fragment);
      appliedSort=sort;
    }
    clearTimeout(rememberTimer);
    rememberTimer=setTimeout(remember,250);
    $('#clearRecipeSearch').hidden=!filtering;
    const showIdeas=filtering||expanded;
    const results=(starters?.open ? $$('.food-card',ideas) : []).filter((card,i)=>{
      const data=card.dataset;
      const proteinMatch=!protein || protein===data.protein || data.tags.split(' ').includes(protein.toLowerCase()) ||
        (protein==='Vegetarian' && data.tags.split(' ').includes('vegan'));
      const show=showIdeas ? fits(data,options) && (!category||data.category===category) && proteinMatch &&
        terms.every(term=>data.search.toLowerCase().includes(term)) &&
        !(filtering && $('.save-mark.saved',card)) : i<3;
      displayPick(card,show);
      return show;
    });
    if (ideas) {
      ideas.hidden=!results.length;
      ideas.classList.toggle('many-ideas',showIdeas);
      $('#inspireTitle').textContent=filtering ? results.length+(results.length===1?' starter recipe':' starter recipes') : 'Starter recipes';
      $('[data-shuffle]',ideas).hidden=showIdeas;
      browse.hidden=filtering;
      browse.setAttribute('aria-expanded',String(expanded));
    }
    $('#noRecipes').hidden=visible().length>0||results.length>0||!filtering;
    if($('#bookIntro')) $('#bookIntro').hidden=filtering||!!cards.length;
    select.hidden=!visible().length && !selecting;
    $('#libraryCount').hidden=!filtering&&!cards.length;
    const onlyIdeas=filtering && !visible().length && results.length>0;
    $('#libraryPage').classList.toggle('ideas-only',onlyIdeas);
    $('#libraryCount h2').textContent=onlyIdeas ? $('#inspireTitle').textContent : visible().length+' saved';
    count();
  }
  starters?.addEventListener('toggle',display);
  const browseLabel=browse?.innerHTML;
  if(browse && expanded)browse.innerHTML='Show fewer ideas '+icon('chevron-up');
  if(browse)browse.onclick=()=>{
    expanded=!expanded;
    display();
    browse.innerHTML=expanded?'Show fewer ideas '+icon('chevron-up'):browseLabel;
    if(!expanded)$('#inspireTitle').scrollIntoView({block:'center'});
  };
  document.addEventListener('rb-bookmarked',event=>{
    const {card,id}=event.detail;
    if(!card || cards.some(c=>c.dataset.id===id))return;
    const copy=card.cloneNode(true);
    copy.dataset.id=id;copy.dataset.rating='0';copy.dataset.order=String(-cards.length);
    copy.classList.add('library-recipe');
    copy.hidden=false;
    const link=$('.photo-link',copy);
    link.href='/library/view/'+encodeURIComponent(id);
    const words=document.createElement('div');
    words.append($('h3',copy),$('.recipe-meta',copy));
    link.append(words);
    $('.save-mark',copy).remove();
    const title=esc(card.dataset.name);
    copy.insertAdjacentHTML('beforeend',`<button class="round save-mark" type="button" aria-label="Plan ${title}" title="Add to plan" data-plan-recipe>${icon('calendar-plus')}</button><label class="select-recipe" hidden><input type="checkbox" aria-label="Select ${title}"></label>`);
    if(selecting) {
      link.inert=true;
      $('.select-recipe',copy).hidden=false;
      $('[data-plan-recipe]',copy).hidden=true;
    }
    appliedSort='';
    if($('#exportAll'))$('#exportAll').hidden=false;
    book.prepend(copy);
    prepareCard(copy);
    cards.unshift(copy);
    setView();display();
  });
  function setView() {
    book.classList.toggle('list-mode',list);
    view.innerHTML=list?icon('layout-grid'):icon('list');
    view.setAttribute('aria-label',list?'Grid view':'List view');
    view.hidden=!cards.length;
  }
  view.onclick=()=>{list=!list;setView();store.set(viewKey,list?'list':'grid');};
  query.oninput=display;
  form.onsubmit=e=>{e.preventDefault();display();hide();};
  $('#clearRecipeSearch').onclick=$('#resetRecipeFilters').onclick=()=>{
    query.value='';
    for(const el of $$('select',form)) el.selectedIndex=0;
    history.replaceState({filterKey},'','/library');
    hide();display();remember();
  };
  for(const button of shortcuts) button.onclick=()=>{
    const choice=form.elements[button.dataset.filter];
    choice.value=choice.value===button.value?'':button.value;
    display();
  };
  book.onclick=e=>{
    const el=e.target.closest('[data-plan-recipe]');
    if(!el) return;
    const data=el.closest('article').dataset;
    addEntry({name:data.name,recipe_id:data.id});
  };
  if(select) select.onclick=()=>{
    selecting=!selecting;
    select.textContent=selecting?'Cancel':'Select';
    bulk.hidden=!selecting;
    for(const card of cards){
      $('input',card).checked=false;
      $('a',card).inert=selecting;
      $('.select-recipe',card).hidden=!selecting;
      $('[data-plan-recipe]',card).hidden=selecting;
    }
    count();
  };
  book.onchange=count;
  function exportBook(ids) {
    if(!ids.length)return;
    const exportForm=$('#exportBookForm');
    exportForm.reset();
    exportForm.elements.ids.value=ids.join(',');
    $('#exportCount').textContent='Save '+ids.length+(ids.length===1?' recipe':' recipes')+' in one portable file.';
    show('exportCookbook');
  }
  $('#exportAll')?.addEventListener('click',()=>exportBook(cards.map(card=>card.dataset.id)));
  $('#exportSelected').onclick=()=>exportBook(selected());
  $('#selectAll').onclick=()=>{
    const all=visible().every(c=>$('input',c).checked);
    for(const c of visible()) $('input',c).checked=!all;
    count();
  };
  $('#deleteRecipes').onclick=e=>submit(e.currentTarget,async()=>{
    const ids=selected();
    if(!confirm('Move '+ids.length+' selected recipes to Recently deleted? Only the latest 100 deletions are kept.')) return;
    await request('/library/batch/delete',{ids});done('Recipes removed.',null,'reload');
  },'');
  $('#batchForm').onsubmit=e=>{
    e.preventDefault();
    const updates=Object.fromEntries([...new FormData(e.currentTarget)].filter(([,v])=>!!v));
    submit(e.submitter,async()=>{
      await request('/library/batch/edit',{ids:selected(),updates});done('Recipes updated.',null,'reload');
    },'Updating…',$('.status',e.currentTarget));
  };
  const sync=$('#syncLibrary');
  if(sync) {
    let syncing=false, timer;
    async function poll() {
      clearTimeout(timer);
      try {
        const state=await request('/library/sync/status');
        const finished=syncing && !state.is_syncing;
        syncing=state.is_syncing;
        $('#syncProgress').hidden=!syncing;
        $('#syncProgress').value=state.percent;
        sync.textContent=syncing?'Stop sync':'Sync PDFs';
        $('#syncStatus').textContent=state.message==='Idle'?'':state.message;
        if (syncing) timer=setTimeout(poll,1600);
        else if(finished) done(state.message,null,'reload');
      } catch(e) {$('#syncStatus').textContent=e.message;}
    }
    sync.onclick=()=>submit(sync,async()=>{
      await request(syncing?'/library/sync/cancel':'/library/sync',{});
      timer=setTimeout(poll,350);
    },'Working…',$('#syncStatus'));
    $('#libraryMenu').addEventListener('toggle',()=>{ if($('#libraryMenu').open) poll(); });
  }
  const catalog=$('#catalogSearch'), catalogStatus=$('#catalogStatus');
  const source=$('#catalogSource');
  const changeSource=()=>{
    $('#catalogHits').replaceChildren();
    catalogStatus.textContent='';
    for (const label of $$('[data-source-note]')) label.hidden=label.dataset.sourceNote!==source.value;
    $('button',catalog).setAttribute('aria-label',source.value==='spoonacular'?'Search Spoonacular':'Search TheMealDB');
  };
  if(source){source.onchange=changeSource;changeSource();}
  $('#openCatalog')?.addEventListener('click',()=>{
    catalog.elements.query.value=query.value;
    show('onlineSearch');catalog.elements.query.focus();
  });
  catalog?.addEventListener('submit',e=>{
    e.preventDefault();
    const hits=$('#catalogHits');
    submit(e.submitter,async()=>{
      const provider=source.value;
      hits.replaceChildren();
      catalogStatus.textContent=provider==='spoonacular'?'Searching Spoonacular…':'Searching TheMealDB…';
      const {recipes}=await request('/api/connectors/recipes',{query:catalog.elements.query.value,provider});
      if(provider!==source.value)return;
      catalogStatus.textContent=recipes.length ? '' : 'No results. Try a different dish or paste your own recipe.';
      for(const r of recipes) {
        const el=document.createElement('article');
        el.className='catalog-card';
        if(r.link_only){
          const link=document.createElement('a');
          link.href=r.source_url;
          link.className='menu-item';
          link.target='_blank';
          link.rel='noopener noreferrer';
          link.innerHTML=icon('book-open')+'<span>'+esc(r.name)+'<small>'+esc(r.attribution)+'</small></span>'+icon('external-link');
          hits.append(link);
          continue;
        }
        el.innerHTML=`<button type="button">${r.image_url?'<img referrerpolicy="no-referrer" width="72" height="72" loading="lazy" alt="" src="'+esc(r.image_url)+'">':icon('book-open')}<span>${esc(r.name)}<small>${r.ingredients.length} ingredients · ${esc(r.category)}</small></span>${icon('arrow-right')}</button>
          <a class="inline-link" href="${esc(r.source_url)}" target="_blank" rel="noreferrer">View on TheMealDB ${icon('external-link')}</a>`;
        $('button',el).onclick=()=>{
          if(store.set('arby-recipe-import:'+document.body.dataset.account+':'+document.body.dataset.kitchen,JSON.stringify(r))) location.assign('/library/add?import=1');
          else catalogStatus.textContent='Enable browser storage to open a draft.';
        };
        hits.append(el);
      }
    },'',catalogStatus);
  });
  const removeBrokenPhoto=img=>img.closest('.cover')?.remove();
  book.addEventListener('error',e=>{if(e.target.tagName==='IMG') removeBrokenPhoto(e.target);},true);
  for(const img of $$('img',book)) if(img.complete && !img.naturalWidth) removeBrokenPhoto(img);
  setView();display();remember();
})();
