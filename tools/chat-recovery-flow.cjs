require('./flow.cjs')('Resume replies after navigation and lost responses',async({assert,page,q,visit,button})=>{
  let sends=0;
  page.on('request',request=>{
    if(request.method()==='POST' && request.url().endsWith('/messages')) sends++;
  });
  const ready=()=>q('#chatWorkspace[data-ready=true]').waitFor();
  await visit('/');
  await ready();
  // Delay delivery to the page after the real backend accepts the request.
  // The first response disappears entirely when the user follows another tab.
  await page.evaluate(()=>{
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
  await q('#askHistory').click();
  await q('#historySheet a[href="/chat?new=1"]').click();
  await ready();
  assert.equal(await q('.chat-message').count(),0);
});
