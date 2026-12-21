(() => {
  'use strict';
  const { $, $$, submit, request, store, reviewBook, openPrintReader } = window.RB;
  const form=$('#recipeImportForm'), field=$('#importKind'), model=$('#importModel');
  const status=$('#importStatus'), info=$('#importInfo'), buttons=$$('#importModes button');
  const input=$('#importText'), split=$('#splitMode'), hint=$('#localSource');
  const picker=form.elements.file, review=$('#reviewImport'), pages=$('#pagePicker');
  const from=$('#fromPage'), to=$('#toPage'), scan=$('#scanBook'), cancel=$('#cancelRead');
  const start=$('#readPages');
  const selected=new URLSearchParams(location.search).get('kind');
  const parts=$('#bookPart');
  let job=null, chapters=null, fileVersion=0;
  const usingAI=()=>!!model && !model.disabled && model.value!=='builtin';
  const notice=()=>{
    const text=field.value==='text';
    if(text) {
      split.disabled=usingAI();
      $('#insertBreak').hidden=usingAI();
    }
    info.hidden=review.hidden||(!usingAI()&&(!text||!hint.hidden));
    info.textContent=usingAI()?(text?'Your provider receives one recipe. Choose Built-in for a whole thread.':'Your provider receives this photo. Check the result before saving.'):
      split.value==='one'?'Arby will read this as one recipe.':
      split.value==='divider'?'Put --- on its own line between recipes.':
      'Arby looks for recipe headings or --- between recipes.';
  };
  function stopReader(keepFile=false){
    const old=job;
    job=null;
    old?.worker?.terminate().catch(()=>{});
    old?.task?.destroy().catch(()=>{});
    clearTimeout(old?.watch);
    pages.hidden=cancel.hidden=true;
    if(!keepFile)picker.value='';
    hint.hidden=true;
    start.disabled=false;
    review.disabled=false;
  }
  function choose(kind) {
    if(job)stopReader();
    hint.hidden=true;
    const panel=$('[data-import-kind="'+kind+'"]');
    field.value=kind;
    const enabled=kind==='photo'?!!$('#aiPhoto')?.open:!!$('input,textarea',panel);
    for(const el of $$('[data-import-kind]')) {
      el.hidden=el!==panel;
      for(const elInput of $$('input,textarea,select',el)) elInput.disabled=el.hidden;
    }
    from.disabled=to.disabled=true;
    if(form.elements.photo)form.elements.photo.disabled=kind!=='photo'||!enabled;
    for(const btn of buttons) btn.setAttribute('aria-pressed',String(btn.dataset.kind===kind));
    if(model){
      $('#importModelWrap').hidden=model.disabled=!enabled||!['text','photo'].includes(kind);
      model.options[0].disabled=kind==='photo';
      model.value=kind==='photo'?($('[data-default]',model)||model.options[1]).value:'builtin';
    }
    review.hidden=info.hidden=!enabled;
    status.textContent='';notice();
    history.replaceState(null,'','/library/import-review?kind='+kind);
  }
  buttons.forEach(b=>b.onclick=()=>choose(b.dataset.kind));
  $$('[data-use-text]').forEach(b=>b.onclick=()=>{choose('text');input.focus();});
  if(model) model.onchange=notice;
  split.onchange=()=>{hint.hidden=true;notice();};
  if(window.RBPhone && $('[data-share-tip]')) $('[data-share-tip]').hidden=false;
  $('#aiPhoto')?.addEventListener('toggle',()=>{if(field.value==='photo')choose('photo');});
  $('#insertBreak').onclick=()=>{
    const at=input.selectionStart??input.value.length;
    input.setRangeText('\n\n---\n\n',at,at,'end');
    if(split.value==='one')split.value='divider';
    input.focus();
  };
  function useText(value,message,mode='auto'){
    if(input.value.trim() && !confirm('Replace your current text with this selection?'))return false;
    choose('text');
    input.value=value;
    split.value=mode;
    hint.textContent=message;hint.hidden=false;notice();
    input.scrollIntoView({block:'center'});
    return true;
  }
  form.addEventListener('rb-printed',event=>{
    if(field.value==='photo')useText(event.detail,'Check names, fractions and temperatures. The photo stayed on this device. Only this text goes to Arby when you continue.');
  });
  choose(buttons.some(b=>b.dataset.kind===selected)?selected:'text');

  // The PDF and any scanned images remain in the browser until discarded.
  // A chapter can be selected before extracting text from a large document.
  const allPages=()=>{from.value=1;to.value=job.doc.numPages;};
  $('#allPages').onclick=allPages;
  scan.onchange=()=>$('#scanHint').hidden=!scan.checked;
  cancel.onclick=()=>{stopReader();choose('file');};
  addEventListener('pagehide',()=>{if(job){stopReader();choose('file');}});
  async function scannedPage(current,page,number) {
    function fail(){
      if(job!==current)return;
      stopReader();choose('file');
      status.textContent='The page scan stalled. Try a smaller range or a clear photo of one page.';
    }
    current.watch=setTimeout(fail,90000);
    const canvas=document.createElement('canvas');
    try{
      const original=page.getViewport({scale:1});
      const viewport=page.getViewport({scale:Math.min(3,2150/Math.max(original.width,original.height))});
      canvas.width=Math.round(viewport.width);canvas.height=Math.round(viewport.height);
      await page.render({canvas,viewport}).promise;
      if(current!==job)return '';
      if(!current.worker) {
        info.textContent='Opening the printed text reader…';
        const worker=await openPrintReader(()=>{},fail);
        if(current!==job){await worker.terminate();return '';}
        current.worker=worker;
      }
      info.textContent='Scanning page '+number+' of '+to.value+'…';
      const {data}=await current.worker.recognize(canvas);
      return data.confidence>=25?data.text.trim():'';
    } finally {
      clearTimeout(current.watch);
      canvas.width=canvas.height=1;
    }
  }
  async function pageContent(current,page,number,recognize){
    const {items}=await page.getTextContent();
    const chunks=[];
    let row='';
    for(const item of items){
      if(typeof item.str!=='string') continue;
      row+=item.str;
      if(item.hasEOL){chunks.push(row.trim());row='';}
    }
    if(row)chunks.push(row.trim());
    const text=chunks.join('\n').trim();
    // Prefer selectable text even when scan fallback is enabled, unless
    // there is only a header or page number over the image.
    return recognize && text.length<60 ? (await scannedPage(current,page,number))||text : text;
  }
  async function readPages() {
    const current=job;
    if(!current?.doc || start.disabled)return;
    if(!from.reportValidity()||!to.reportValidity())return;
    const first=Number(from.value), last=Number(to.value), recognize=scan.checked;
    status.textContent='';
    if(first>last){status.textContent='Choose the earlier page first.';from.focus();return;}
    const divide=$('#onePerPage').checked;
    if(divide && last-first+1>250){status.textContent='Choose up to 250 recipes for this review.';return;}
    for(const el of $$('input,button',pages))el.disabled=true;
    cancel.hidden=info.hidden=false;
    const texts=[],empty=[];
    let total=0;
    try {
      for(let number=first;number<=last;number++){
        if(current!==job)return;
        info.textContent='Reading page '+number+' of '+last+'…';
        const page=await current.doc.getPage(number);
        const value=await pageContent(current,page,number,recognize);
        page.cleanup();
        if(!value)empty.push(number);
        else texts.push(value);
        total+=value.length+7;
        if(total>input.maxLength){status.textContent='There’s too much text for one review. Choose a smaller page range.';return;}
      }
      if(current!==job)return;
      if(!texts.length){
        status.textContent=recognize?'No clear text found. Try a closer photo or paste the recipe text.':'No selectable text found. Turn on “Read scanned pages” or choose other pages.';
        return;
      }
      const note=empty.length?' No readable text on page'+(empty.length===1?' ':'s ')+empty.slice(0,8).join(', ')+(empty.length>8?'…':'.'):'';
      useText(texts.join(divide?'\n\n---\n\n':'\n\n'),
        'Only the text above goes to Arby when you continue.'+note+(recognize?' Check quantities and temperatures.':''),divide?'divider':'auto');
    }catch{
      if(current===job)status.textContent='Couldn’t read these pages. Try another range or paste the text.';
    }finally {
      if(current===job){
        for(const el of $$('input,button',pages))el.disabled=false;
        cancel.hidden=true;
        info.hidden=true;
      }
    }
  }
  start.onclick=readPages;
  const recipeKeys=['@type','name','ingredients','instructions','recipeIngredient','recipeInstructions',
    'recipeYield','servings','prepTime','cookTime','prep_minutes','cook_minutes','category','recipeCategory',
    'protein','source','source_url','url','tags','notes','original_text'];
  function recipesOnly(data, rows=[], depth=0){
    if(depth>20 || !data || typeof data!=='object')return rows;
    if(Array.isArray(data)){
      for(const child of data)recipesOnly(child, rows, depth+1);
    }else if(typeof data.name==='string' && (data.ingredients || data.instructions || data.recipeIngredient ||
      data.recipeInstructions || /recipe$/i.test(String(data['@type'])))){
      rows.push(Object.fromEntries(recipeKeys.filter(k=>data[k]!=null).map(k=>[k,data[k]])));
    }else{
      for(const k of ['recipes','cookbook','@graph','itemListElement','item','mainEntity','hasPart'])
        if(data[k])recipesOnly(data[k],rows,depth+1);
    }
    return rows;
  }
  function splitBook(data){
    const recipes=recipesOnly(data);
    const sections=[];
    let section=[], size=0, n=0;
    parts.replaceChildren();
    function add(){
      const begin=n+1;
      n+=section.length;
      parts.add(new Option('Recipes '+begin+'–'+n+' of '+recipes.length,String(sections.length)));
      sections.push('['+section.join(',')+']');
      section=[];size=0;
    }
    for(const recipe of recipes){
      const json=JSON.stringify(recipe);
      if(section.length && (section.length>=250 || size+json.length>1_450_000))add();
      section.push(json);
      size+=json.length+1;
    }
    if(!section.length)throw Error('Empty recipe list.');
    add();
    return sections;
  }
  picker.onchange=async()=>{
    const file=picker.files[0], version=++fileVersion;
    if(job)stopReader(true);
    chapters=null;
    $('#bookParts').hidden=true;
    status.textContent='';review.disabled=false;
    review.hidden=false;info.hidden=true;
    if(file?.name.toLowerCase().endsWith('.json')){
      if(file.size>30_000_000){picker.value='';status.textContent='Choose a recipe JSON file under 30 MB.';return;}
      review.disabled=true;
      try {
        const data=JSON.parse(await file.text());
        if(version!==fileVersion)return;
        if(data?.data?.['cookbook.json']){
          status.textContent='This looks like a complete backup. Only recipes will be read.';
          chapters=splitBook(data.data['cookbook.json']);
        }else{
          chapters=splitBook(data);
        }
        $('#bookParts').hidden=chapters.length<=1;
      }catch{
        if(version!==fileVersion)return;
        picker.value='';status.textContent='Choose valid JSON containing a recipe or cookbook.';
      }finally{
        if(version===fileVersion)review.disabled=false;
      }
      return;
    }
    if(!file || (!file.name.toLowerCase().endsWith('.pdf') && file.type!=='application/pdf')) return;
    if(file.size>50_000_000){
      picker.value='';status.textContent='Choose a PDF under 50 MB or export just the pages you want.';return;
    }
    const current={};
    job=current;
    review.hidden=true;cancel.hidden=info.hidden=false;
    info.textContent='Opening the PDF on this device…';
    try {
      const pdf=await import('/static/vendor/pdf.mjs');
      pdf.GlobalWorkerOptions.workerSrc='/static/vendor/pdf.worker.mjs';
      const data=new Uint8Array(await file.arrayBuffer());
      if(current!==job)return;
      current.task=pdf.getDocument({data,isEvalSupported:false,useWasm:false,disableFontFace:true,
        useSystemFonts:false,stopAtErrors:false,maxImageSize:16_000_000});
      current.doc=await current.task.promise;
      if(current!==job)return;
      const count=current.doc.numPages;
      $('#pdfCount').textContent=count+(count===1?' page':' pages')+' in this PDF';
      from.max=to.max=count;
      for(const el of $$('input,button',pages))el.disabled=false;
      pages.hidden=false;cancel.hidden=info.hidden=true;
      scan.checked=$('#onePerPage').checked=false;
      scan.onchange();
      allPages();
      if(count===1)await readPages();
    } catch {
      if(current===job){
        stopReader();choose('file');
        status.textContent='Couldn’t read that PDF. Try an unlocked PDF or paste the recipe.';
      }
    }
  };
  form.onsubmit=event=>{
    event.preventDefault();
    const kind=field.value;
    if(job){readPages();return;}
    if(review.hidden || review.disabled)return;
    submit(review,async()=>{
      const data=new FormData(form);
      if(usingAI())data.set('recipient',model.selectedOptions[0].dataset.recipient);
      buttons.forEach(el=>el.disabled=true);
      form.inert=true;
      try {
        let result;
        if(kind==='file' || (kind==='text' && !usingAI())) {
          const file=kind==='file'?data.get('file'):null;
          const json=file?.name.toLowerCase().endsWith('.json')||false;
          if(!json && file?.size>6_000_000)throw Error('Choose a smaller file or import one chapter at a time.');
          const raw=json?chapters?.[Number(parts.value)||0]:file?await file.text():data.get('text');
          if(!raw)throw Error('Choose a cookbook or paste a recipe first.');
          if(!file && /^https?:\/\/[^\s]+$/i.test(raw.trim()) && form.elements.url) {
            const link=new FormData();
            link.set('kind','link');link.set('url',raw.trim());
            result=await request('/library/import-review',link);
          } else {
            const book=await request('/api/recipes/import-review',{text:raw,mode:file?'auto':split.value,json});
            if(book.rows.length>1 || book.rows[0].conflict) {
              if(file&&!json && !input.value.trim())input.value=raw;
              reviewBook(book);return;
            }
            result=book.rows[0].recipe;
          }
        } else {
          if(kind==='text' && data.get('text').length>30000)throw Error('For AI, use up to 30,000 characters. Choose Built-in for longer threads.');
          result=await request('/library/import-review',data);
          if(kind==='text' && !result.original_text)result.original_text=data.get('text');
        }
        if(!store.set('arby-recipe-import:'+document.body.dataset.account+':'+document.body.dataset.kitchen,JSON.stringify(result))) throw Error('Enable browser storage or paste into a new recipe instead.');
        location.assign('/library/add?import=1');
      } finally {
        buttons.forEach(el=>el.disabled=false);
        form.inert=false;
      }
    },'Reading…',status);
  };
})();
