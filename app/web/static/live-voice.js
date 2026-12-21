/* Hands-free, turn-based voice. Recognition is off during playback.
   Voice sends chat messages only. Applying a draft requires a separate tap. */
'use strict';
window.ArbyVoice = ({ask, cancel, engine, allowSend}) => {
  const $ = id => document.getElementById(id);
  const dialog = $('voiceSheet');
  const room = $('voiceRoom');
  const control = $('voiceToggle');
  const heard = $('voiceHeard'), reply = $('voiceReply');
  const Speech = window.SpeechRecognition || window.webkitSpeechRecognition;
  const synth = window.speechSynthesis;
  const language = navigator.language || 'en-US';
  const fallback = 'Voice chat needs speech recognition and playback. You can still dictate with your keyboard.';
  let generation = 0, mic = null, utterance = null, timeout;

  function setPhase(phase, message, label) {
    room.dataset.phase = phase;
    $('voiceStatus').textContent = message;
    control.textContent = label;
    $('voiceHelp').hidden = !['ready','paused'].includes(phase);
    $('voiceEnd').textContent = ['ready','paused'].includes(phase) ? 'Back to chat' : 'End voice chat';
  }
  function reset() {
    // Invalidate queued recognizer, timer and playback callbacks first.
    generation++;
    clearTimeout(timeout);
    if (mic) {
      const last = mic;
      mic = null;
      try { last.abort(); } catch {}
    }
    if (utterance) {
      utterance = null;
      synth.cancel();
    }
  }
  const active = stamp => generation === stamp && dialog.open && !document.hidden;
  function pause(message = 'Paused. Your chat is here when you’re ready.') {
    reset();
    setPhase('paused', message, 'Resume listening');
  }
  function stop() {
    if (room.dataset.phase === 'waiting') cancel();
    pause('Voice chat ended.');
  }
  function speak(text) {
    reset();
    const stamp = generation;
    // Skip Markdown formatting and spoken URLs. Keep the full reply in chat.
    const words = text.replace(/\[([^\]]+)\]\([^)]+\)/g,'$1').replace(/https?:\/\/\S+/g,'')
      .replace(/[*\x60#_>|]/g,'').trim();
    const line = words.length > 460 ? words.slice(0,440).replace(/\s+\S*$/, '')+'… The rest is in chat.' : words;
    const voice = utterance = new SpeechSynthesisUtterance(line || 'Check the draft in chat.');
    voice.lang = language;
    setPhase('speaking', 'Arby is speaking', 'Interrupt');
    voice.onend = () => {
      if (!active(stamp)) return;
      utterance = null;
      clearTimeout(timeout);
      timeout = setTimeout(() => { if (active(stamp)) listen(); }, 300);
    };
    voice.onerror = () => { if (active(stamp)) pause('Couldn’t play this response. You can read it in chat.'); };
    timeout = setTimeout(() => {
      if (active(stamp)) pause('Playback paused. You can read the full answer in chat.');
    }, 65000);
    try { synth.speak(voice); }
    catch { pause('This device couldn’t play the reply.'); }
  }
  async function send(text) {
    reset();
    if (/^(?:(?:hey )?arby[, ]+)?(?:stop listening|stop voice chat|end voice chat|goodbye)[!.? ]*$/i.test(text)) {
      dialog.close();
      return;
    }
    if (/^pause( voice chat)?[!.? ]*$/i.test(text)) { pause(); return; }
    const stamp = generation;
    setPhase('waiting', 'Thinking…', 'Stop waiting');
    reply.hidden = true;
    try {
      const answer = await ask(text);
      if (!active(stamp)) return;
      const actions = answer.proposal?.actions || [];
      const example = actions.slice(0,3).map(a => a.payload.meal_data?.name || a.payload.recipe?.name || a.summary);
      const names = example.filter(name => name && !answer.content.includes(name));
      const extra = actions.length > 3 ? ' and '+(actions.length-3)+' more' : '';
      const summary = [answer.content, names.length ? names.join(', ')+extra+'.' : ''].join(' ').trim();
      reply.textContent = summary; reply.hidden = false;
      speak(summary);
    } catch (error) {
      if (active(stamp)) pause(error.message || 'Your voice request couldn’t finish. Please try again.');
    }
  }
  function listen() {
    reset();
    const stamp = generation;
    if (!active(stamp)) return;
    let finalText = '';
    setPhase('starting','Connecting the microphone…','Pause');
    try {
      const recognition = mic = new Speech();
      recognition.lang = language;
      recognition.interimResults = true;
      recognition.continuous = false;
      recognition.onstart = () => {
        if (!active(stamp)) return;
        setPhase('listening','Listening…','Pause');
      };
      recognition.onresult = event => {
        if (!active(stamp)) return;
        const lines = Array.from(event.results);
        const words = lines.map(row => row[0].transcript).join(' ').trim();
        finalText = lines.filter(r => r.isFinal).map(row => row[0].transcript).join(' ').trim();
        heard.textContent = words; heard.hidden = !words;
        if (finalText && lines.every(r => r.isFinal)) {
          try { recognition.stop(); } catch {}
        }
      };
      recognition.onerror = event => {
        if (!active(stamp)) return;
        const reason = {
          'not-allowed':'Microphone access is off. You can use keyboard dictation in the message box.',
          'service-not-allowed':'Speech access is off. Try your keyboard microphone.',
          'audio-capture':'Couldn’t hear the microphone. Check that another app isn’t using it.',
          'no-speech':'I didn’t hear anything. Tap resume when you’re ready.',
          'network':'The speech service is offline. Check the connection or type in chat.'
        };
        pause(reason[event.error] || 'Voice chat paused. Try again or use keyboard dictation.');
      };
      recognition.onend = () => {
        if (!active(stamp)) return;
        mic = null;
        if (finalText) send(finalText);
        else pause('I didn’t catch that. Tap resume to try again.');
      };
      timeout = setTimeout(() => {
        if (active(stamp)) pause('Listening paused. Tap resume when you’re ready.');
      }, 60000);
      recognition.start();
    } catch { pause('Check microphone access or use keyboard dictation in chat.'); }
  }
  $('voiceChat').onclick = () => {
    if (!allowSend()) return;
    if (document.querySelector('#chatComposer [data-dictate][aria-pressed=true]')) {
      showToast('Stop dictation first. Your text will stay in the message box.', 'info');
      return;
    }
    const supported = !!(Speech && synth && window.SpeechSynthesisUtterance && window.isSecureContext);
    control.hidden = !supported;
    $('voiceEngine').textContent = supported ? engine() : '';
    heard.hidden = reply.hidden = true;
    setPhase('ready', supported ? 'Start when you’re ready.' : fallback, 'Start listening');
    $('voiceHelp').hidden = !supported;
    RB.show('voiceSheet');
  };
  control.onclick = () => {
    const phase = room.dataset.phase;
    if (phase === 'waiting') stop();
    else if (phase === 'listening' || phase === 'starting') pause();
    else listen();
  };
  dialog.addEventListener('close', stop);
  document.addEventListener('visibilitychange', () => {
    if (document.hidden && dialog.open) stop();
  });
  window.addEventListener('pagehide', () => { if (dialog.open) stop(); });
};
