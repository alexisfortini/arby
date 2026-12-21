/* Resume only this account's current kitchen and tab. */
(() => {
  'use strict';
  const { $, $$, store, timer } = window.RB;
  RB.startCookingTimer = (seconds, label) => timer.start(seconds, {hub:true}, label);

  const resume = $('#resumeInstant');
  function restore() {
    const { account, kitchen, role } = document.body.dataset;
    resume.hidden = true;
    if (!account || !kitchen || role === 'viewer') return;
    const key = 'rb-now:' + account + ':' + kitchen;
    try {
      const recipe = JSON.parse(store.get(key));
      if (typeof recipe?.name !== 'string' || !recipe.name.trim()) return;
      const progress = JSON.parse(store.get(key + '-progress'));
      const steps = Array.isArray(recipe.instructions) ? recipe.instructions : [];
      const checked = progress?.recipe === JSON.stringify(recipe) && Array.isArray(progress.done)
        ? new Set(progress.done) : new Set();
      const index = steps.findIndex((_, i) => !checked.has('step' + i));
      $('small', resume).textContent = 'Resume cooking' + (index >= 0 ? ' · Step ' + (index+1) + ' of ' + steps.length : '');
      $('strong', resume).textContent = recipe.name;
      resume.hidden = false;
    } catch { /* The rest of the kitchen works without session storage. */ }
  }
  restore();
  window.addEventListener('pageshow', event => { if (event.persisted) restore(); });

  const input = $('#findToCook');
  if (!input) return;
  const rows = $$('#cookSaved a').map(row => ({row, name:$('strong', row).textContent.toLocaleLowerCase()}));
  const more = $('#cookMore');
  function filter() {
    const query = input.value.trim().toLocaleLowerCase();
    let matches = 0;
    for (const {row,name} of rows) {
      const hit = name.includes(query);
      if (hit) matches++;
      row.hidden = !hit || (matches > 5 && !query && more.getAttribute('aria-expanded') !== 'true');
    }
    more.hidden = !!query;
    $('#cookSaved').hidden = !matches;
    $('#cookNoMatch').hidden = !!matches;
  }
  more.onclick = () => {
    const expanded = more.getAttribute('aria-expanded') !== 'true';
    more.setAttribute('aria-expanded', String(expanded));
    more.firstChild.textContent = expanded ? 'Show fewer ' : 'Show all ' + rows.length + ' recipes ';
    filter();
    if (expanded) rows[5].row.focus();
  };
  input.oninput = filter;
  filter();
})();
