require('./flow.cjs')('Saved recipe choices in Ask Arby', async ({assert, page, q, visit, post, shot, button, nav}) => {
  const recipes = [
    {name:'Weeknight noodles', source:'pdf', prep_minutes:5, cook_minutes:15, servings:2,
      ingredients:['1 cup noodles'], instructions:['Boil the noodles.']},
    {name:'Pantry couscous', ingredients:['1 cup couscous'], instructions:['Steam the couscous.']},
    {name:'Roasted chickpeas and winter greens with a lemon dressing', ingredients:['1 cup chickpeas'], instructions:['Roast the chickpeas.']}
  ];
  const saved = [];
  for (const recipe of recipes) {
    const result = await post('/api/kitchen/recipe', {recipe});
    saved.push({...recipe, id:result.id});
  }
  await visit('/');
  await q('#chatWorkspace[data-ready=true]').waitFor();
  const withinViewport = selector => q(selector).evaluate(node => {
    const frame = node.getBoundingClientRect();
    return frame.left >= 0 && frame.right <= window.innerWidth + 1;
  });
  assert.ok(await withinViewport('#chatComposer'), 'The composer must fit within the available width');
  assert.ok(await q('#heroQuote').isVisible());
  assert.ok(await q('.chef-citrus').isVisible());
  assert.equal(await q('main .saved-option, .ask-library').count(), 0);
  assert.equal(await q('main img').count(), 0);
  await shot('ask-home');
  const picks=q('#quickPicks > *:visible');
  const prompt=q('#quickPicks [data-prompt]').first();
  const shuffle=button('Shuffle quick actions');
  const field=q('#chatInput');
  const collapse=async()=>{
    const close=q('#collapseComposer');
    if(await close.isVisible())await close.click();
    await q('#quickActions').waitFor();
  };
  let sends=0;
  page.on('request',r=>{if(r.method()==='POST' && r.url().endsWith('/messages'))sends++});
  let previous=await picks.allTextContents();
  assert.ok(previous.length>=2);
  assert.equal(await q('#quickPicks > :not([data-prompt])').count(),0);
  const firstPrompt=await prompt.getAttribute('data-prompt');
  await prompt.click();
  assert.equal(await field.inputValue(),firstPrompt);
  assert.ok(await q('#sendChat').isVisible());
  assert.equal(await q('#voiceChat').isVisible(),false);
  const draft='I already have two lemons.';
  await field.fill(draft);
  await collapse();
  for(let i=0;i<6;i++){
    await shuffle.click();
    const current=await picks.allTextContents();
    assert.ok(current.every(label=>!previous.includes(label)));
    assert.equal(await field.inputValue(),draft);
    previous=current;
  }
  await prompt.click();
  await collapse();
  await shuffle.click();
  await prompt.click();
  assert.equal(await field.inputValue(),await prompt.getAttribute('data-prompt')+'\n'+draft);
  assert.equal(sends,0);
  await collapse();
  previous=await picks.allTextContents();
  await visit('/');
  await q('#quickActions').waitFor();
  const refreshed=await picks.allTextContents();
  assert.ok(refreshed.length>=2 && refreshed.every(label=>!previous.includes(label)));
  assert.ok((await field.inputValue()).endsWith(draft));
  await q('#chatInput').fill('What can I make tonight?');
  await button('Send message').click();
  const shortlist = q('.saved-options');
  await shortlist.waitFor();
  assert.equal(await q('#quickActions').isVisible(),false);
  assert.equal(await shortlist.locator('.saved-option').count(), 3);
  assert.equal(await shortlist.locator('img').count(), 0);
  assert.match(await shortlist.innerText(), /PDF · 20 min/);
  assert.match(await shortlist.innerText(), /20 min · Serves 2/);
  assert.equal(await q('.proposal').count(), 0);
  const cookLink = shortlist.getByRole('link', {name:'Cook ' + saved[2].name, exact:true});
  assert.equal(new URL(await cookLink.getAttribute('href')).pathname, '/library/cook/' + saved[2].id);
  await shot('ask-library-choices');
  await nav(() => cookLink.click());
  await q('#cookTitle').waitFor();
  await page.waitForFunction(name => document.querySelector('#cookTitle')?.textContent.includes(name), saved[2].name);
  await page.goBack();
  await shortlist.waitFor();
  const chosen = shortlist.getByRole('link', {name:/^Weeknight noodles/});
  await chosen.focus();
  await nav(() => chosen.press('Enter'));
  assert.match(page.url(), /\/library\/view\//);
  assert.match(await q('main').innerText(), /Boil the noodles/);
});
