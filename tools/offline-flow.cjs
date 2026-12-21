// Verify microphone UX without activating a real device and exercise the static-only worker.
require('./flow.cjs')('Speech permission, temporary drafts and offline privacy',async({assert,page,q,visit,button,context,shot})=>{
  assert.equal(await q('[data-phone]:not([hidden])').count(),0)
  await page.evaluate(async()=>{
    window.SpeechRecognition=class {
      start(){this.onstart();this.onresult({results:[[{transcript:'Add a lemonade tomorrow at noon'}]]});this.onend()}
      abort(){this.onend()} stop(){this.onend()}
    }
  })
  await button('Dictate a message').click()
  await q('#dictationPrivacy[open]').waitFor()
  await shot('speech')
  assert.equal(await q('#chatInput').inputValue(),'')
  await button('Start dictation').click()
  assert.equal(await q('#chatInput').inputValue(),'Add a lemonade tomorrow at noon')
  assert.equal(await q('.proposal').count(),0)
  await button('Send message').click()
  await button('Add to plan').click()
  await button('Undo').waitFor()
  await visit('/calendar')
  await visit('/settings?tab=data')
  await visit('/plan/grocery')
  await visit('/help#account')
  assert.equal(await q('details#account').getAttribute('open'),'')
  await page.getByRole('button',{name:'Report an issue'}).first().click()
  await shot('report')
  await page.keyboard.press('Escape')
  if(process.env.RB_BROWSER==='webkit')return
  await page.waitForFunction(()=>navigator.serviceWorker?.controller)
  const resources=await page.evaluate(async()=>{
    const entries=await Promise.all((await caches.keys()).map(async k=> (await (await caches.open(k)).keys()).map(r=>new URL(r.url).pathname)))
    return entries.flat()
  })
  assert.ok(resources.every(entry=>entry.startsWith('/static/')),JSON.stringify(resources))
  assert.ok(resources.includes('/static/offline.html'))
  assert.ok(resources.some(entry=>entry.endsWith('ios-ui.js')))
  assert.ok(resources.every(entry=>!entry.includes('/static/food/')))
  await context.setOffline(true)
  try {
    await visit('/library')
    await q('h1').filter({hasText:'offline'}).waitFor()
    await shot('offline')
    assert.doesNotMatch(await q('body').innerText(),/lemonade/i)
  }finally {await context.setOffline(false)}
  await page.reload()
  assert.ok(await q('body').getAttribute('data-account'))
},{local:true,public:false})
