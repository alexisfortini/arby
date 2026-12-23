require('./flow.cjs')('Resume replies and keep a deliberately fresh chat',async({assert,page,context,q,visit,button})=>{
  let sends=0;
  page.on('request',request=>{
    if(request.method()==='POST' && request.url().endsWith('/messages')) sends++;
  });
  const ready=()=>q('#chatWorkspace[data-ready=true]').waitFor();
  await visit('/');
  await ready();
  // Delay delivery to the page after the real backend accepts the request.
  // The first response disappears entirely when the user follows another tab.
  const delayDelivery=()=>page.evaluate(()=>{
    const send=window.fetch;
    window.fetch=async(path,options)=>{
      const response=await send(path,options);
      if(String(path).endsWith('/messages')) {
        window.turnAccepted=true;
        return new Promise(()=>{});
      }
      return response;
    };
  });
  await delayDelivery();
  await q('#chatInput').fill('Add a fruit bowl tomorrow at 10 am');
  await button('Send message').click();
  await page.waitForFunction(()=>window.turnAccepted);
  assert.ok(await q('#stopChat').isVisible());
  assert.equal(await q('#sendChat, #voiceChat').filter({visible:true}).count(),0);
  await visit('/library');
  await visit('/');
  await ready();
  const thread=page.url();
  assert.match(thread,/\/chat\?id=/);
  assert.equal(await q('.chat-message[data-role=assistant]').count(),1);
  assert.match(await q('#chatMessages').innerText(),/fruit bowl/i);
  assert.equal(await q('#chatInput').inputValue(),'');
  assert.ok(await q('#voiceChat').isVisible());
  assert.equal(await q('#stopChat, #sendChat').filter({visible:true}).count(),0);
  assert.equal(sends,1);

  // Every kitchen tool sits over this exact thread. Neither closing the tool
  // nor preparing an editable handoff can spend a second generation.
  const tools=await q('.ios-tab-bar').isVisible()?'.ios-tab-bar':'.desktop-nav';
  await q('#chatInput').fill('Keep my note');
  await q(tools+' a[href="/pantry"]').click();
  await q('#pantryList').waitFor();
  await q('.close-tool').click();
  await ready();
  assert.equal(page.url(),thread);
  assert.equal(await q('#chatInput').inputValue(),'Keep my note');
  await q(tools+' a[href="/plan/grocery"]').click();
  await q('#askShopping').click();
  await ready();
  assert.equal(page.url(),thread);
  assert.match(await q('#chatInput').inputValue(),/^Keep my note\n.+/);
  assert.equal(sends,1);
  await q('#chatInput').fill('');

  // A connection can also disappear after a follow-up was saved. Simulate
  // one dropped status response, then let recovery read the real reply.
  await page.evaluate(()=>{
    const send=window.fetch;
    let dropped=false;
    window.fetch=async(path,options)=>{
      const response=await send(path,options);
      if(String(path).endsWith('/messages')) throw new TypeError('Disconnected');
      if(String(path).includes('/turns/') && !dropped) {
        dropped=true;
        throw new TypeError('Disconnected');
      }
      return response;
    };
  });
  await q('#chatInput').fill('Actually move it to tomorrow at 11 am');
  await button('Send message').click();
  await q('.chat-message[data-role=assistant]').nth(1).waitFor();
  assert.equal(page.url(),thread);
  assert.equal(await q('.proposal [name=time]').last().inputValue(),'11:00');
  assert.equal(await q('#chatInput').inputValue(),'');
  assert.equal(sends,2);
  await visit('/');
  await ready();
  assert.equal(page.url(),thread);
  assert.equal(await q('.chat-message').count(),4);
  assert.equal(sends,2);
  await q('#threadHistory').click();
  await q('#historySheet a[href="/chat?new=1"]').click();
  await ready();
  assert.equal(await q('.chat-message').count(),0);
  const reopened=await context.newPage();
  try {
    // A new tab shares the signed-in browser but begins with fresh session storage.
    await reopened.goto('/');
    await reopened.locator('#chatWorkspace[data-ready=true]').waitFor();
    assert.equal(new URL(reopened.url()).pathname,'/');
    assert.equal(await reopened.locator('.chat-message').count(),0);
    await reopened.locator('#askHistory').click();
    await reopened.locator('#conversationList a').first().click();
    await reopened.locator('#chatWorkspace[data-ready=true]').waitFor();
    assert.equal(reopened.url(),thread);
    assert.equal(await reopened.locator('.chat-message').count(),4);
  } finally { await reopened.close(); }

  // Ask from a tool while the first answer is in flight. Recover that answer
  // without adding its already-sent prompt to the new question or sending twice.
  await delayDelivery();
  await q('#chatInput').fill('Plan an iced tea for Wednesday');
  await button('Send message').click();
  await page.waitForFunction(()=>window.turnAccepted);
  await q(tools+' a[href="/plan/grocery"]').click();
  const question=await q('#askShopping').getAttribute('data-ask');
  await q('#askShopping').click();
  await ready();
  assert.equal(await q('.chat-message[data-role=assistant]').count(),1);
  assert.ok(question);
  assert.equal(await q('#chatInput').inputValue(),question);
  assert.equal(sends,3);
});
