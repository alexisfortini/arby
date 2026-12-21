/* On-demand print recognition for recipes and receipts. No file name, camera
   image, provider or telemetry crosses the network. Only the user submits text. */
(() => {
  'use strict';
  const { $, $$ }=window.RB;
  const root='/static/vendor/print/';
  // A cookbook reuses one local reader across the selected pages.
  window.RB.openPrintReader=async(logger,errorHandler)=>{
    const {default:ocr}=await import(root+'reader.mjs');
    return ocr.createWorker('eng',ocr.OEM.LSTM_ONLY,{
      workerPath:root+'worker.min.js', workerBlobURL:false,
      corePath:root+'core.wasm.js', langPath:root, cacheMethod:'none',logger,errorHandler
    });
  };
  async function imageData(file) {
    if(!file.size || file.size>18_000_000) throw Error('Choose a photo under 18 MB, or crop it to just the text.');
    if(!/^image\/(jpeg|png|webp|heic|heif)$/i.test(file.type)) throw Error('Choose a JPEG, PNG or WebP photo.');
    const src=URL.createObjectURL(file);
    const image=new Image();
    image.src=src;
    try {
      try { await image.decode(); }
      catch { throw Error('This device couldn’t read that photo. Try a screenshot or JPEG.'); }
      if(!image.naturalWidth||!image.naturalHeight)throw Error('Choose a clear photo of the printed text.');
      const size=Math.max(image.naturalWidth,image.naturalHeight);
      const scale=size<1200?Math.min(2,1200/size):Math.min(1,2250/size);
      const canvas=document.createElement('canvas');
      canvas.width=Math.max(1,Math.round(image.naturalWidth*scale));
      canvas.height=Math.max(1,Math.round(image.naturalHeight*scale));
      const ctx=canvas.getContext('2d',{alpha:false});
      if(!ctx)throw Error('Try a smaller photo or paste text instead.');
      ctx.fillStyle='#fff';
      ctx.fillRect(0,0,canvas.width,canvas.height);
      ctx.drawImage(image,0,0,canvas.width,canvas.height);
      return canvas;
    } finally { URL.revokeObjectURL(src); }
  }
  for(const area of $$('[data-read-print]')){
    const input=$('input',area);
    const feedback=$('[data-scan-feedback]',area);
    const status=$('[role=status]',area), stop=$('[data-stop-scan]',area);
    let active;
    function release(job) {
      clearTimeout(job.timeout);
      job.worker?.terminate().catch(()=>{});
      job.worker=null;
      if(job.canvas)job.canvas.width=job.canvas.height=1;
      if(active===job){
        active=null;input.disabled=false;
        input.value='';
        stop.hidden=true;
        area.removeAttribute('aria-busy');
      }
    }
    function cancel() {
      if(active) release(active);
      feedback.hidden=true;
    }
    function fail(job,reason) {
      if(active!==job)return;
      status.textContent=reason;
      status.dataset.failed='true';
      release(job);
    }
    async function scan(file) {
      cancel();
      if(!file)return;
      const job={};
      active=job;
      area.setAttribute('aria-busy','true');
      input.disabled=true;
      feedback.hidden=stop.hidden=false;
      status.dataset.failed='false';
      status.textContent='Preparing the photo…';
      job.timeout=setTimeout(()=>fail(job,'That took too long. Try a smaller crop or paste the text.'),75000);
      try {
        let pixels;
        try { pixels=await imageData(file); }
        catch(error){fail(job,error.message);return;}
        if(job!==active)return;
        job.canvas=pixels;
        status.textContent='Opening the text reader…';
        const worker=await window.RB.openPrintReader(event=>{
            if(job!==active || event.status!=='recognizing text')return;
            const percent=Math.round(event.progress*10)*10;
            const message='Reading text… '+percent+'%';
            if(status.textContent!==message)status.textContent=message;
          },()=>fail(job,'Couldn’t read this photo. Try a clearer crop or paste the text.'));
        if(job!==active){await worker.terminate();return;}
        job.worker=worker;
        await worker.setParameters({tessedit_pageseg_mode:'6',user_defined_dpi:'240'});
        if(job!==active)return;
        const {data}=await worker.recognize(pixels);
        if(job!==active)return;
        const text=data.text.trim();
        if(!text || !/[a-zA-Z]{2}/.test(text) || data.confidence<25){
          fail(job,'No clear text came through. Try better light, a straight-on photo or paste the text.');return;
        }
        if(text.length>60000){fail(job,'Use a smaller crop, or scan one section at a time.');return;}
        release(job);
        feedback.hidden=true;
        area.dispatchEvent(new CustomEvent('rb-printed',{bubbles:true,detail:text}));
      } catch {
        fail(job,'This reader couldn’t start. Check your connection or paste text instead.');
      }
    }
    input.onchange=()=>scan(input.files[0]);
    stop.onclick=cancel;
    area.closest('dialog')?.addEventListener('close',cancel);
    for(const mode of $$('#importModes button,[data-use-text]'))mode.addEventListener('click',cancel);
    area.closest('form')?.addEventListener('submit',cancel);
    addEventListener('pagehide',cancel);
  }
})();
