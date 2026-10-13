(() => {
  const form = document.getElementById('recipeImportForm'), kind = document.getElementById('importKind'), status = document.getElementById('importStatus');
  kind.onchange = () => { document.querySelectorAll('[data-import-kind]').forEach(el => el.hidden = el.dataset.importKind !== kind.value); document.getElementById('importModelWrap').hidden = kind.value === 'link'; };
  form.onsubmit = async event => {
    event.preventDefault(); const button = form.querySelector('button[type="submit"]'); button.disabled = true; status.textContent = 'Preparing your editable draft…';
    try {
      const response = await fetch('/library/import-review', {method:'POST',headers:{Accept:'application/json'},body:new FormData(form)});
      const result = await response.json(); if (!response.ok) throw new Error(result.message || 'Import failed. Try pasted text or another photo.');
      sessionStorage.setItem('arby-recipe-import:' + document.body.dataset.account + ':' + document.body.dataset.kitchen, JSON.stringify(result));
      location.assign('/library/add?import=1');
    } catch(error) { status.textContent = error.message; button.disabled = false; }
  };
})();
