/* Short phones, landscape and a simulated iOS visual viewport. No hardware claims. */
require('./flow.cjs')('Short screens, landscape and onscreen-keyboard geometry',async({assert,page,q,button,shot,visit})=>{
  await page.evaluate(()=>document.fonts.ready)
  for (const [width,height] of [[320,568],[390,844],[568,320],[1366,768]]){
    await page.setViewportSize({width,height})
    const box=await page.evaluate(()=>{
      const rect=s=>document.querySelector(s).getBoundingClientRect()
      const label=document.querySelector('#engineLabel'),saved=label.textContent
      label.textContent='Gemini 4 Hydrogen Preview Extended Name'
      const fits=rect('.model-button').width>=44 && rect('#sendChat').right<=innerWidth
      label.textContent=saved
      const field=rect('#chatInput'), composer=rect('#chatComposer'), bar=rect('.ios-tab-bar')
      return {width:composer.width,height:composer.height,field:field.height,fits,
        aboveTabBar:rect('#quickActions').bottom<=(bar.height?bar.top:innerHeight)+1,
        writable:document.elementFromPoint(field.right-10,field.bottom-10)?.id==='chatInput'}
    })
    assert.ok(box.fits && box.aboveTabBar && box.writable,JSON.stringify({width,...box}))
    if(height>500){
      assert.ok(box.width>=Math.min(900,width*.89),JSON.stringify(box))
      assert.ok(box.height>=height*.35 && box.field>=height*.20,JSON.stringify(box))
    }
    if(width===390)await shot('home-composer')
  }
  await page.setViewportSize({width:390,height:844})
  const input=q('#chatInput')
  await input.press('Tab')
  assert.equal(await input.inputValue(),await input.getAttribute('placeholder'))
  await input.fill('1 cup chopped tomatoes\n'.repeat(80))
  const visible=await page.evaluate(()=>{
    const vp=visualViewport
    Object.defineProperty(vp,'height',{configurable:true,value:420})
    vp.dispatchEvent(new Event('resize'))
    const composer=document.querySelector('#chatComposer').getBoundingClientRect()
    const field=document.querySelector('#chatInput')
    const result={height:composer.height,bottom:composer.bottom,scrolls:field.scrollHeight>field.clientHeight,
      actionsHidden:document.querySelector('#quickActions').getClientRects().length===0}
    delete vp.height
    vp.dispatchEvent(new Event('resize'))
    return result
  })
  assert.ok(visible.actionsHidden && visible.scrolls && visible.height>300 && visible.bottom<=420,JSON.stringify(visible))
  await input.fill('')
  await input.blur()
  // Reach the bottom immediately when the response appears, before the next frame.
  // A delayed app scroll must never move a reader back to the beginning.
  if(process.env.RB_SLOW==='1') {
    await page.route('**/api/conversations/new/messages',async route=>{
      await new Promise(resolve=>setTimeout(resolve,750))
      await route.continue()
    })
  }
  await page.setViewportSize({width:320,height:568})
  await page.evaluate(()=>{
    const observer=new MutationObserver(()=>{
      if(!document.querySelector('.proposal-actions .primary'))return
      observer.disconnect()
      window.scrollTo(0,document.body.scrollHeight)
    })
    observer.observe(document.querySelector('#chatMessages'),{childList:true})
  })
  await q('#chatInput').fill('Plan three dinners starting today.')
  await button('Send message').click()
  await q('.proposal-actions .primary').waitFor()
  const sizes=[[320,568],[375,667],[390,844],[440,956],[568,320],[667,375],[844,390],[932,430],[768,1024],[1024,768],[1366,768]]
  async function check(label){
    await page.waitForTimeout(60)
    const failures=await page.evaluate(()=>{
      const issues=[]
      const width=document.documentElement.clientWidth
      if(document.body.scrollWidth>width+1)issues.push('document overflow')
      for(const node of document.querySelectorAll('header,main,.thread-head,.composer,.composer-row,.chat-message,.proposal,.proposal-row,[data-role="assistant"],.composer-row button,.proposal-actions')){
        const r=node.getBoundingClientRect()
        if(r.width>0&&(r.left<-.5||r.right>width+1||node.scrollWidth>node.clientWidth+2))issues.push([node.className,r.left,r.width,node.scrollWidth,node.clientWidth])
      }
      const composer=document.querySelector('.composer').getBoundingClientRect()
      const nav=document.querySelector('.ios-tab-bar').getBoundingClientRect()
      if(composer.bottom>(nav.height>0?nav.top:window.innerHeight)+.5)issues.push(['composer position',composer.bottom,nav.top])
      const rect=document.querySelector('.proposal-actions .primary').getBoundingClientRect()
      const hit=document.elementFromPoint(rect.left+rect.width/2,rect.top+rect.height/2)
      if(!hit?.closest('.proposal-actions .primary')) issues.push(['blocked action',rect.top,hit?.className])
      return issues
    })
    if(failures.length)throw Error(label+' · '+JSON.stringify(failures))
  }
  await check('immediate scroll')
  for(const [width,height] of sizes){
    await page.setViewportSize({width,height})
    await page.evaluate(()=>window.scrollTo(0,document.body.scrollHeight))
    if([320,667,844].includes(width))await shot('short-'+width)
    await check(width+' × '+height)
  }
  await page.setViewportSize({width:390,height:844})
  await visit('/calendar?paste=1')
  await q('#planSource').waitFor()
  await q('#planSource').focus()
  const result=await page.evaluate(async()=>{
    await Promise.all(document.querySelector('dialog[open]').getAnimations().map(anim=>anim.finished))
    const vp=window.visualViewport
    const original=vp.height
    Object.defineProperty(vp,'height',{configurable:true,value:474})
    Object.defineProperty(vp,'offsetTop',{configurable:true,value:22})
    vp.dispatchEvent(new Event('resize'))
    await new Promise(resolve=>requestAnimationFrame(()=>resolve()))
    const box=document.querySelector('dialog[open]').getBoundingClientRect()
    const ok=box.bottom<=vp.height+vp.offsetTop+1 && box.top>=vp.offsetTop && document.body.classList.contains('keyboard')
    delete vp.height
    delete vp.offsetTop
    vp.dispatchEvent(new Event('resize'))
    return {ok,original,top:box.top,bottom:box.bottom}
  })
  assert.ok(result.ok,JSON.stringify(result))
})
