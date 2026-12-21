/* Drafts live in this tab. A reviewed selection commits as one reversible change. */
(() => {
  'use strict';
  const { $, $$, esc, icon, request, submit, store, done } = window.RB;
  const source=$('#importSource'), review=$('#bookReview'), rows=$('#bookRows');
  const form=$('#bookForm'), search=$('#bookSearch'), save=$('#saveBook'), tag=$('#bookTag');
  const resume=$('#resumeBook'), choose=$('#chooseBook'), status=$('#bookStatus');
  const key='arby-cookbook:'+document.body.dataset.account+':'+document.body.dataset.kitchen;
  let book, saveTimer, writing=false;
  const lines=s=>s.split('\n').map(s=>s.trim()).filter(Boolean);
  const list=s=>s.split(',').map(s=>s.trim()).filter(Boolean);
  const selected=()=>book.rows.filter(row=>row.selected);
  const buttons=()=>$$('.book-row:not([hidden]) .book-select',rows);
  const label=(n,name)=>n+' '+name+(n===1?'':'s');
  function remember() {
    if(!book || writing)return;
    clearTimeout(saveTimer);
    if(!store.set(key,JSON.stringify(book))) status.textContent='Storage is full. Keep this tab open until you save.';
  }
  function counts() {
    const n=selected().length, visible=buttons();
    $('#bookCount').textContent=n+' of '+book.rows.length+' selected';
    save.textContent=n?'Save '+label(n,'recipe'):'Save recipes';
    save.disabled=!n;
    choose.hidden=!visible.length;
    $('#bookEmpty').hidden=!!visible.length;
    choose.textContent=(visible.every(el=>el.checked)?'Deselect ':'Select ')+(search.value.trim()?'matches':'all');
  }
  function restoreButton() {
    resume.hidden=!book;
    if(book)resume.textContent='Resume review · '+label(book.rows.length,'recipe');
  }
  function summary(el,row) {
    const r=row.recipe;
    const name=r.name.trim()||'Untitled recipe';
    const info=[label(r.ingredients?.length||0,'ingredient'),label(r.instructions?.length||0,'step')];
    if(r.servings) info.push('Serves '+r.servings);
    $('.book-name',el).textContent=name;
    $('.book-select',el).setAttribute('aria-label','Include '+name);
    $('.book-meta',el).textContent=info.join(' · ');
    el.classList.toggle('skip',!row.selected);
  }
  // Only construct form controls for opened drafts, even with a large cookbook.
  function buildEditor(el,row) {
    const body=$('.book-editor',el);
    if(body.childElementCount)return;
    const r=row.recipe;
    const value=key=>esc(Array.isArray(r[key])?r[key].join(key==='tags'?', ':'\n'):r[key]);
    const input=(name,title,attributes='')=>`<label>${title}<input data-edit="${name}" value="${value(name)}" ${attributes}></label>`;
    function multiline(name,title) {
      return `<label>${title}<textarea rows="4" data-edit="${name}">${value(name)}</textarea></label>`;
    }
    body.innerHTML=input('name','Name','required maxlength="200"')+
      multiline('ingredients','Ingredients · one per line')+multiline('instructions','Steps · one per line')+
      '<div class="book-times">'+input('servings','Servings','type="number" min="0.001" step="any" max="1000" inputmode="decimal" placeholder="2"')+
        input('prep_minutes','Prep (min)','type="number" min="0" max="10080" step="1" inputmode="numeric"')+
        input('cook_minutes','Cook (min)','type="number" min="0" max="10080" step="1" inputmode="numeric"')+'</div>'+
      `<details class="book-more"><summary>Notes &amp; source ${icon('chevron-down')}</summary>
        <div class="stack tight">${multiline('notes','Notes')}${input('tags','Tags')}
        ${input('source','Recipe by')}${input('source_url','Source link','type="url" autocapitalize="none" spellcheck="false"')}
        ${input('category','Category')}${input('protein','Protein or diet')}
        ${multiline('original_text','Original text')}</div>
      </details>`;
  }
  function draw() {
    source.hidden=true;
    review.hidden=false;
    status.textContent='';
    search.value='';
    tag.value=book.tag||'';
    $('#bookSearchBox').hidden=book.rows.length<6;
    rows.innerHTML=book.rows.map((row,i)=>`<div class="book-row" data-row="${i}">
      <label class="book-target check"><input type="checkbox" class="book-select" ${row.selected?'checked':''}></label>
      <details>
        <summary><span class="book-card"><strong class="book-name"></strong>
          <span class="book-meta"></span>
          ${row.conflict?`<span class="book-conflict">${esc(row.conflict)} · select to save another copy</span>`:''}
        </span>${icon('chevron-down')}</summary>
        <div class="book-editor stack tight"></div>
      </details>
    </div>`).join('');
    for(const el of $$('.book-row',rows)){
      const row=book.rows[el.dataset.row], detail=$('details',el);
      summary(el,row);
      detail.ontoggle=()=>{if(detail.open)buildEditor(el,row);};
    }
    counts();
    $('#bookHeading').focus({preventScroll:true});
    scrollTo(0,0);
  }
  function updateVisible() {
    const match=search.value.trim().toLocaleLowerCase();
    for(const el of $$('.book-row',rows)) el.hidden=!$('.book-name',el).textContent.toLocaleLowerCase().includes(match);
    counts();
  }
  search.oninput=updateVisible;
  tag.oninput=()=>{book.tag=tag.value;clearTimeout(saveTimer);saveTimer=setTimeout(remember,350);};
  rows.oninput=e=>{
    const el=e.target.closest('.book-row');
    if(!el || !book)return;
    const row=book.rows[el.dataset.row];
    if(e.target.matches('.book-select')){
      row.selected=e.target.checked;
      counts();
    } else if(e.target.dataset.edit) {
      const key=e.target.dataset.edit, value=e.target.value;
      if(['ingredients','instructions'].includes(key)) row.recipe[key]=lines(value);
      else if(key==='tags')row.recipe.tags=list(value);
      else if(!value && key!=='name') delete row.recipe[key];
      else row.recipe[key]=value;
    }
    summary(el,row);
    clearTimeout(saveTimer);saveTimer=setTimeout(remember,350);
  };
  choose.onclick=()=>{
    const visible=buttons(), check=visible.some(el=>!el.checked);
    for(const box of visible) {
      const el=box.closest('.book-row'), row=book.rows[el.dataset.row];
      box.checked=row.selected=check;
      summary(el,row);
    }
    counts();remember();
  };
  $('#backToSource').onclick=()=>{
    remember();
    review.hidden=true;source.hidden=false;
    restoreButton();resume.focus();scrollTo(0,0);
  };
  resume.onclick=()=>{if(book)draw();};
  form.onsubmit=e=>{
    e.preventDefault();
    if(writing || !selected().length)return;
    for(const el of $$('.book-row',rows)){
      if(!book.rows[el.dataset.row].selected)continue;
      const invalid=$(':invalid[data-edit]',el);
      if(invalid){
        search.value='';updateVisible();
        for(const d of $$('details',el)) d.open=true;
        invalid.focus();invalid.reportValidity();
        return;
      }
    }
    submit(save,async()=>{
      remember();
      writing=true;review.inert=true;
      try{
        const recipes=selected().map(row=>({...row.recipe,tags:[...new Set([...(row.recipe.tags||[]),...list(tag.value)])]}));
        const copies=selected().filter(row=>row.conflict && row.recipe.name===row.original_name).map(row=>row.recipe.name);
        let result=await request('/api/recipes/import-save',{batch:book.batch,recipes,copies});
        if(result.conflicts) {
          const names=result.conflicts.slice(0,3).join(', ')+(result.conflicts.length>3?'…':'');
          if(!confirm('These names now appear more than once. Save additional copies of '+names+'?'))return;
          result=await request('/api/recipes/import-save',{batch:book.batch,recipes,copies:[...copies,...result.conflicts]});
        }
        if(result.status!=='ok')throw Error('Your cookbook changed during the review. Check the names and try again.');
        book=null;store.remove(key);
        done('Saved '+label(result.count,'recipe')+'.',result,'/library');
      } finally {writing=false;review.inert=false;}
    },'Saving…',status);
  };
  addEventListener('pagehide',remember);
  addEventListener('pageshow',e=>{
    if(e.persisted && !store.get(key) && !review.hidden && !book)location.reload();
  });
  try {book=JSON.parse(store.get(key));if(book?.rows?.length)restoreButton();else book=null;}
  catch {book=null;}
  window.RB.reviewBook=data=>{
    if(book && !confirm('Start a new review? This replaces the unsaved batch in this tab.'))return;
    book={batch:data.batch,rows:data.rows.map(row=>({...row,selected:!row.conflict}))};
    draw();remember();
  };
})();
