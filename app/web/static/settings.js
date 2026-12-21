(() => {
  'use strict';
  const { $, $$, submit, request, done } = window.RB;
  const tone = $('#assistantTone');
  if (tone) {
    const samples = {
      warm: 'Try lemon pasta tonight. A little pasta water makes the sauce silky.',
      direct: 'Lemon pasta. 15 minutes. Save ½ cup of pasta water.',
      coach: 'Let’s make lemon pasta. Save a splash of pasta water first. Its starch helps the sauce cling.',
      playful: 'Lemon pasta gets my vote. A splash of pasta water is the secret handshake.',
      custom: 'Describe how you’d like your AI to reply. Built-in keeps its usual short answers.'
    };
    tone.onchange = () => { $('#styleSample').textContent = samples[tone.value]; };
    tone.onchange();
  }
  const form=$('#assistantSettings'), info=$('#modelResult');
  form?.addEventListener('submit',e=>{
    e.preventDefault();
    const data=Object.fromEntries(new FormData(form));
    submit(e.submitter, async()=>{
      const result=await request('/settings/assistant',data);
      done('Assistant preferences saved.',result,'reload');
    },'Saving…',$('.status',form));
  });
  for(const check of $$('[data-old]')) check.onchange=()=>{
    const input=check.form.elements.namedItem(check.dataset.old);
    input.value=check.checked?'***':'';
    input.readOnly=check.checked;
  };
  const custom=$('#customModel');
  if(custom) {
    const toggle=()=>{
      const visible=custom.elements.provider.value==='custom';
      $('#customEndpoint').hidden=!visible;
      for(const el of $$('#customEndpoint input')) el.disabled=!visible;
    };
    custom.elements.provider.onchange=toggle;
    toggle();
  }
  const update=result=>{
    const label=$$('[data-health]').find(el=>el.dataset.health===result.id);
    if(label) label.textContent=result.msg;
  };
  const tests=$$('[data-test]');
  const chosen=button=>({model_id:button.dataset.test,recipient:button.dataset.recipient});
  const counts=limits=>{
    if(!limits)return;
    if($('#personalBalance'))$('#personalBalance').textContent=limits.paused?'Paused. Built-in still works.':`${limits.left} ${limits.left===1?'request':'requests'} left today · ${limits.remaining_month} this month`;
    if($('#personalUsed'))$('#personalUsed').textContent=`${limits.today} today and ${limits.used} this month`;
    if($('#testAll') && limits.left<tests.length)$('#testAll').hidden=true;
  };
  for(const button of tests) button.onclick=()=>{
    if(!confirm('Send one short test to '+button.dataset.test+'? This uses one request and your provider may charge you.')) return;
    submit(button,async()=>{
      const result=await request('/api/test_model',{...chosen(button),confirmed:true});
      counts(result.limits);
      update({id:button.dataset.test,msg:result.msg});
      showToast(result.msg,result.health==='ok'?'success':'error');
    },'Testing…',info);
  };
  $('#testAll')?.addEventListener('click',event=>{
    const models=tests.map(chosen);
    if(!confirm('Send '+models.length+' paid tests? Each counts toward your personal limits.\n\n'+models.map(m=>m.model_id).join('\n'))) return;
    submit(event.currentTarget,async()=>{
      const {results,limits}=await request('/api/test_all',{confirmed:true,models});
      results.forEach(update);
      counts(limits);
      info.textContent=results.filter(r=>r.status==='ok').length+' of '+results.length+' models responded.';
    },'Testing…',info);
  });
})();
