/* Cooking audio is opt-in. The transcript is used only for local step and
   timer commands. Pause the mic while speaking to avoid hearing the recipe. */
(() => {
  'use strict';
  const { $, show, hide, store } = RB;
  const awake=$('#stayAwake');
  const key='arby-cook-keep-awake';
  let screen, wanted=false, pending=false, automatic=false;
  RB.cookWake={
    start() {
      if (!navigator.wakeLock || store.get(key)==='off') return;
      automatic=true;
      wanted=true;
      acquire();
    },
    finish() {
      wanted=false;
      release();
    }
  };
  function displayWakeLock() {
    const on=!!screen && !screen.released;
    awake.setAttribute('aria-pressed',String(on));
    $('span',awake).textContent=on?'Awake':'Stay awake';
  }
  async function acquire() {
    if(pending || !wanted || document.hidden || screen && !screen.released) return;
    pending=true;
    try {
      const lock=await navigator.wakeLock.request('screen');
      if(!wanted || document.hidden) {await lock.release();return;}
      screen=lock;
      lock.addEventListener('release',()=>{
        if(screen!==lock) return;
        screen=null;
        displayWakeLock();
        if(!document.hidden && wanted) {
          wanted=false;
          if (!automatic) showToast('Your device released the screen. Tap Stay awake to try again.','info');
        }
      },{once:true});
    } catch {
      wanted=false;
      if (!automatic) showToast('Use your display settings to keep this screen awake.','info');
    } finally {
      pending=false;
      displayWakeLock();
    }
  }
  function release() {
    const lock=screen;
    screen=null;
    lock?.release().catch(()=>{});
    displayWakeLock();
  }
  awake.onclick=()=>{
    automatic=false;
    wanted=!wanted;
    store.set(key,wanted?'on':'off');
    if(wanted) acquire(); else release();
  };
  document.addEventListener('visibilitychange',()=>{if(document.hidden) release();else acquire();});
  window.addEventListener('pagehide',release);
  window.addEventListener('pageshow',acquire);

  // Recognizers may return “twenty five minutes” or “25 minutes”.
  const units='zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split(' ');
  const tens='twenty thirty forty fifty sixty seventy eighty ninety'.split(' ');
  function quantity(text) {
    if(/^\d+$/.test(text)) return Number(text);
    if(text==='a'||text==='an') return 1;
    if(units.includes(text)) return units.indexOf(text);
    const [ten,one,extra]=text.split(/[ -]/);
    const single=one?units.indexOf(one):0;
    if(!tens.includes(ten)||extra||single<0||single>9) return NaN;
    return (2+tens.indexOf(ten))*10+single;
  }
  function timerDuration(text) {
    const match=text.match(/^(?:(?:start|set) (?:a )?)?(?:timer for )?([a-z\d -]+?) (hours?|minutes?|seconds?)(?: timer)?$/);
    if(!match) return 0;
    const seconds=quantity(match[1])*({h:3600,m:60,s:1}[match[2][0]]);
    return seconds>0 && seconds<=86400?seconds:0;
  }

  RB.cookingGuide=({instruction,ingredients,move,durations})=>{
    const mic=$('#listenStep'), read=$('#readStep'), status=$('#cookAudioStatus');
    const speech=window.speechSynthesis, Recognition=window.SpeechRecognition || window.webkitSpeechRecognition;
    const available=()=>speech && window.SpeechSynthesisUtterance;
    let listening=false, reading=false, active=null, speaking=null, retry, quietStarts=0;
    const help='Listening · Say “next”, “back”, “repeat” or “stop listening”.';
    function state(message='') {
      mic.setAttribute('aria-pressed',String(listening));
      $('span',mic).textContent=listening?'Stop listening':'Hands-free';
      read.setAttribute('aria-pressed',String(reading));
      $('span',read).textContent=reading?'Stop reading':'Read aloud';
      status.textContent=message || (speaking?'Reading aloud…':listening?help:reading?'New steps will play automatically.':'');
    }
    function pauseMic() {
      clearTimeout(retry);
      if(!active) return;
      const old=active;
      active=null;
      try {old.abort();} catch {}
    }
    function silence() {
      if(speaking) {speaking=null;speech.cancel();}
    }
    function stop() {
      listening=reading=false;
      pauseMic();
      silence();
      state();
    }
    function say(message) {
      if(!available()) {
        reading=false;
        state('Read aloud isn’t available in this browser. Follow the step on screen.');
        return;
      }
      pauseMic();
      silence();
      // Short utterances keep long pasted instructions from being cut off.
      const chunks=message.match(/[\s\S]{1,170}(?:\s+|$)|[\s\S]{1,170}/g)||[];
      function finish(error) {
        speaking=null;
        if(error) reading=false;
        state(error?'Audio stopped. Try Read aloud again or check your device volume.':'');
        if(listening) retry=setTimeout(listen,300);
      }
      function play() {
        if(!chunks.length || document.hidden) {finish();return;}
        try {
          const line=new SpeechSynthesisUtterance(chunks.shift());
          line.lang='en-US';
          line.onend=()=>{if(speaking===line) play();};
          line.onerror=()=>{if(speaking===line) finish(true);};
          speaking=line;
          state();
          speech.speak(line);
        } catch {finish(true);}
      }
      play();
    }
    function command(raw) {
      const text=raw.toLowerCase().replace(/[,.!?]/g,'').trim().replace(/^(?:hey )?arby /,'').replace(/ please$/,'');
      if(/^(?:next|next step|go forward|continue)$/.test(text)) return move(1);
      if(/^(?:back|go back|previous|previous step)$/.test(text)) return move(-1);
      if(/^(?:stop listening|microphone off|stop)$/.test(text)) {
        listening=false;
        pauseMic();
        state();
        return;
      }
      if(/^(?:repeat|read|read step|repeat step|say that again)$/.test(text)) return say(instruction());
      if(/^(?:read (?:the )?)?ingredients$/.test(text)) return say(ingredients());
      const options=durations();
      const [request,label]=text.split(/ (?:called|named) /,2);
      const seconds=/^start (?:the )?timer$/.test(request) && options.length===1?options[0]:timerDuration(request);
      if(seconds) {
        const item=RB.startCookingTimer(seconds,label);
        if(item && available()) {
          const time=[Math.floor(seconds/3600),Math.floor(seconds%3600/60),seconds%60]
            .map((n,i)=>n?n+' '+['hour','minute','second'][i]+(n===1?'':'s'):'').filter(Boolean);
          say('Timer started for '+time.join(' and ')+'.');
        }
        return;
      }
      state('Try “next step”, “repeat” or “set a timer for five minutes”.');
    }
    function failure() {
      listening=false;
      pauseMic();
      state('Listening stopped. Check microphone access or use Next and Back.');
    }
    function listen() {
      clearTimeout(retry);
      if(!listening || speaking || active || document.hidden || $('dialog[open]')) return;
      try {
        const micSession=new Recognition();
        active=micSession;
        micSession.continuous=true;
        micSession.interimResults=false;
        micSession.lang='en-US';
        let began=Date.now();
        micSession.onstart=()=>{if(active===micSession) state();};
        micSession.onresult=event=>{
          if(active!==micSession || speaking) return;
          for(let i=event.resultIndex;i<event.results.length;i++) {
            if(!event.results[i].isFinal) continue;
            quietStarts=0;
            began=0;
            command(event.results[i][0].transcript);
            if(active!==micSession) break;
          }
        };
        micSession.onerror=event=>{
          if(active===micSession && event.error!=='no-speech') failure();
        };
        micSession.onend=()=>{
          if(active!==micSession) return;
          active=null;
          // Some mobile engines end each phrase. Stop if recognition keeps
          // ending immediately, rather than looping on unavailable services.
          quietStarts=Date.now()-began<1500?quietStarts+1:0;
          if(quietStarts>=3) return failure();
          if(listening && !speaking) retry=setTimeout(listen,350);
        };
        micSession.start();
      } catch {failure();}
    }
    mic.onclick=()=>{
      if(listening) {listening=false;pauseMic();state();return;}
      if(!Recognition || !window.isSecureContext) {
        state('Voice commands aren’t available here. Try a supported HTTPS browser or use Next and Back.');
        return;
      }
      show('voiceSheet');
    };
    $('#startListening').onclick=()=>{
      hide();
      quietStarts=0;
      listening=true;
      state('Starting microphone…');
      listen();
    };
    read.onclick=()=>{
      reading=!reading;
      if(reading) say(instruction());
      else {silence();state();listen();}
    };
    // Pause commands during ingredients and timers. Stop entirely if another
    // task takes over the mic, if the user switches tabs or if the meal changes.
    new MutationObserver(()=>{
      const sheet=$('dialog[open]');
      if(!sheet) {listen();return;}
      if(!['ingredientsSheet','timerSheet','voiceSheet'].includes(sheet.id)) return stop();
      pauseMic();
      silence();
      state();
    }).observe(document.body,{attributes:true,subtree:true,attributeFilter:['open']});
    document.addEventListener('visibilitychange',()=>{if(document.hidden) stop();});
    document.addEventListener('arby:timers-finished',event=>{
      if(reading && !document.hidden && !$('dialog[open]')) say('Time’s up for '+event.detail.join(' and ')+'.');
    });
    window.addEventListener('pagehide',stop);
    return {
      stop,
      step() {
        if(reading) say(instruction());
        else if(speaking) {silence();state();listen();}
        else state();
      },
      last(action) {
        const message='Last step. Tap '+action+' when you’re ready.';
        if(available()) say(message); else state(message);
      }
    };
  };
})();
