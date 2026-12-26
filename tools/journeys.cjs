// End-to-end journeys use only a throwaway test account and built-in recipes.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const { chromium, webkit } = require('playwright')
const baseURL = process.env.RB_TEST_URL || 'http://127.0.0.1:5017'
const folder = 'state/.qa'
fs.mkdirSync(folder,{recursive:true})
;(async()=>{
  const errors = []
  const engine = process.env.RB_BROWSER || 'chrome'
  const browser = engine==='webkit' ? await webkit.launch() : await chromium.launch({channel:engine})
  const context = await browser.newContext({baseURL,serviceWorkers:process.env.RB_SLOW==='1'?'block':'allow',timezoneId:'America/Los_Angeles',isMobile:true,hasTouch:true, viewport:{width:390,height:844}})
  const page = await context.newPage()
  const q = s=>page.locator(s)
  const shot = async name=>{await page.waitForTimeout(260);await page.screenshot({path:folder+'/flow-'+name+'.png',animations:'disabled'})}
  const button = text=>page.getByRole('button',{name:text,exact:true}).last()
  const visit = async url=>{await page.goto(url); await page.waitForLoadState('domcontentloaded')}
  page.setDefaultTimeout(15000)
  if (process.env.RB_TRACE) {
    page.on('response',r=>{
      const path=new URL(r.url()).pathname.replace(/[0-9a-f-]{26,}/ig,'[id]')
      if(!path.startsWith('/static/') || path.endsWith('chat.js'))console.log('Response',r.status(),path)
    })
    page.on('domcontentloaded',()=>console.log('DOM ready',new URL(page.url()).pathname))
    page.on('requestfailed',r=>console.log('Connection issue',new URL(r.url()).pathname.slice(0,16),r.failure()?.errorText))
  }
  page.on('pageerror',e=>{errors.push(e.message);console.error(e.message)})
  page.on('response',async response=>{if(response.status()>=400){const problem=[response.url(),response.status()];errors.push(problem);console.error(problem, (await response.text().catch(()=>'' )).slice(0,300))}})
  try{
    assert.equal(baseURL,'http://127.0.0.1:5017')
    const token = require('node:crypto').randomBytes
    await visit('/register')
    await q('#email').fill('journey-'+token(6).toString('hex')+'@example.test')
    await q('#password').fill(token(18).toString('hex'))
    await Promise.all([page.waitForURL(baseURL+'/'),button('Create account').click()])
    let resume
    if(process.env.RB_SLOW==='1'){
      const ready=new Promise(resolve=>{resume=resolve})
      await page.route('**/static/chat.js*',async route=>{await ready;await route.continue()})
      await page.goto('/welcome',{waitUntil:'commit'})
    } else await visit('/')
    if (process.env.RB_TRACE) console.log('Tap drink')
    await q('#chatInput').fill('Suggest a refreshing drink for one.')
    await button('Send message').click()
    if(resume){
      assert.equal(await q('#chatWorkspace').getAttribute('data-ready'),null)
      resume()
    }
    await q('.proposal-actions .primary').waitFor()
    assert.ok(await q('article[aria-label="Assistant response"] .message-copy').last().isVisible())
    assert.equal(await q('article[aria-label="Assistant response"] img[alt="Arby"]').count(),0)
    const vote = async (label, expected) => {
      const control = button(label)
      const box = await control.boundingBox()
      assert.ok(box.width>=44 && box.height>=44 && box.x+box.width<=390)
      const saved = page.waitForResponse(r=>r.url().endsWith('/rating') && r.status()===200)
      await control.click()
      await saved
      await q('.message-rating[aria-disabled=false]').first().waitFor()
      assert.equal(await control.getAttribute('aria-pressed'),String(expected))
    }
    await vote('Helpful',true)
    await page.reload()
    await q('.message-rating[aria-pressed=true]').waitFor()
    assert.equal(await button('Helpful').getAttribute('aria-pressed'),'true')
    await vote('Not helpful',true)
    assert.equal(await button('Helpful').getAttribute('aria-pressed'),'false')
    await vote('Not helpful',false)
    await shot('drink')
    await q('.proposal-row summary').first().click()
    await q('.proposal-row input[name=time]').fill('15:25')
    await q('.proposal-row input[name=label]').fill('Afternoon')
    await q('.proposal-row summary').first().click()
    await button('Add to plan').click()
    await q('.proposal-receipt .proposal-more summary').click()
    await button('Undo').waitFor()
    await shot('saved')
    const meals=async()=>page.evaluate(async()=> (await window.RB.request('/api/calendar/meal?date='+window.localDateISO()+'&meal_type='+document.querySelector('.proposal a[href*="/plan/cook"]').href.split('key=')[1])))
    assert.equal((await meals()).time,'15:25')
    assert.equal((await meals()).label,'Afternoon')
    await button('Undo').click()
    await q('.receipt-status').filter({hasText:'Undone'}).waitFor()
    const opened=await page.evaluate(()=>performance.timeOrigin)
    await q('.ios-navbar button[data-open=historySheet]:visible').click()
    await q('#historySheet').getByRole('link',{name:'New',exact:true}).click()
    await q('#heroQuote').waitFor()
    assert.equal(await page.evaluate(()=>performance.timeOrigin),opened)
    if (process.env.RB_TRACE) console.log('Tap plan')
    await q('#chatInput').fill('Plan three dinners starting today.')
    await button('Send message').click()
    await q('.proposal-actions .primary').waitFor()
    assert.equal(await q('.proposal-row').count(),3)
    await button('Edit choices').click()
    await q('.proposal-row input[type=checkbox]').first().uncheck()
    await button('Add to plan').click()
    await q('.proposal-receipt .proposal-more summary').click()
    await button('Undo').waitFor()
    await shot('plan')
    await visit('/chat?new=1')
    await q('#chatInput').fill('Fresh mint tea\nIngredients:\n5 mint leaves\n1 cup water\nSteps:\nBoil water.\nPour over mint.')
    await button('Send message').click()
    await button('Save recipe').click()
    await button('Undo').waitFor()
    await shot('recipe')
    console.log('Account onboarding, drink, edit, apply, undo, selected days, recipe capture OK')
    assert.deepEqual(errors,[])
  } catch(e) {
    await shot('failure')
    console.error(e.message, (await q('body').innerText()).slice(0,700))
    process.exitCode=1
  } finally {
    await page.evaluate(()=>fetch('/logout',{method:'POST'})).catch(()=>{})
    await browser.close()
  }
})().catch(e=>{console.error(e);process.exitCode=1})
