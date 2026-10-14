(() => {
  const decode = value => Uint8Array.from(atob(value.replace(/-/g,'+').replace(/_/g,'/')),c=>c.charCodeAt(0));
  const encode = value => btoa(String.fromCharCode(...new Uint8Array(value))).replace(/\+/g,'-').replace(/\//g,'_').replace(/=+$/,'');
  const status = document.getElementById('passkeyStatus');
  async function send(url,data) { const response = await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)}); const result = await response.json(); if(!response.ok) throw new Error(result.message || 'Passkey request failed.'); return result; }
  async function run(register,button) {
    if(!window.PublicKeyCredential || !window.isSecureContext) { status.textContent='Passkeys need a supported browser and HTTPS. Open the cloud app in Safari, Chrome, or Edge.'; return; }
    button.disabled=true;
    try {
      status.textContent=register?'Follow your device’s prompts to create a passkey.':'Choose your Arby passkey.';
      const mode=register?'register':'login';
      const options=await send('/api/passkeys/'+mode+'/options',register?{password:document.getElementById('passkeyPassword').value}:{});
      if(register) document.getElementById('passkeyPassword').value='';
      options.challenge=decode(options.challenge);
      if(options.user) options.user.id=decode(options.user.id);
      for(const item of options.excludeCredentials || options.allowCredentials || []) item.id=decode(item.id);
      const credential=await navigator.credentials[register?'create':'get']({publicKey:options});
      const response={clientDataJSON:encode(credential.response.clientDataJSON)};
      if(register) { response.attestationObject=encode(credential.response.attestationObject); response.transports=credential.response.getTransports?.() || []; }
      else { response.authenticatorData=encode(credential.response.authenticatorData); response.signature=encode(credential.response.signature); if(credential.response.userHandle) response.userHandle=encode(credential.response.userHandle); }
      const result=await send('/api/passkeys/'+mode+'/verify',{credential:{id:credential.id,rawId:encode(credential.rawId),type:credential.type,response,clientExtensionResults:credential.getClientExtensionResults()},name:register?document.getElementById('passkeyName').value:undefined,remember:!register && !!document.getElementById('remember')?.checked,next:document.querySelector('input[name="next"]')?.value});
      location.assign(register?'/settings/security':result.url);
    } catch(error) { status.textContent=error.name==='NotAllowedError'?'Passkey request cancelled or timed out. You can try again.':error.message; }
    finally { button.disabled=false; }
  }
  document.getElementById('registerPasskey')?.addEventListener('click',event=>run(true,event.currentTarget));
  document.getElementById('loginPasskey')?.addEventListener('click',event=>run(false,event.currentTarget));
})();
