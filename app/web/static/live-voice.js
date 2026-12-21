/* Live voice shares the chat's model, request caps, context checks and draft.
   The browser handles speech. Never submit interim words or listen to playback. */
'use strict';
window.ArbyVoice = ({ask, cancel, engine, allowSend, onExit}) => {
  const $ = id => document.getElementById(id);
  const root=$('chatWorkspace'), room=$('voiceRoom'), launch=$('voiceChat');
  const control=$('voiceToggle'), sound=$('voiceSound'), heard=$('voiceHeard');
  const Speech=window.SpeechRecognition || window.webkitSpeechRecognition;
  const synth=window.speechSynthesis;
  const playback=!!(synth && window.SpeechSynthesisUtterance);
  const language=navigator.language || 'en-US';
  const active=stamp=>stamp===generation && !room.hidden && !document.hidden;
  let generation=0, mic, utterance, watchdog, settle, muted=!playback, silences=0;
  function phase(name, status, label, icon){
    room.dataset.phase=name;
    $('voiceStatus').textContent=status;
    control.innerHTML=RB.icon(icon);
    control.append(document.createTextNode(label));
  }
  function release(){
    // Cancel first so even synchronous onend events from abort cannot re-arm.
    generation++;
    clearTimeout(watchdog);
    clearTimeout(settle);
    const old=mic;
    mic=null;
    try { old?.abort(); } catch {}
    if (utterance) {
      utterance=null;
      synth.cancel();
    }
  }
  function transcript(words){
    heard.textContent=words;
    heard.hidden=!words;
    if (words) heard.scrollTop=heard.scrollHeight;
  }
  function pause(reason='Paused'){
    release();
    phase('paused',reason,'Resume','mic');
  }
  function end(restoreFocus=false){
    if (room.hidden) return;
    release();
    transcript('');
    room.hidden=true;
    room.dataset.phase='idle';
    root.classList.remove('voicing');
    $('chatComposer').hidden=false;
    launch.setAttribute('aria-expanded','false');
    onExit();
    if (restoreFocus) {
      const target=launch.hidden ? $('sendChat') : launch;
      if (!target.hidden) target.focus({preventScroll:true});
    }
  }
  function speak(answer){
    release();
    const stamp=generation;
    if (muted) {listen();return;}
    const content=answer.content || '';
    const names=(answer.choices || []).map(row=>row.name);
    for (const action of answer.proposal?.actions || []) {
      names.push(action.payload?.meal_data?.name || action.payload?.recipe?.name || action.summary);
    }
    const extras=[...new Set(names.filter(name=>name && !content.includes(name)))].slice(0,3);
    const words=(content+' '+extras.join(', ')).replace(/\[([^\]]+)\]\([^)]+\)/g,'$1')
      .replace(/https?:\/\/\S+/g,'').replace(/[*\x60#_>|]/g,'').trim();
    let remaining=words.length>460 ? words.slice(0,440).replace(/\s+\S*$/,'')+'… The rest is in chat.' : words;
    phase('speaking','Arby is speaking','Interrupt','mic');
    // Short utterances keep longer recipes responsive to interruption. Open
    // the mic only when the last phrase finishes and the speakers drain.
    function playNext(){
      const part=remaining.length<=145 ? remaining :
        (remaining.match(/^.{1,144}[.!?,](?=\s)/s) || remaining.match(/^.{1,145}(?=\s)/s) || [remaining.slice(0,145)])[0];
      remaining=remaining.slice(part.length).trimStart();
      try {
        const voice=utterance=new SpeechSynthesisUtterance(part || 'Check the draft in chat.');
        voice.lang=language;
        voice.onend=()=>{
          if (!active(stamp) || utterance!==voice) return;
          utterance=null;
          clearTimeout(watchdog);
          if (remaining) {playNext();return;}
          settle=setTimeout(()=>{if (active(stamp)) listen();},260);
        };
        voice.onerror=()=>{if(active(stamp) && utterance===voice) pause('Playback stopped. Your reply is in chat.');};
        watchdog=setTimeout(()=>{if(active(stamp)) pause('Playback paused. Read the reply in chat.');},30000);
        synth.speak(voice);
      } catch { pause('Playback unavailable. Mute replies to keep talking.'); }
    }
    playNext();
  }
  async function send(text){
    release();
    silences=0;
    const command=text.replace(/^(?:hey )?arby[, ]+/i,'').replace(/[.!? ]+$/,'');
    if (/^(stop listening|stop voice chat|end voice chat|goodbye)$/i.test(command)) {end(true);return;}
    if (/^pause( voice chat)?$/i.test(command)){pause();return;}
    const stamp=generation;
    transcript('');
    phase('waiting','Thinking…','Stop waiting','square');
    try {
      const answer=await ask(text);
      if (active(stamp)) speak(answer);
    } catch(error){
      if (active(stamp)) pause(error.message || 'Please try again.');
    }
  }
  function listen(){
    release();
    const stamp=generation;
    if (!active(stamp)) return;
    transcript('');
    phase('starting','Connecting…','Pause','pause');
    let finalText='', started=false;
    function silence(){
      if (!active(stamp)) return;
      release();
      if (!started || ++silences>2) {pause('Paused after silence');return;}
      const ticket=generation;
      settle=setTimeout(()=>{if (active(ticket)) listen();},400);
    }
    try {
      const recognition=mic=new Speech();
      recognition.lang=language;
      recognition.interimResults=true;
      recognition.continuous=true;
      recognition.onstart=()=>{
        if (!active(stamp)) return;
        started=true;
        phase('listening','Listening…','Pause','pause');
      };
      recognition.onresult=event=>{
        if (!active(stamp)) return;
        clearTimeout(settle);
        const rows=Array.from(event.results);
        const words=rows.map(row=>row[0].transcript.trim()).join(' ').trim();
        transcript(words);
        // A brief pause mid-sentence should not cost an extra turn. Some
        // browsers end recognition themselves, others keep delivering results.
        finalText=rows.every(row=>row.isFinal) ? words : '';
        if (finalText) settle=setTimeout(()=>{if (active(stamp)) send(finalText);},800);
      };
      recognition.onerror=event=>{
        if (!active(stamp)) return;
        if (event.error==='no-speech') {silence(); return;}
        const reason={
          'not-allowed':'Microphone access is off. Allow it in browser settings or use your keyboard.',
          'service-not-allowed':'Allow speech recognition or use your keyboard.',
          'audio-capture':'Check that another app isn’t using your microphone.',
          'network':'Speech service disconnected. Try again or type in chat.'
        };
        pause(reason[event.error] || 'Voice paused. Try again or use keyboard dictation.');
      };
      recognition.onend=()=>{
        if (!active(stamp)) return;
        mic=null;
        if (finalText) send(finalText);
        else if (heard.textContent) pause('I didn’t catch the last words. Try again.');
        else silence();
      };
      watchdog=setTimeout(()=>{if(active(stamp)) pause('Microphone paused');},60000);
      recognition.start();
    } catch { pause('Check microphone access or use keyboard dictation.'); }
  }
  function soundState(){
    sound.setAttribute('aria-pressed',String(muted));
    sound.setAttribute('aria-label',muted?'Unmute replies':'Mute replies');
    sound.innerHTML=RB.icon(muted?'volume-x':'volume-2');
  }
  sound.onclick=()=>{
    muted=!muted;
    soundState();
    if (muted && room.dataset.phase==='speaking') listen();
  };
  function start(){
    if (!room.hidden || $('chatInput').readOnly || !allowSend()) return;
    if (root.querySelector('.mic[aria-pressed=true]')) {
      showToast('Finish dictation before talking to Arby.','info');
      return;
    }
    RB.hide();
    $('chatInput').blur();
    root.classList.remove('editing');
    root.classList.add('voicing');
    $('chatComposer').hidden=true;
    room.hidden=false;
    launch.setAttribute('aria-expanded','true');
    sound.hidden=!playback;
    soundState();
    silences=0;
    if (!Speech || !isSecureContext) {
      sound.hidden=true;
      $('voiceEngine').textContent='Try your keyboard microphone or open Arby in Safari or Chrome.';
      phase('unavailable','This browser can’t listen.','Type instead','pen-line');
    } else {
      $('voiceEngine').textContent=engine()+(playback?'':' · Text replies');
      listen();
    }
    control.focus({preventScroll:true});
  }
  launch.onclick=start;
  document.querySelector('[data-voice-chat]').onclick=start;
  $('voiceEnd').onclick=()=>end(true);
  control.onclick=()=>{
    switch(room.dataset.phase){
      case 'unavailable': end(); $('chatInput').focus(); break;
      case 'waiting': cancel(); pause(); break;
      case 'starting':
      case 'listening': pause(); break;
      default: silences=0; listen();
    }
  };
  // Voice never starts again by itself after navigation, sleep or opening a sheet.
  document.addEventListener('visibilitychange',()=>{if(document.hidden) end();});
  window.addEventListener('pagehide',()=>end());
  window.addEventListener('popstate',()=>end());
  document.addEventListener('keydown',event=>{
    if (event.key==='Escape' && !room.hidden) {event.preventDefault();end(true);}
  },true);
  new MutationObserver(()=>{
    if (!room.hidden && document.querySelector('dialog[open]')) end();
  }).observe(document.body,{subtree:true,attributes:true,attributeFilter:['open']});
  return {end};
};
