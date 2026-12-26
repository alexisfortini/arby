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
  const tools='.sidebar-tools';
  await q('#chatInput').fill('Keep my note');
  await q('.ios-navbar button[data-open=historySheet]:visible').click();
  await q(tools+' a[href="/pantry"]').click();
  await q('#pantryList').waitFor();
  await q('.close-tool').click();
  await ready();
  assert.equal(page.url(),thread);
  assert.equal(await q('#chatInput').inputValue(),'Keep my note');
  await q('.ios-navbar button[data-open=historySheet]:visible').click();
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
  await q('.ios-navbar button[data-open=historySheet]:visible').click();
  await q(tools+' a[href="/plan/grocery"]').click();
  const question=await q('#askShopping').getAttribute('data-ask');
  await q('#askShopping').click();
  await ready();
  assert.equal(await q('.chat-message[data-role=assistant]').count(),1);
  assert.ok(question);
  assert.equal(await q('#chatInput').inputValue(),question);
  assert.equal(sends,3);

  // Fake an external model locally. Split a preview line across reads, then
  // deliver the full response with controls only after the preview is visible.
  await visit('/chat?new=1');
  await ready();
  await q('#chatModel').evaluate(menu=>menu.dispatchEvent(new CustomEvent('arby:models',{
    detail:[{id:'demo',name:'Test stream',providerName:'Fixture',recipient:'demo',curated:true}]
  })));
  await q('#modelPicker').click();
  await q('#modelChoices [data-model=demo]').click();
  await page.keyboard.press('Escape');
  await page.evaluate(()=>{
    const fetchOriginal=window.fetch;
    window.previewPosts=0;
    const longText='Stir slowly until thick. '.repeat(300) + [
      '', '**Ingredients**', '• 1 lemon', '• 2 tbsp butter', '', 'Steps:',
      '1) Melt the butter.', '', '2) Add the juice.', '   - Stir well.',
      '[Recipes](/library) and <i>lemon</i>'
    ].join('\n');
    window.fetch=async(path,options)=>{
      if(String(path).endsWith('/messages')) {
        const body=JSON.parse(options.body);
        window.previewPosts++;
        if(!body.preview) throw new Error('Preview was not requested');
        window.previewURL='/api/conversations/turns/'+body.request_id+'/preview';
        await new Promise(resolve=>{window.finishPreview=resolve});
        return Response.json({id:crypto.randomUUID(),messages:[
          {role:'user',content:body.message},
          {id:crypto.randomUUID(),role:'assistant',model:'demo',content:longText,
           buttons:[{label:'Search recipes',search:'Sauce'}]}
        ]});
      }
      if(path===window.previewURL) {
        const stream=new ReadableStream({start(controller) {
          for(const chunk of ['"Stir"\n" sl','owly"\n']) controller.enqueue(new TextEncoder().encode(chunk));
          window.extendPreview=()=>{
            controller.enqueue(new TextEncoder().encode(JSON.stringify(longText.slice('Stir slowly'.length))+'\n'));
            controller.close();
          };
        }});
        return new Response(stream,{headers:{'Content-Type':'application/x-ndjson'}});
      }
      return fetchOriginal(path,options);
    };
  });
  await q('#chatInput').fill('How do I thicken this sauce?');
  await button('Send message').click();
  await q('.pending-reply.receiving').waitFor();
  assert.equal(await q('.pending-reply').textContent(),'Stir slowly');
  assert.equal(await q('.pending-reply').getAttribute('aria-hidden'),'true');
  assert.equal(await q('#chatMessages').getAttribute('aria-live'),'off');
  assert.equal(await q('.reply-notice').textContent(),'Thinking…');
  assert.equal(await button('Search recipes').count(),0);
  await page.evaluate(()=>window.extendPreview());
  await page.waitForFunction(()=>document.querySelector('.pending-reply').textContent.length>2000 && scrollY>300);
  assert.equal(await q('.pending-reply .message-body > ul li').count(),2);
  assert.equal(await q('.pending-reply .message-body > ol > li').count(),2);
  assert.equal(await q('.pending-reply a,.pending-reply button').count(),0);
  assert.equal(await q('.jump-latest').isVisible(),false);
  const readingY=await page.evaluate(()=>{
    window.scrollTo({top:175,behavior:'instant'});
    return window.scrollY;
  });
  await button('Jump to latest message').waitFor();
  await page.evaluate(()=>window.finishPreview());
  await button('Search recipes').waitFor();
  assert.equal(await page.evaluate(()=>window.previewPosts),1);
  await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
  assert.equal(await page.evaluate(()=>window.scrollY),readingY,'Stay at the paragraph being read when streaming ends');
  assert.equal(await q('.chat-message.arrived').count(),0);
  assert.equal(await q('.pending-reply').count(),0);
  assert.equal(await q('.chat-message[data-role=assistant]').count(),1);
  assert.match(await q('#chatMessages').innerText(),/Stir slowly until thick/);
  assert.match(await q('.reply-notice').textContent(),/^Stir slowly until thick/);
  assert.deepEqual(await q('.message-body h3').allTextContents(),['Ingredients','Steps:']);
  assert.equal(await q('.message-body ol > li:nth-child(2) > ul li').textContent(),'Stir well.');
  assert.equal(await q('.message-body i').count(),0);
  assert.equal(await q('.message-body a').textContent(),'Recipes');
  await page.emulateMedia({reducedMotion:'reduce'});
  await button('Jump to latest message').click();
  await q('.jump-latest').waitFor({state:'hidden'});
  assert.ok(await page.evaluate(()=>document.documentElement.scrollHeight - scrollY - innerHeight <= 8));
});
