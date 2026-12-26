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
  assert.ok(await q('.chef-produce').isVisible());
  assert.equal(await q('main .saved-option, .ask-library').count(), 0);
  assert.equal(await q('main img').count(), 0);
  // Search works without any conversations, and never includes the query in a URL.
  await page.keyboard.press('Control+k');
  await q('#historySearch:focus').waitFor();
  const [query]=await Promise.all([
    page.waitForRequest(r=>new URL(r.url()).pathname==='/api/kitchen/search'),
    q('#historySearch').fill('Weeknight noodles')
  ]);
  assert.equal(query.method(),'POST');
  assert.equal(new URL(query.url()).search,'');
  const recipeHit=q('#kitchenResults a[data-kind=Recipe]').first();
  await recipeHit.waitFor();
  assert.equal(await recipeHit.locator('strong mark').textContent(),'Weeknight noodles');
  assert.equal(await recipeHit.getAttribute('href'),'/library/view/'+saved[0].id);
  await page.keyboard.press('ArrowDown');
  assert.equal(await recipeHit.evaluate(node=>document.activeElement===node),true);
  await page.keyboard.press('ArrowUp');
  await q('#historySearch:focus').waitFor();
  await page.keyboard.press('Escape');
  assert.ok(await q('#historySheet').isVisible());
  assert.equal(await q('#historySearch').inputValue(),'');
  await page.keyboard.press('Escape');
  await q('#historySheet').waitFor({state:'hidden'});
  await shot('ask-home');
  const picks=q('#quickPicks > *:visible');
  const prompt=q('#quickPicks [data-prompt]').first();
  assert.equal(await q('#shuffleActions, #quickActions [data-lucide=shuffle]').count(),0);
  const field=q('#chatInput');
  let sends=0;
  page.on('request',r=>{if(r.method()==='POST' && r.url().endsWith('/messages'))sends++});
  let previous=await picks.allTextContents();
  assert.ok(previous.length>=2);
  assert.equal(await q('#quickPicks > :not([data-prompt])').count(),0);
  // Only a deliberate new chat should replace these suggestions.
  for(let i=0;i<6;i++){
    await q('#askHistory').click();
    await q('#historySheet').getByRole('link',{name:'New',exact:true}).click();
    await q('#historySheet').waitFor({state:'hidden'});
    await q('#quickActions').waitFor();
    const current=await picks.allTextContents();
    assert.ok(current.length>=2 && current.every(label=>!previous.includes(label)));
    assert.equal(new Set(current).size,current.length);
    assert.equal(await field.inputValue(),'');
    previous=current;
  }
  const firstPrompt=await prompt.getAttribute('data-prompt');
  await prompt.click();
  assert.equal(await field.inputValue(),firstPrompt);
  assert.ok(await q('#sendChat').isVisible());
  assert.equal(await q('#voiceChat').isVisible(),false);
  const draft='I already have two lemons.';
  await field.fill(draft);
  assert.ok(await q('#quickActions').isVisible());
  assert.deepEqual(await picks.allTextContents(),previous);
  assert.equal(await field.inputValue(),draft);
  await prompt.click();
  const alternate=picks.nth(1);
  const combined=await alternate.getAttribute('data-prompt')+'\n'+draft;
  await alternate.click();
  assert.equal(await field.inputValue(),combined);
  assert.equal(sends,0);
  previous=await picks.allTextContents();
  await page.reload();
  await q('#quickActions').waitFor();
  const refreshed=await picks.allTextContents();
  assert.deepEqual(refreshed,previous);
  assert.equal(await field.inputValue(),combined);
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
  assert.equal(await q('.thread-head h2, article[aria-label="Assistant response"] img[alt="Arby"]').count(), 0);
  assert.equal(await q('#askHistory').isVisible(), false);
  assert.equal(await q('.ios-navbar [aria-label="New chat"]').count(),0);
  await q('#threadHistory').click();
  const selectedChat=q('#conversationList [aria-current=page]');
  await selectedChat.waitFor();
  assert.ok((await q('#historySheet').boundingBox()).x<=1);
  const pin=q('#conversationList .history-row button').first();
  await pin.click();
  await q('#conversationList .pinned').waitFor();
  assert.equal(await q('#conversationList h3').first().textContent(),'Pinned');
  const title=await selectedChat.textContent();
  const sidebar=q('#historySheet');
  const newChat=sidebar.getByRole('link',{name:'New',exact:true});
  const historySearch=sidebar.getByRole('searchbox',{name:'Search',exact:true});
  const plan=sidebar.getByRole('link',{name:'Plan',exact:true});
  assert.ok((await newChat.boundingBox()).y < (await historySearch.boundingBox()).y);
  assert.ok((await historySearch.boundingBox()).y < (await plan.boundingBox()).y);
  assert.equal(await historySearch.evaluate(node=>document.activeElement===node),false);
  await historySearch.fill('Missing chat title 763');
  assert.equal(await plan.isVisible(),false);
  await q('#searchStatus').filter({hasText:'No results'}).waitFor();
  await q('#historySearch').fill(title.slice(0,6).toUpperCase());
  await q('#kitchenResults a[data-kind=Chat]').filter({hasText:title}).waitFor();
  await q('#historySearch').fill('noodles');
  await recipeHit.waitFor();
  assert.equal(await q('#kitchenResults h3').filter({hasText:'Recipes'}).count(),1);
  await shot('kitchen-search');
  await q('#clearSearch').click();
  await selectedChat.waitFor();
  await q('#cancelSearch').click();
  assert.equal(await plan.isVisible(),true);
  await q('#historySheet [data-close]').click();
  await q('#threadHistory').click();
  await q('#conversationList .pinned').waitFor();
  assert.equal(await q('#historySearch').inputValue(),'');
  await shot('pinned-history');
  await pin.click();
  await q('#conversationList .pinned').waitFor({state:'detached'});
  await q('#historySheet [data-close]').click();
  const sendsBeforeFollowUp = sends;
  await button('Suggest new ideas').click();
  assert.match(await field.inputValue(), /^Suggest new ideas outside my saved recipes/);
  assert.equal(sends, sendsBeforeFollowUp);
  await field.fill('');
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
  const recipePage=page.url();
  await q('.ios-navbar .avatar').click();
  await q('#accountSheet [data-open=historySheet]').click();
  await q('#historySheet #conversationList a').first().waitFor();
  await q('#historySheet [data-close]').click();
  assert.equal(page.url(),recipePage);

  // A completed turn should inform the next chat without exposing raw messages.
  await visit('/chat?new=1');
  await q('#chatWorkspace[data-ready=true]').waitFor();
  assert.equal(await q('#chatModel').inputValue(),'builtin');
  const ideas=[];
  for (const fruit of ['strawberry','mango']) {
    const drawing=await q('.chef-produce use').getAttribute('href');
    await field.fill('Make me a '+fruit+' smoothie');
    await button('Send message').click();
    await q('.chat-message[data-role=assistant]').waitFor();
    await q('#threadHistory').click();
    await q('#conversationList [aria-current=page]').waitFor();
    const [response]=await Promise.all([
      page.waitForResponse(r=>new URL(r.url()).pathname==='/api/quick-suggestions'),
      newChat.click()
    ]);
    await sidebar.waitFor({state:'hidden'});
    assert.ok(await q('#chatComposer #engineLabel').isVisible());
    const ranked=await response.json();
    assert.equal(ranked.labels[0],'Smoothie');
    assert.ok(ranked.personal_count>=1);
    assert.doesNotMatch(JSON.stringify(ranked),/Make me a (strawberry|mango) smoothie/i);
    await q('#quickActions').waitFor();
    assert.equal(await q('.chat-message').count(),0);
    assert.notEqual(await q('.chef-produce use').getAttribute('href'),drawing);
    ideas.push(...await picks.allTextContents());
  }
  // An idea that was just visible may be skipped for one rotation.
  assert.ok(ideas.includes('Smoothie'),JSON.stringify(ideas));
  // Check suggestion and reply button rendering without spending provider credits.
  await page.addInitScript(()=>{
    const fetchRequest=window.fetch;
    window.fetch=async(url,options)=>{
      const response=await fetchRequest(url,options);
      if (!response.ok) return response;
      if (String(url)==='/api/quick-suggestions') {
        const preferences=await response.json();
        preferences.ideas=['Prep pesto grain bowls','Make ginger lemonade','Plan crispy chickpea wraps'];
        return Response.json(preferences);
      }
      if (String(url)==='/api/conversations/new/messages') {
        const chat=await response.json();
        chat.messages.at(-1).buttons=[{label:'Search recipes',search:'Weeknight'}];
        return Response.json(chat);
      }
      return response;
    };
  });
  await visit('/chat?new=1');
  const uniqueIdea=q('#quickPicks').getByRole('button',{name:'Make ginger lemonade',exact:true});
  await uniqueIdea.waitFor();
  const previousSends=sends;
  await uniqueIdea.click();
  assert.match(await field.inputValue(),/Make ginger lemonade/);
  assert.equal(sends,previousSends);

  await field.fill('What can I make tonight?');
  await button('Send message').click();
  const search=button('Search recipes');
  await search.waitFor();
  await nav(()=>search.click());
  assert.equal(await q('#recipeSearch').inputValue(),'Weeknight');
  assert.equal(await q('.library-recipe:visible').count(),1);
  assert.equal(new URL(page.url()).search,'');

  // A row's More button must offer the same actions as a swipe. Rename
  // without leaving Recipes, cancel a deletion, then delete the open chat.
  await q('.ios-navbar .avatar').click();
  await q('#accountSheet [data-open=historySheet]').click();
  const firstChat=q('#conversationList .history-row a').first();
  const chatURL=await firstChat.getAttribute('href');
  const rowActions=q('#conversationList .row-actions').filter({has:q('a[href="'+chatURL+'"]')});
  const more=rowActions.locator('.history-more');
  const renamed='Quick supper options';
  await more.press('Enter');
  await shot('chat-history-actions');
  page.once('dialog',d=>d.accept(renamed));
  await rowActions.getByRole('button',{name:/Rename/}).click();
  await rowActions.getByRole('link',{name:renamed}).waitFor();
  assert.equal(new URL(page.url()).pathname,'/library');
  await more.click();
  page.once('dialog',d=>d.dismiss());
  await rowActions.getByRole('button',{name:/Delete/}).click();
  await nav(()=>rowActions.getByRole('link',{name:renamed}).click());
  await q('#chatWorkspace[data-ready=true]').waitFor();
  await field.fill('Draft only for this chat');
  await q('#threadHistory').click();
  await more.click();
  page.once('dialog',d=>d.accept());
  await nav(()=>rowActions.getByRole('button',{name:/Delete/}).click());
  await q('#chatWorkspace[data-ready=true]').waitFor();
  assert.equal(await field.inputValue(),'');
  assert.equal(await q('.chat-message').count(),0);
  await q('#askHistory').click();
  await q('#conversationList .history-row a').first().waitFor();
  assert.equal(await rowActions.count(),0);
  await q('#historySheet [data-close]').click();

  // Follow search results across screens and inside a page with active filters.
  const jump=async(text,kind,selector)=>{
    await page.keyboard.press('Control+k');
    await q('#historySearch').fill(text);
    const hit=q('#kitchenResults a[data-kind='+kind+']').first();
    const href=await hit.getAttribute('href');
    await hit.click();
    await page.waitForURL(url=>url.pathname+url.search+url.hash===href);
    await q(selector+'[data-search-hit]:focus').waitFor();
  };
  await jump('Weeknight noodles','Chat','.chat-message');
  await page.reload();
  await q('.chat-message[data-search-hit]:focus').waitFor();
  await post('/api/kitchen/pantry',{text:'Arugula\nChervil'});
  await jump('Arugula','Pantry','.pantry-row');
  await q('#findPantry').click();
  await q('#pantrySearch').fill('Arugula');
  await jump('Chervil','Pantry','.pantry-row');
  await post('/api/kitchen/shop',{items:['Orzo','Thyme']});
  await jump('Orzo','Shop','.shop-row');
  await jump('Thyme','Shop','.shop-row');
  const date=await page.evaluate(()=>localDateISO());
  const meal=await post('/api/kitchen/entry',{date,name:'Ginger dumplings'});
  await jump('Ginger dumplings','Plan','.plan-row');
  await post('/api/plan/cook/toggle_meal',{date,meal_type:meal.key,completed:true});
  await jump('Ginger dumplings','History','[data-history-entry]');
  await jump('Kitchen ideas','Idea','.panel');
  await jump('Food preferences','Settings','.panel');
});
