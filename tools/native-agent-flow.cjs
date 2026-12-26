// Host simulation. Real SwiftUI geometry, photo selection and haptics still need an iPhone.
require('./flow.cjs')('Native Agent handshake, draft, chat and kitchen tools',async({assert,page,q,visit,nav})=>{
  const state = ()=>page.evaluate(()=>window.agentFrame?.state)
  const perform = (action,value='',revision)=>page.evaluate(([action,value,revision])=>{
    const {page,state}=window.agentFrame
    return window.RBAgent.perform(page,action,value,revision ?? state.revision,state.thread)
  },[action,value,revision])
  const activate=async()=>{
    await page.waitForFunction(()=>!!window.agentFrame?.state)
    assert.equal(await page.evaluate(()=>!!window.RBAgent.active),false)
    assert.equal(await q('.ios-navbar').isVisible(),true)
    assert.ok(await page.evaluate(()=>window.messages.findIndex(m=>m.action==='ready') <
      window.messages.findLastIndex(m=>m.kind==='state')))
    assert.equal(await perform('activate'),true)
    assert.equal(await q('.ios-navbar').isVisible(),false)
  }
  await require('./mock-speech.cjs')(page)
  await visit('/chat?new=1')
  await activate()
  const first=await state()
  assert.ok(first.workspace && !first.busy && !first.chatting && first.voiceAvailable)
  assert.ok(first.models.some(m=>m.id==='builtin'))
  assert.equal(await page.evaluate(()=>RBAgent.perform('wrong-page','edit','ignore',99,'')),false)
  await perform('height','119')
  assert.equal(await q('#chatComposer').isVisible(),false)
  assert.equal(await q('#chatComposer').evaluate(e=>e.offsetHeight),119)
  // Verify that speech can take over and then release the dock without a modal.
  await perform('voice')
  await q('#voiceRoom[data-phase=listening]').waitFor()
  assert.ok((await state()).webComposer)
  await q('#voiceEnd').click()
  await page.waitForFunction(()=>!window.agentFrame.state.webComposer)
  await q('#quickPicks button').first().click()
  assert.ok((await state()).text)
  assert.ok(await page.evaluate(()=>window.messages.some(m=>m.kind==='focus')))
  await perform('keyboard','show')
  assert.equal(await q('.ask-intro').isVisible(),false)
  await perform('edit','lemon and dill',2)
  await perform('edit','lemon',1)
  assert.equal(await q('#chatInput').inputValue(),'lemon and dill')
  await perform('keyboard','hide')
  await perform('preferences')
  assert.ok((await state()).modal)
  await page.evaluate(()=>RB.hide())
  await perform('quick')
  assert.ok(await q('#quickMenu').isVisible())
  await page.evaluate(()=>RB.hide())
  await perform('model','unlisted-provider')
  assert.equal((await state()).model,first.model)
  // Discovered model and effort controls must round-trip through the same
  // selection and permission handlers used in the browser. Never call a provider.
  await page.evaluate(()=>document.getElementById('chatModel').dispatchEvent(
    new CustomEvent('arby:models',{detail:[{
      id:'demo',name:'Demo',providerName:'Fixture',recipient:'demo',curated:true,effort:true
    }]})))
  await perform('model','demo')
  assert.equal((await state()).model,'demo')
  assert.ok((await state()).models.find(m=>m.id==='demo').supportsEffort)
  await perform('effort','high')
  assert.equal((await state()).effort,'high')
  await perform('model','builtin')
  await perform('edit','Add a fruit bowl tomorrow at 10 am',3)
  await page.reload()
  await activate()
  assert.match((await state()).text,/fruit bowl/)
  let sends=0
  page.on('request',r=>{if(r.method()==='POST' && r.url().endsWith('/messages')) sends++})
  await perform('send',(await state()).text)
  await q('.chat-message[data-role=assistant]').waitFor()
  await page.waitForFunction(()=>window.agentFrame.state.chatting && !window.agentFrame.state.busy)
  const thread=(await state()).thread
  assert.ok(thread)
  assert.equal((await state()).text,'')
  assert.ok(await page.evaluate(()=>window.messages.some(m=>m.state?.canStop)))
  await perform('threadMenu')
  assert.ok(await q('#chatMenu').isVisible())
  await page.evaluate(()=>{RB.hide();RB.show('historySheet')})
  assert.equal(await q('#historySheet').isVisible(),false)
  assert.ok(await page.evaluate(()=>window.messages.some(m=>m.kind==='sidebar')))
  const history=await perform('history')
  assert.equal(history[0].id,thread)
  assert.equal((await perform('pin',thread))[0].pinned,true)
  await perform('edit','keep this note',4)
  await nav(()=>perform('tool','Pantry'))
  await activate()
  assert.equal((await state()).tool,'Pantry')
  assert.equal((await state()).workspace,false)
  await nav(()=>perform('close'))
  await activate()
  assert.equal((await state()).thread,thread)
  assert.equal((await state()).text,'keep this note')
  await perform('new')
  assert.equal((await state()).thread,'')
  assert.equal((await state()).text,'')
  // Exercise Stop against a local pending request. Stale thread IDs may
  // never overwrite the new draft or invoke a provider.
  await page.evaluate(id=>RBAgent.perform(agentFrame.page,'send','stale',5,id),thread)
  assert.equal((await state()).text,'')
  await page.evaluate(()=>{
    const original=window.fetch
    window.fetch=(path,options)=>{
      if (!String(path).endsWith('/messages')) return original(path,options)
      window.waitingForStop=true
      return new Promise((_,reject)=>options.signal.addEventListener('abort',()=>
        reject(new DOMException('Stopped','AbortError')),{once:true}))
    }
  })
  await perform('send','Save my unfinished recipe',6)
  await page.waitForFunction(()=>window.waitingForStop && window.agentFrame.state.canStop)
  await perform('stop')
  await page.waitForFunction(()=>!window.agentFrame.state.busy)
  assert.equal((await state()).text,'Save my unfinished recipe')
  await perform('deactivate')
  assert.ok(await q('#chatInput').isVisible())
  assert.ok(await q('.ios-navbar').isVisible())
  assert.equal(sends,1)
}, {local:true,init:()=>{
  Object.defineProperty(navigator,'userAgent',{value:navigator.userAgent+' RBTimer/1 RBAgent/1',configurable:true})
  window.messages=[]
  const channel={postMessage(message){
    window.messages.push(message)
    if(message.kind==='state') window.agentFrame=message
  }}
  Object.defineProperty(window,'webkit',{value:{messageHandlers:{rbPhone:channel}},configurable:true})
}})
