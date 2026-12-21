// A dedicated Cloud Run test revision only. Never run account checks against the release host.
const assert=require('node:assert/strict')
const {randomBytes}=require('node:crypto')
const {webkit,chromium}=require('playwright')
const baseURL='https://rb2-preview---arby-7om57xrfla-uc.a.run.app'
const email='rb-beta-test-'+randomBytes(10).toString('hex')+'@example.test'
const password=randomBytes(24).toString('hex')
;(async()=>{
  const engine=process.env.RB_BROWSER==='chrome'?'chrome':'webkit'
  const browser=engine==='chrome' ? await chromium.launch({channel:'chrome'}) : await webkit.launch()
  const page=await browser.newPage({baseURL,timezoneId:'America/Los_Angeles',isMobile:true,hasTouch:true,viewport:{width:390,height:844}})
  const q=selector=>page.locator(selector)
  const timed=async (label,fn)=>{
    const start=Date.now()
    await fn()
    console.log(label,Date.now()-start+'ms')
  }
  const visit=async path=>{
    const response=await page.goto(path)
    assert.equal(new URL(page.url()).origin,baseURL)
    assert.equal(response.status(),200)
    assert.match(response.headers()['x-robots-tag']||'',/noindex/)
    return response
  }
  const nav=async fn=>{await Promise.all([page.waitForEvent('load'),fn()])}
  const errors=[]
  page.on('pageerror',e=>errors.push(e.message))
  page.on('response',r=>{if(r.status()>=400)errors.push([new URL(r.url()).pathname,r.status()])})
  const user=()=>q('body').getAttribute('data-account')
  let account='', created=false, removed=false
  const signin=async()=>{
    await visit('/login')
    assert.match(await q('body').innerText(),/Use a separate Arby beta account/)
    await q('#email').fill(email)
    await q('#password').fill(password)
    await nav(()=>page.getByRole('button',{name:'Sign in',exact:true}).click())
    assert.equal(await user(),account)
  }
  try{
    const login=await visit('/login')
    assert.match(await q('body').innerText(),/Use a separate Arby beta account/)
    assert.match(await page.content(),/v2\.4\.0/)
    assert.match(login.headers()['cache-control'],/no-store/)
    const health=await (await page.request.get('/health')).json()
    assert.deepEqual(health,{status:'healthy',version:'2.4.0'})
    await timed('Home',()=>visit('/'))
    assert.equal(new URL(page.url()).pathname,'/login')
    assert.equal(await user(),'')
    assert.equal(await q('.brand img').getAttribute('alt'),'Arby')
    await visit('/register')
    assert.match(await q('body').innerText(),/Use a separate Arby beta account/)
    await q('#email').fill(email)
    await q('#password').fill(password)
    await timed('Create disposable beta account',()=>nav(()=>page.getByRole('button',{name:'Create account',exact:true}).click()))
    account=await user()
    assert.match(account,/^[0-9a-f-]{36}$/)
    created=true
    const composer=q('#chatInput')
    await q('#quickActions').waitFor()
    const picks=await q('#quickPicks').innerText()
    await q('#shuffleActions').click()
    assert.notEqual(await q('#quickPicks').innerText(),picks)
    assert.equal(await composer.inputValue(),'')
    await composer.press('Tab')
    assert.equal(await composer.inputValue(),await composer.getAttribute('placeholder'))
    assert.equal(await q('.chat-message').count(),0)
    await composer.fill('')
    await q('[data-open=chatSettings]').click()
    assert.equal(await q('#chooseChatSources').getAttribute('open'),null)
    assert.equal(await q('#toggleChatSources').isChecked(),true)
    await q('#chatSettings').getByRole('button',{name:'Done',exact:true}).click()
    await timed('Editable drink from Ask Arby',async()=>{
      await composer.fill('Suggest a refreshing drink for one.')
      await page.getByRole('button',{name:'Send message',exact:true}).click()
      await q('.proposal-actions .primary').waitFor()
      assert.equal(await q('.chat-message-label img').last().getAttribute('src'),await q('.brand img').getAttribute('src'))
      await q('.proposal-row summary').first().click()
      await q('.proposal-row input[name=time]').fill('15:25')
      await q('.proposal-row summary').first().click()
      await page.getByRole('button',{name:'Add to plan',exact:true}).click()
      const undo=page.getByRole('button',{name:'Undo',exact:true})
      await undo.click()
      await q('.proposal-title').filter({hasText:'Undone'}).waitFor()
    })
    await timed('Recommend saved PDF recipes',async()=>{
      const recipes=[
        ['Roasted carrots','Roast on the middle rack.'],
        ['Lemon potatoes','Bake the potatoes until golden.'],
        ['Ginger rice','Cover and leave the rice to steam.']
      ]
      for (const [name,instruction] of recipes) {
        await page.evaluate(recipe=>RB.request('/api/kitchen/recipe',{recipe}),{
          name,source:'pdf',category:'Main',ingredients:['1 cup vegetables'],instructions:[instruction]
        })
      }
      await visit('/')
      await composer.fill('What should I make tonight?')
      await page.getByRole('button',{name:'Send message'}).click()
      const choices=q('.saved-options .saved-option')
      await choices.first().waitFor()
      assert.equal(await choices.count(),3)
      assert.match(await choices.first().innerText(),/PDF/)
      assert.equal(await choices.locator('img').count(),0)
      await nav(()=>q('.saved-options').getByRole('link',{name:/^Ginger rice/}).click())
      assert.match(await q('main').innerText(),/Cover and leave the rice to steam./)
    })
    await nav(()=>q('.ios-tab-bar a[href="/cooking"]').click())
    assert.equal(await q('.ios-tab-bar [aria-current="page"]').innerText(),'Cooking')
    assert.match(await q('main').innerText(),/Ginger rice/)
    await nav(()=>q('.ios-tab-bar a[href="/"]').click())
    await q('[data-open="homePreferences"]').click()
    await q('#long_term_preferences').fill('Weeknight suppers under thirty minutes')
    await page.getByRole('button',{name:'Save preferences'}).click()
    await q('#homePreferences').getByText('Saved.',{exact:true}).waitFor()
    await nav(()=>q('#foodProfile a[href="/pantry"]').click())
    await q('#pantryList').fill('Olive oil, 2 eggs')
    await nav(()=>q('#addPantry button[type=submit]').click())
    assert.match(await q('#pantryRows').innerText(),/On hand/)
    await page.evaluate(()=>RB.request('/api/kitchen/entry',{date:localDateISO(),name:'Mint tea at 3 pm',quick:true}))
    await page.evaluate(()=>RB.request('/api/kitchen/shop',{items:['2 lemons','Mint']}))
    await visit('/settings?tab=models')
    assert.match(await q('#personalBalance').innerText(),/10 requests left today · 30 this month/)
    await nav(()=>q('#personalLimits button[value=pause]').click())
    assert.match(await q('#personalBalance').innerText(),/Paused/)
    await q('#personalLimits [name=daily]').fill('2')
    await q('#personalLimits [name=monthly]').fill('4')
    await nav(()=>q('#personalLimits .button.primary').click())
    assert.match(await q('#personalBalance').innerText(),/2 requests left today · 4 this month/)
    await visit('/settings/pro')
    assert.match(await q('main').innerText(),/\$4\.99/)
    await visit('/settings/compare')
    assert.deepEqual(await q('.compare-grid h2').allTextContents(),['Google','OpenAI','Anthropic','xAI'])
    assert.equal(await q('#compareButton').count(),0)
    await visit('/calendar/organize')
    await q('[data-uid]').first().waitFor()
    await q('[data-cmd=copy]').first().click()
    await q('.item-title').last().fill('Second tea')
    await nav(()=>q('#saveWeek').click())
    assert.equal(await q('[data-entry]:visible').count(),2)
    await nav(()=>page.getByRole('button',{name:'Undo',exact:true}).click())
    await timed('Read calendar',()=>visit('/calendar'))
    assert.equal(await q('[data-schedule]:visible [data-entry]').count(),1)
    assert.equal(await q('[data-clock="15:00"]').count(),1)
    await timed('Read grocery list',()=>visit('/plan/grocery'))
    assert.equal(await q('.shop-row').count(),2)
    await visit('/settings')
    await nav(()=>q('main form[action="/logout"] button').click())
    assert.equal(await user(),'')
    await timed('Password sign-in and home',signin)
    await visit('/settings?tab=models')
    assert.match(await q('#personalBalance').innerText(),/2 requests left today · 4 this month/)
    console.log('Personal AI caps, pause and persistence verified without any provider keys')
    await timed('Read saved grocery list',()=>visit('/plan/grocery'))
    assert.equal(await q('.shop-row').count(),2)
    const prefs=await page.evaluate(async()=>{const r=await RB.request('/api/kitchen/offline?days=custom');return r.items.length})
    assert.equal(prefs,2)
    console.log('Cloud registration, plan editor, membership, persistence, logout and login passed in '+engine)
  } finally {
    try{
      if(created && account){
        if(await user()!==account) await signin()
        await visit('/settings?tab=account')
        assert.equal(await user(),account)
        assert.equal((await q('main input[name=email]').inputValue()).toLowerCase(),email)
        const form=q('form[action="/settings/account/delete"]')
        await q('summary').filter({hasText:'Delete account'}).click()
        await form.locator('[name=current_password]').fill(password)
        await form.locator('[name=confirmation]').fill('DELETE')
        page.once('dialog',d=>d.accept())
        await nav(()=>form.getByRole('button',{name:'Permanently delete account'}).click())
        assert.equal(await user(),'')
        removed=true
        console.log('Removed the disposable test account')
      }
    } finally{
      if(created && !removed) console.error('Cleanup required for temporary account',email)
      await browser.close()
    }
  }
  assert.deepEqual(errors,[])
})().catch(e=>{console.error(e.stack);process.exitCode=1})
