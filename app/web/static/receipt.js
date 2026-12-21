/* Read pasted receipts before the chat draft or a network request can capture them. */
(() => {
  'use strict';
  const { $, show, hide, request, ensureKitchen, done, submit } = RB;
  const dialog = $('#receiptSheet'), form = $('#receiptForm'), source = $('#receiptSource');
  const lines = $('#receiptLines'), destination = $('#receiptDestination'), status = $('.status', form);
  const field = $('#pantryList') || $('#shoppingInput') || $('#chatInput');
  const money = /(?:\s+|[$€£])[-+]?(?:[$€£]\s*)?\d{1,5}[.,]\d\d(?:\s?(?:[ftnbxp]{1,2}|usd|cad|eur|gbp))?\s*[-*]?\s*$/i;
  const metadata = /^(?:sub\s*total|totals?|amount|discount|change|tips?|balance|coupons?|loyalty|member|delivery fee|service fee|tax|sales tax|visa|amex|master\s*card|discover|payment|cash(?:ier)?|debit|credit|refund|card|transaction|terminal|receipt|order|auth|savings?|you saved|rewards?|points?|thank you|change due|cash back|phone|store|tender|paid|date|time|address|returns?|register|items? sold|scan|manager|location|www|https?|qr code|shipping|bag fee|taxable|grand total|customer|invoice)\b/i;
  const sensitive = /@[\w.]|[•*xX]{3,}\s*\d|(?:\d[\s()-]*){8,}|https?:|(?:^|\W)(?:visa|master\s*card|cashier|auth code|pay[pP]al|payment|subtotal|transaction|amex|tax|ebt|amount due|acct|loyalty|total|balance due|card ending|apple pay|member id)\b/i;
  const split = raw => raw.split(/\r?\n/).map(s=>s.trim().replace(/[ \t]+/g,' ')).filter(Boolean);
  function looksLikeReceipt(raw) {
    if (!raw || raw.length>60000 || !raw.includes('\n')) return false;
    if (/^\s*(?:[\[{]|(?:ingredients|directions|method|instructions|steps)\s*(?::|$))/im.test(raw)) return false;
    const rows=split(raw);
    const prices=rows.filter(row=>money.test(row)).length;
    return prices>=2 || (prices===1 && rows.some(row=>metadata.test(row))) ||
      rows.some(row=>/^(?:sub\s*total|receipt|order\s*#)\b/i.test(row)) && rows.some(row=>sensitive.test(row));
  }
  function suggestions(raw) {
    const rows=split(raw);
    const priced=rows.some(row=>money.test(row));
    const result=[];
    for(const line of rows) {
      if(priced && !money.test(line)) continue;
      let item=line.replace(money,'').replace(/^[#*•-]+\s*/, '')
        .replace(/^(?:(?:sku|upc|plu)\s*[:#]?\s*)?\d{4,14}\s+/i,'')
        .replace(/^\s*(?:qty:?\s*)?(\d{1,3})\s*[x×]\s*/i,'$1 ')
        .replace(/\s+(?:[x×]\s*)?(\d{1,2})\s*@.*$/i,' ×$1')
        .replace(/\s+@.*$/,'').trim();
      const multi=item.match(/^(.+?)\s+×(\d+)$/);
      if(multi) item=multi[2]+' '+multi[1];
      if (!item || !/\p{L}/u.test(item) || item.length>200 || metadata.test(item) ||
          sensitive.test(item) || /^\s*[-$+\d.]+\s*(?:lb|kg|each|ea|oz|g)$/i.test(item)) continue;
      if (item===item.toUpperCase()) item=item.toLowerCase().replace(/^\p{L}/u,letter=>letter.toUpperCase());
      result.push(item);
    }
    return result;
  }
  function label() { $('#receiptAdd').textContent=destination.value==='shop'?'Add to shopping':'Add to pantry'; }
  function step(ready) {
    $('#receiptPreview').hidden=lines.disabled=!ready;
    $('#receiptPaste').hidden=ready;
    status.textContent='';
    $('#receiptSheetTitle').textContent=ready?'Review receipt':'Read a receipt';
    $('.sheet-content', dialog).scrollTop=0;
  }
  function read() {
    if(!source.value.trim()) {status.textContent='Paste the receipt text first.';source.focus();return;}
    const items=suggestions(source.value);
    lines.value=items.join('\n');
    $('#receiptHelp').textContent=items.length ?
      'Check the names and amounts. Remove any personal details before adding these items.' :
      'I couldn’t separate the items. Type what you remember or check the original text.';
    step(true);
  }
  function open(raw='') {
    source.value=raw;
    destination.value=field.id==='shoppingInput'?'shop':'pantry';
    label();step(false);
    if(raw)read();
    show(dialog.id);
    if(!raw && field.id==='pantryList')source.focus();
  }
  document.addEventListener('rb-printed',event=>{
    if(event.target.dataset.readPrint==='receipt') open(event.detail);
  });
  $('#pasteReceipt')?.addEventListener('click',()=>open());
  $('#receiptRead').onclick=read;
  $('#receiptOriginal').onclick=()=>{step(false);source.focus();};
  destination.onchange=label;
  dialog.addEventListener('close',()=>{source.value=lines.value='';});
  field.addEventListener('paste',event=>{
    const raw=event.clipboardData?.getData('text/plain');
    if (!looksLikeReceipt(raw)) return;
    event.preventDefault();
    open(raw);
  });
  field.form.addEventListener('submit',event=>{
    if (!looksLikeReceipt(field.value)) return;
    event.preventDefault();event.stopImmediatePropagation();
    open(field.value);field.value='';field.dispatchEvent(new Event('input',{bubbles:true}));
  },true);
  form.onsubmit=event=>{
    event.preventDefault();
    if(lines.disabled){read();return;}
    submit($('#receiptAdd'),async()=>{
      const items=split(lines.value);
      if(!items.length)throw Error('Enter at least one item.');
      if(items.some(line=>sensitive.test(line)))throw Error('Remove payment, contact or receipt details before adding your items.');
      const pantry=destination.value==='pantry';
      await ensureKitchen();
      const result=await request('/api/kitchen/'+(pantry?'pantry':'shop'),pantry?{lines:items}:{items});
      hide();
      done('Added '+result.count+(result.count===1?' item.':' items.'),result,pantry?'/pantry':'/plan/grocery');
    },'Adding…',status);
  };
})();
