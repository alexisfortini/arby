/* Active timers stay independently editable, including while another timer rings. */
(() => {
  'use strict';
  const { $, timer, hide, show } = RB;
  const form=$('#timerForm'), stack=$('#runningTimer'), add=$('#addTimer'), tray=$('#timerTray');
  const cards=new Map();
  const phoneLabels = {
    idle:'Optional background alert. Your iPhone settings control delivery.',
    waiting:'Checking notifications…',
    set:'Alert requested for this timer.',
    denied:'Notifications are off. Keep Arby visible or enable alerts in iPhone Settings.',
    failed:'Couldn’t set this alert. Keep Arby visible or try again.'
  };
  function text(node,value) {
    if (node.textContent!==value) node.textContent=value;
  }
  function create(item) {
    const card=$('#timerCard').content.firstElementChild.cloneNode(true);
    const chip=document.createElement('button');
    chip.type='button';
    chip.append(document.createElement('span'),document.createElement('b'));
    tray?.append(chip);
    const label=$('[data-timer-name]',card), editor=$('[name=rename]',card);
    const pause=$('[data-timer-pause]',card), extend=$('[data-timer-extend]',card);
    const cancel=$('[data-timer-stop]',card), alert=$('[data-timer-alert]',card);
    const name=$('span',label), output=$('output',card), phone=$('.timer-phone',card);
    const notice=$('p',phone);
    label.onclick=()=>{
      editor.value=item.name;
      editor.parentElement.hidden=false;
      editor.focus();
      editor.select();
    };
    editor.onblur=()=>{
      editor.parentElement.hidden=true;
      timer.rename(item,editor.value);
    };
    editor.onkeydown=event=>{
      if(event.key!=='Escape' && event.key!=='Enter') return;
      event.preventDefault();
      if(event.key==='Escape') editor.value=item.name;
      label.focus();
    };
    pause.onclick=()=>timer.toggle(item);
    extend.onclick=()=>timer.extend(item);
    cancel.onclick=()=>{
      timer.cancel(item);
      ($('[data-timer-name]',stack)||$('#timerSheet [data-close]')).focus({preventScroll:true});
    };
    alert.onclick=()=>timer.setAlert(item,item.alert!=='set');
    stack.append(card);
    chip.onclick=()=>{
      show('timerSheet');
      card.scrollIntoView({block:'nearest'});
      label.focus({preventScroll:true});
    };
    return {card,chip,update() {
      card.classList.toggle('finished',item.finished);
      chip.classList.toggle('finished',item.finished);
      text(chip.firstChild,item.name);
      text(chip.lastChild,item.finished?'Time’s up':item.paused?'Paused':timer.time(item));
      text(name,item.name);
      label.setAttribute('aria-label','Rename '+item.name);
      text(output,item.finished?'Time’s up':timer.time(item));
      output.setAttribute('aria-label',item.name+(item.paused?' paused':''));
      pause.hidden=!!item.finished;
      text(pause,item.paused?'Resume':'Pause');
      text(cancel,item.finished?'Dismiss':'Cancel');
      for (const button of [pause,cancel,extend])
        button.setAttribute('aria-label',button.textContent+' · '+item.name);
      phone.hidden=!window.RBPhone?.timer || !!item.paused || item.finished;
      if(!phone.hidden) {
        alert.disabled=item.alert==='waiting';
        text(alert,item.alert==='set'?'Turn off iPhone alert':'Alert on this iPhone');
        text(notice,phoneLabels[item.alert]);
      }
    }};
  }
  timer.subscribe((items,first)=>{
    for(const [item,row] of cards) if(!items.includes(item)) {
      row.card.remove();
      row.chip.remove();
      cards.delete(item);
    }
    stack.hidden=!items.length;
    add.hidden=items.length<2;
    if (tray) tray.hidden=items.length<2;
    for(const item of items) {
      if(!cards.has(item)) cards.set(item,create(item));
      cards.get(item).update();
    }
    for(const control of [$('#cookClock'),$('#standaloneTimer')].filter(Boolean)) {
      const more=items.length>1?' +'+(items.length-1):'';
      const value=first?.finished?'Time’s up':first?.paused?'Paused':first?timer.time(first):'Timers';
      text($('span',control),value+more);
      control.classList.toggle('time-up',!!first?.finished);
      control.setAttribute('aria-label',first?'Kitchen timers · '+first.name+' '+value+more:'Kitchen timers');
      control.title=first?first.name:'Kitchen timers';
    }
  });
  if(location.hash==='#timers') show('timerSheet');
  add.onclick=()=>{
    form.scrollIntoView({block:'start'});
    form.elements.label.focus({preventScroll:true});
  };
  form.onsubmit=e=>{
    e.preventDefault();
    const seconds=Number(form.elements.minutes.value)*60+Number(form.elements.seconds.value);
    if(!(seconds>0)) {
      $('.status',form).textContent='Enter a time above zero.';
      form.elements.minutes.focus();
      return;
    }
    $('.status',form).textContent='';
    hide();
    const label=form.elements.label.value;
    const item=RB.startCookingTimer
      ? RB.startCookingTimer(seconds,label)
      : timer.start(seconds,{hub:true},label);
    if(item) form.reset();
  };
})();
