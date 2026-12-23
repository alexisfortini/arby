(() => {
  const decode = value => Uint8Array.from(atob(value.replace(/-/g,'+').replace(/_/g,'/')),c=>c.charCodeAt(0));
  const encode = value => btoa(String.fromCharCode(...new Uint8Array(value))).replace(/\+/g,'-').replace(/\//g,'_').replace(/=+$/,'');
  const status = document.getElementById('passkeyStatus');
  async function send(url,data) { const response = await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)}); const result = await response.json(); if(!response.ok) throw new Error(result.message || 'Passkey request failed.'); return result; }
  const loginButton = document.getElementById('loginPasskey');
  const loginForm = document.getElementById('email')?.form;
  let pending, verifying = false;

  function cancel() {
    pending?.controller?.abort();
    pending = null;
  }

  async function run(mode,button,autofill=false) {
    const register=mode==='register';
    if(verifying || (autofill && pending)) return;
    if(!window.PublicKeyCredential || !window.isSecureContext || !navigator.credentials) {
      if(!autofill) status.textContent='Passkeys need a supported browser and HTTPS. Open the cloud app in Safari, Chrome, or Edge.';
      return;
    }
    // A tap can take over an unspent autofill challenge, even while loading.
    // Keep the options in JSON form so each request gets fresh byte arrays.
    const reuse = pending?.autofill && Date.now() - pending.started < 240000 && pending.options;
    cancel();
    const attempt = {autofill, started:Date.now(), controller:window.AbortController && new AbortController()};
    pending = attempt;
    try {
      if(autofill) {
        if(!attempt.controller || !await PublicKeyCredential.isConditionalMediationAvailable?.() || pending !== attempt) return;
      } else {
        button.disabled=true;
        status.textContent=register?'Follow your device’s prompts to create a passkey.':'Choose your Arby passkey.';
      }
      attempt.options = reuse || send('/api/passkeys/'+mode+'/options',register?{password:document.getElementById('passkeyPassword').value}:{autofill});
      const {autofillId,...options} = await attempt.options;
      if(pending !== attempt) return;
      if(register) document.getElementById('passkeyPassword').value='';
      options.challenge=decode(options.challenge);
      if(options.user) options.user.id=decode(options.user.id);
      for(const list of ['excludeCredentials','allowCredentials']) {
        if(options[list]) options[list]=options[list].map(item=>({...item,id:decode(item.id)}));
      }
      const request={publicKey:options, signal:attempt.controller?.signal};
      if(autofill) request.mediation='conditional';
      const credential=await navigator.credentials[register?'create':'get'](request);
      if(!credential || pending !== attempt) return;
      verifying=true;
      button.disabled=true;
      if(autofill) status.textContent='Signing in…';
      const response={clientDataJSON:encode(credential.response.clientDataJSON)};
      if(register) { response.attestationObject=encode(credential.response.attestationObject); response.transports=credential.response.getTransports?.() || []; }
      else { response.authenticatorData=encode(credential.response.authenticatorData); response.signature=encode(credential.response.signature); if(credential.response.userHandle) response.userHandle=encode(credential.response.userHandle); }
      const result=await send('/api/passkeys/'+mode+'/verify',{autofillId,credential:{id:credential.id,rawId:encode(credential.rawId),type:credential.type,response,clientExtensionResults:credential.getClientExtensionResults()},name:register?document.getElementById('passkeyName').value:undefined,remember:mode==='login' && !!document.getElementById('remember')?.checked,next:document.querySelector('input[name="next"]')?.value});
      location.assign(register?'/settings/security':result.url);
    } catch(error) {
      if(pending === attempt && (!autofill || verifying)) {
        status.textContent=error.name==='NotAllowedError'?'Passkey request cancelled or timed out. You can try again.':error.message;
      }
    } finally {
      if(pending === attempt) {
        pending=null;
        verifying=false;
        button.disabled=false;
      }
    }
  }
  for (const mode of ['login','recover']) {
    document.getElementById(mode+'Passkey')?.addEventListener('click',event=>run(mode,event.currentTarget));
  }
  const register = document.getElementById('registerPasskey');
  register?.form?.addEventListener('submit',event=>{
    event.preventDefault();
    run('register',register);
  });
  if(loginButton && loginForm) {
    loginForm.addEventListener('submit',event=>{
      if(verifying) event.preventDefault();
      else cancel();
    });
    window.addEventListener('pagehide',cancel);
    window.addEventListener('pageshow',event=>{
      if(!event.persisted) return;
      verifying=false;
      loginButton.disabled=false;
      status.textContent='';
      run('login',loginButton,true);
    });
    run('login',loginButton,true);
  }
})();
