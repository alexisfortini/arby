require('./flow.cjs')('Cooking, voice steps, activity log and independent named timers',async({assert,page,q,button,visit,nav,shot})=>{
  await visit('/inspiration/rigatoni')
  await nav(()=>button('Cook now').click())
  await shot('cook-now')
  await q('#showIngredients').click()
  await q('#allIngredients input').first().check()
  await page.keyboard.press('Escape')
  await q('#nextStep').click()
  await page.reload()
  assert.match(await q('#stepCounter').textContent(),/2 of 3/)
  assert.match(await q('#stepAmounts').innerText(),/1\/4 tsp chili flakes/)
  assert.equal(await q('#stepTimers button').count(),2)
  assert.equal(await q('#stepTrack .current').count(),1)
  const textSize=()=>q('#currentStep').evaluate(el=>parseFloat(getComputedStyle(el).fontSize))
  const initialSize=await textSize()
  await button('Larger cooking text').click()
  assert.ok(await textSize()>initialSize)
  await shot('step-large')
  await button('Larger cooking text').click()
  assert.equal(await textSize(),initialSize)
  await shot('step-timers')
  await button('Start 30 sec timer').click()
  assert.equal(await q('#stepTimers').isVisible(),true)
  assert.match(await q('#cookClock').innerText(),/00:(30|29)/)
  const timers=()=>page.evaluate(()=>JSON.parse(sessionStorage.getItem('rb-timer:'+document.body.dataset.account+':'+document.body.dataset.kitchen))||[])
  const end=(await timers())[0].end
  await q('#cookClock').click()
  await q('#timerForm [name=label]').fill('Pasta')
  await button('Start timer').click()
  assert.equal(await q('#timerTray button:visible').count(),2)
  await shot('timer-tray')
  await q('#timerTray button').last().click()
  const cards=q('.timer-card')
  assert.equal(await cards.count(),2)
  assert.equal(await cards.last().locator('.timer-name').innerText(),'Pasta')
  await cards.last().locator('[data-timer-pause]').click()
  const left=(await timers())[1].paused
  assert.ok(left>0)
  await cards.last().locator('[data-timer-extend]').click()
  assert.equal((await timers())[1].paused,left+60000)
  await cards.last().locator('.timer-name').click()
  await cards.last().locator('[name=rename]').fill('Sauce & basil')
  await cards.last().locator('[name=rename]').press('Enter')
  await shot('two-timers')
  await page.reload()
  assert.equal(await q('#stepTimers').isVisible(),true)
  assert.equal((await timers())[1].paused,left+60000)
  assert.equal((await timers())[1].name,'Sauce & basil')
  await visit('/plan/grocery')
  await q('#kitchenTimer:visible').waitFor()
  assert.equal((await timers())[0].end,end)
  assert.match(await q('#kitchenTimer').innerText(),/\+1/)
  assert.equal(await q('#playerStep').innerText(),'Step 2 of 3')
  assert.match(await q('#playerDish').innerText(),/rigatoni/)
  assert.equal(await q('#resumeCooking').getAttribute('href'),'/plan/cook?now=1')
  await shot('shopping-timer')
  await nav(()=>q('#resumeCooking').click())
  assert.equal((await timers())[0].end,end)
  assert.match(await q('#stepCounter').textContent(),/2 of 3/)
  await q('#cookClock').click()
  assert.equal(await cards.first().locator('.timer-phone').isVisible(),false)
  await cards.first().locator('[data-timer-stop]').click()
  assert.equal((await timers())[0].name,'Sauce & basil')
  await cards.first().locator('[data-timer-pause]').click()
  assert.ok((await timers())[0].end>Date.now())
  await cards.first().locator('[data-timer-stop]').click()
  assert.deepEqual(await timers(),[])
  await q('#timerForm [name=minutes]').fill('0')
  await q('#timerForm [name=seconds]').fill('1')
  await button('Start timer').click()
  await q('#cookClock.time-up').waitFor()
  await q('#cookClock').click()
  await cards.first().locator('[data-timer-stop]').click()
  await page.keyboard.press('Escape')
  await q('#stayAwake').click()
  await q('#stayAwake[aria-pressed=true]').waitFor()
  await q('#listenStep').click()
  await q('#startListening').click()
  const command=text=>page.evaluate(text=>window.speakTestCommand(text),text)
  const waiting=()=>page.waitForFunction(()=>window.mockListening===true)
  await waiting()
  await command('set a timer for five minutes called rigatoni')
  assert.ok((await timers())[0].end-Date.now()>290000)
  assert.equal((await timers())[0].name,'rigatoni')
  await waiting()
  await command('Read ingredients')
  assert.ok((await page.evaluate(()=>window.readLines.join(' '))).includes((await q('#allIngredients span').first().innerText()).trim()))
  await waiting()
  await q('#readStep').click()
  await waiting()
  await command('next step')
  await waiting()
  assert.match(await q('#stepCounter').textContent(),/3 of 3/)
  await command('back')
  await waiting()
  assert.match(await q('#stepCounter').textContent(),/2 of 3/)
  await command('next')
  await waiting()
  await command('next')
  await waiting()
  assert.match(await page.evaluate(()=>window.readLines.at(-1)),/Last step/)
  assert.equal(await q('#nextStep').innerText(),'Log for today')
  await shot('hands-free')
  await page.evaluate(()=>window.testHidden(true))
  assert.equal(await q('#listenStep').getAttribute('aria-pressed'),'false')
  assert.equal(await q('#stayAwake').getAttribute('aria-pressed'),'false')
  await page.evaluate(()=>window.testHidden(false))
  await q('#stayAwake[aria-pressed=true]').waitFor()
  await q('#cookClock').click()
  await cards.first().locator('[data-timer-stop]').click()
  await page.keyboard.press('Escape')
  assert.equal(await q('#checkIngredients input:checked').count(),1)
  assert.equal(await q('#checkSteps input:checked').count(),2)
  await nav(()=>q('#nextStep').click())
  await q('.plan-row.complete:visible').waitFor()
  assert.equal(await q('#kitchenTimer').isVisible(),false)
  await visit('/inspiration/toast')
  await button('Add to plan').click()
  await nav(()=>q('#quickEntryForm .button.primary').click())
  await q('.plan-item:visible').filter({hasText:'Avocado'}).click()
  await nav(()=>q('#startCooking').click())
  await button('Overview').click()
  await Promise.all([page.waitForResponse(r=>r.url().includes('toggle_ingredient')),q('#checkIngredients input').first().check()])
  await Promise.all([page.waitForResponse(r=>r.url().includes('toggle_step')),q('#checkSteps input').first().check()])
  await page.reload()
  await button('Overview').click()
  assert.equal(await q('#checkIngredients input:checked').count(),1)
  assert.equal(await q('#checkSteps input:checked').count(),1)
  await shot('cook-overview')
  await nav(()=>button('Mark done').click())
  assert.equal(await q('.plan-row.complete:visible').count(),2)
  await visit('/history')
  assert.match(await q('body').innerText(),/Avocado/)
  const completion=await page.evaluate(()=>{
    // Exercise the suspended-tab path in browsers that keep headless pages visible.
    const original=Date.now
    const fixed=original()
    const simulate=hidden=>{
      Object.defineProperty(document,'hidden',{configurable:true,value:hidden})
      document.dispatchEvent(new Event('visibilitychange'))
    }
    try {
      window.RB.timer.start(4,{now:true})
      simulate(true)
      Date.now=()=>fixed+5000
      simulate(true)
      const during=document.querySelector('#toastContainer').innerText
      simulate(false)
      return {during,after:document.querySelector('#toastContainer').innerText}
    }finally{
      delete document.hidden
      Date.now=original
    }
  })
  assert.doesNotMatch(completion.during,/Time’s up/)
  assert.match(completion.after,/Time’s up/)
  await q('#kitchenTimer.done').waitFor()
  await q('#timerStop').click()
  assert.equal(await q('#kitchenTimer').isVisible(),false)
  // Migrate the original one-timer storage layout, including its return link.
  const oldEnd=await page.evaluate(()=>{
    const key='rb-timer:'+document.body.dataset.account+':'+document.body.dataset.kitchen
    const end=Date.now()+60000
    sessionStorage.setItem(key,String(end))
    sessionStorage.setItem(key+':source',JSON.stringify({date:'2026-12-15',key:'entry_first'}))
    return end
  })
  await page.reload()
  assert.equal((await timers())[0].end,oldEnd)
  assert.equal(await q('#resumeCooking').getAttribute('href'),'/plan/cook?date=2026-12-15&key=entry_first')
  await q('#timerStop').click()
  await button('Undo').click()
  assert.equal((await timers())[0].end,oldEnd)
  const paired=await page.evaluate(()=>{
    const original=Date.now, fixed=original()
    Date.now=()=>fixed
    try {
      return [RB.timer.start(60,{},'Corn').end,RB.timer.start(60,{},'Corn').end]
    } finally {Date.now=original}
  })
  assert.notEqual(paired[0],paired[1])
}, {init:()=>{
  // Exercise speech and wake state transitions without using a real microphone.
  window.readLines=[]
  Object.defineProperty(window,'SpeechSynthesisUtterance',{configurable:true,value:class {constructor(text){this.text=text}}})
  Object.defineProperty(window,'speechSynthesis',{configurable:true,value:{
    speak(line){window.readLines.push(line.text);setTimeout(()=>line.onend(),0)},
    cancel(){}
  }})
  Object.defineProperty(window,'SpeechRecognition',{configurable:true,value:class {
    start(){
      window.mockListening=true
      window.speakTestCommand=text=>this.onresult({resultIndex:0,results:[{isFinal:true,0:{transcript:text}}]})
      this.onstart()
    }
    abort(){window.mockListening=false;this.onend()}
  }})
  Object.defineProperty(navigator,'wakeLock',{configurable:true,value:{
    async request(){return {released:false,addEventListener(){},async release(){this.released=true}}}
  }})
  window.testHidden=value=>{
    Object.defineProperty(document,'hidden',{configurable:true,value})
    document.dispatchEvent(new Event('visibilitychange'))
  }
}})
