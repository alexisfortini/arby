// The native shell and web app ship independently. Never refresh a cook or a
// draft on resume. Only the dedicated About screen can apply an update.
(() => {
  'use strict';
  const current = document.currentScript.dataset.version.replace(/^v/,'');
  const status = document.getElementById('versionStatus');
  const check = document.getElementById('checkUpdate');
  const apply = document.getElementById('applyUpdate');
  const label = document.querySelector('[data-update-label]');
  const native = navigator.userAgent.match(/ArbyNative\/(\d+\.\d+\.\d+)\.(\d+)/);
  let pending = false, checkedAt = 0, leftAt = 0;

  function isNewer(version) {
    if (!/^\d+\.\d+\.\d+$/.test(version)) throw new Error('Invalid version');
    const parts = current.split('.').map(Number);
    for (const [i,value] of version.split('.').entries()) {
      if (Number(value) !== parts[i]) return Number(value) > parts[i];
    }
    return false;
  }
  async function refresh(manual = false) {
    if (pending || (!manual && Date.now() - checkedAt < 60000)) return;
    pending = true;
    checkedAt = Date.now();
    if (status) {
      status.textContent = 'Checking for updates…';
      check.disabled = true;
    }
    const controller = new AbortController();
    const timeout = setTimeout(()=>controller.abort(), 8000);
    try {
      const response = await fetch('/health',{cache:'no-store',signal:controller.signal});
      if (!response.ok) throw new Error('Version unavailable');
      const {version} = await response.json();
      const ready = isNewer(version);
      if (label) {
        label.textContent = ready ? 'Update available' : 'About';
        label.closest('a').classList.toggle('update-ready',ready);
      }
      if (status) {
        status.textContent = ready ? 'Arby '+version+' is available.' : 'You’re up to date.';
        check.hidden = ready;
        apply.hidden = !ready;
      }
    } catch {
      if (status) {
        status.textContent = 'Couldn’t check. Try again when you’re online.';
        check.hidden = false;
        apply.hidden = true;
      }
    } finally {
      clearTimeout(timeout);
      if (check) check.disabled = false;
      pending = false;
    }
  }

  if (status) {
    if (native || window.webkit?.messageHandlers?.rbPhone) {
      document.getElementById('versionChannel').textContent = native
        ? 'iPhone build '+native[1]+' ('+native[2]+')' : 'Arby for iPhone';
      document.getElementById('versionHint').hidden = false;
      document.getElementById('addHome').hidden = true;
    }
    check.onclick = () => refresh(true);
    apply.onclick = () => location.reload();
    refresh();
  }
  document.addEventListener('visibilitychange',()=>{
    if (document.hidden) leftAt = Date.now();
    else if (leftAt && Date.now() - leftAt >= 30000) refresh();
  });
  document.querySelector('[data-open="accountSheet"].avatar')?.addEventListener('click',()=>refresh());
})();
