require('./flow.cjs')('Upcoming cooking, standalone timer and recipe recovery',async({assert,page,q,button,visit,nav,post,shot})=>{
  await visit('/cooking')
  assert.match(await q('#cookingHub').innerText(),/Nothing to cook yet/)
  await shot('cooking-tab-empty')
  await q('.ios-navbar .avatar').click()
  await q('#accountSheet [data-open=timerSheet]').click()
  await q('#timerForm [name=label]').fill('Tea')
  await button('Start timer').click()
  await visit('/library')
  assert.equal(await q('#resumeCooking').getAttribute('href'),'/cooking#timers')
  await q('#resumeCooking').click()
  await q('#timerSheet[open]').waitFor()
  assert.equal(await q('.timer-name span').innerText(),'Tea')
  await q('[data-timer-stop]').click()
  await page.keyboard.press('Escape')

  const [yesterday,date,tomorrow,later]=await page.evaluate(()=>[-1,0,1,40].map(offset=>{
    const day=new Date()
    day.setDate(day.getDate()+offset)
    return localDateISO(day)
  }))
  const recipe={name:'Lemon rice',ingredients:['1 cup rice'],instructions:['Rinse','Cook until tender']}
  const {id}=await post('/api/kitchen/recipe',{recipe})
  const {key}=await post('/api/kitchen/entry',{date,time:'15:00',recipe:{...recipe,name:'Ginger rice'}})
  for (const [day,name,time,completed] of [
    [yesterday,'Yesterday’s pancakes'], [date,'Steeped tea','08:00',true],
    [date,'Yogurt','09:00'], [date,'Apple slices','12:00'],
    [tomorrow,'Sliced peaches','09:30'], [tomorrow,'Cooked lentils','15:30',true],
    [later,'Party cake']
  ]) {
    const entry=await post('/api/kitchen/entry',{date:day,name,time})
    if (completed) await post('/api/plan/cook/toggle_meal',{date:day,meal_type:entry.key,completed})
  }
  await visit('/cooking')
  assert.deepEqual(await q('#cookingHub section .menu-item strong').allTextContents(),
    ['Yogurt','Apple slices','Ginger rice','Sliced peaches','Party cake'])
  assert.deepEqual((await q('#cookingHub section h2 time').allTextContents()).slice(0,2),['Today','Tomorrow'])
  await shot('cooking-tab')
  await visit('/library/cook/'+id)
  await q('#nextStep').click()
  await visit('/cooking')
  await q('.ios-navbar .avatar').click()
  assert.match(await q('#resumeInstant').innerText(),/Lemon rice/)
  await nav(()=>q('#resumeInstant').click())
  assert.equal(await q('#currentStep').innerText(),'Cook until tender')
  await visit('/cooking')
  const planned=q('#cookingHub .menu-item').filter({hasText:'Ginger rice'})
  const url=new URL(await planned.getAttribute('href'),page.url())
  assert.equal(url.searchParams.get('date'),date)
  assert.equal(url.searchParams.get('key'),key)
  await nav(()=>planned.click())
  assert.equal(await q('#cookTitle').innerText(),'Ginger rice')
  await Promise.all([page.waitForResponse('**/api/plan/cook/toggle_step'),q('#nextStep').click()])
  await visit('/cooking')
  assert.match(await planned.innerText(),/Resume/)
  await post('/api/plan/cook/toggle_meal',{date,meal_type:key,completed:true})
  await visit('/cooking')
  assert.equal(await planned.count(),0)
})
