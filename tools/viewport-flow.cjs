/* Short phones, landscape and a simulated iOS visual viewport. No hardware claims. */
require('./flow.cjs')('Shared navigation, short screens and onscreen-keyboard geometry',async({assert,page,q,button,shot,visit,nav})=>{
  await q('#chatWorkspace[data-ready=true]').waitFor()
  await page.evaluate(()=>document.fonts.ready)
  assert.deepEqual(await q('.sidebar-tools a span').allTextContents(),['Plan','Recipes','Pantry','Shop','Cook'])
  assert.equal(await q('.sidebar-tools [aria-current],.close-tool').count(),0)
  assert.ok(await q('#quoteCredit').isVisible())
  assert.ok(await q('#heroQuote').evaluate(node=>JSON.parse(node.dataset.greetings)
    .every(([start,end,author])=>author && !/^["“]/.test(start) && !/["”]$/.test(end))))
  assert.ok((await q('#quoteCredit').textContent()).trim())
  await page.setViewportSize({width:390,height:844})
  async function checkHomeIndicatorClearance() {
    const measured=await page.evaluate(()=>{
      const dock=document.querySelector('#chatComposer');
      const bottom=()=>innerHeight-dock.getBoundingClientRect().bottom;
      window.scrollTo(0,document.documentElement.scrollHeight);
      document.body.style.setProperty('--composer-safe-bottom','0px');
      const unreported=bottom();
      document.body.style.setProperty('--composer-safe-bottom','34px');
      window.scrollTo(0,document.documentElement.scrollHeight);
      const reported=bottom();
      document.body.style.removeProperty('--composer-safe-bottom');
      const bounds=dock.getBoundingClientRect();
      const action=[...dock.querySelectorAll('.composer-row .round')]
        .filter(button=>button.getClientRects().length).at(-1).getBoundingClientRect();
      const corner=parseFloat(getComputedStyle(dock).borderBottomRightRadius);
      return {unreported,reported,left:bounds.left,right:innerWidth-bounds.right, viewportWidth:innerWidth,
        height:bounds.height,corner, buttonWidth:action.width,
        gapRight:bounds.right-action.right,gapBelow:bounds.bottom-action.bottom};
    });
    assert.ok(Math.abs(measured.unreported-28)<=1 && Math.abs(measured.reported-36)<=1,JSON.stringify(measured));
    const expectedSide=Math.min(24,Math.max(18,measured.viewportWidth*.0565));
    assert.ok(Math.abs(measured.left-expectedSide)<=1 &&
      Math.abs(measured.left-measured.right)<=1,JSON.stringify(measured));
    assert.ok(Math.abs(measured.gapRight-measured.gapBelow)<=1 &&
      Math.abs(measured.corner-(measured.buttonWidth/2+measured.gapRight))<=1,JSON.stringify(measured));
  }
  await checkHomeIndicatorClearance()
  const touch=await page.evaluate(()=>matchMedia('(pointer:coarse)').matches)
  const layouts=[[320,568,false],[393,667,false],[390,844,false],[568,320,false],
    [700,700,!touch],[730,700,!touch],[932,430,!touch],[1366,768,true]]
  for (const [width,height,topTabs] of layouts){
    await page.setViewportSize({width,height})
    await page.waitForFunction(()=>document.querySelector('#useSuggestedQuestion').hidden !==
      matchMedia('(pointer:fine) and (min-width:800px)').matches)
    const box=await page.evaluate(topTabs=>{
      const rect=s=>[...document.querySelectorAll(s)].find(el=>el.getClientRects().length)?.getBoundingClientRect()
      const field=rect('#chatInput'), composer=rect('#chatComposer'), bar=rect('.ios-tab-bar')
      const voice=rect('#voiceChat'), add=rect('#chatComposer [data-open=quickMenu]'), picks=rect('#quickActions')
      const prefs=rect('.home-preferences'), model=rect('#modelPicker'), history=rect('#askHistory')
      const header=[...document.querySelectorAll('.ios-navbar a,.ios-navbar button')].filter(el=>el.getClientRects().length)
      const nav=rect('.desktop-nav'), brand=rect('.brand'), tools=rect('.right-tools')
      const buttons=[...document.querySelectorAll('#quickPicks button')].filter(el=>el.getClientRects().length)
        .map(el=>el.getBoundingClientRect())
      return {width:composer.width,height:composer.height,field:field.height,
        simpleHeader:header.length===3 && header[0].matches('#askHistory') && header[1].matches('.brand') && header.at(-1).matches('.avatar[data-open=accountSheet]'),
        navigation:!nav && !bar && brand.right<=tools.left,
        fits:[voice,add,prefs,model,history].every(r=>r && r.width>=44 && r.height>=44 && r.left>=0 && r.right<=innerWidth+1),
        preferencesInComposer:prefs.top>=composer.top && prefs.bottom<=composer.bottom,
        aboveTabBar:composer.bottom<=(bar?.height?bar.top:innerHeight)+1 && (!bar ||
          (Math.abs(bar.left-composer.left)<1 && Math.abs(bar.right-composer.right)<1)),
        actionsAbove:picks.bottom<=composer.top+1 && picks.top>=0 && picks.height>0,
        actionsFit:buttons.length>=2 && buttons.every(r=>r.width>=44 && r.height>=44 &&
          r.left>=composer.left-1 && r.right<=composer.right+1),
        orderedRows:buttons.every((row,i)=>!i || (row.left===buttons[0].left && row.top>=buttons[i-1].bottom)),
        writable:document.elementFromPoint(field.left+10,field.bottom-10)?.id==='chatInput'}
    },topTabs)
    assert.ok(box.simpleHeader && box.navigation && box.fits && box.preferencesInComposer &&
      box.aboveTabBar && box.writable && box.actionsAbove && box.actionsFit,JSON.stringify({width,...box}))
    if(height>500){
      assert.ok(box.width>=Math.min(620,width-52),JSON.stringify(box))
      const portraitPhone=width<=600 && width<height
      assert.ok(box.height>=(portraitPhone?92:108) && box.height<=height*.32 &&
        box.field>=(portraitPhone?32:42),JSON.stringify(box))
      if(portraitPhone) assert.ok(box.height<=106,JSON.stringify(box))
      // A longer two-part quote and attribution must still clear the tab bar.
      const clipped=await page.evaluate(()=>{
        const title=document.querySelector('#heroQuote'), credit=document.querySelector('#quoteCredit')
        const original=[...title.childNodes], author=credit.textContent, hidden=credit.hidden
        const tooTall=JSON.parse(title.dataset.greetings).filter(([lead,end,name=''])=>{
          const accent=document.createElement('span')
          accent.textContent=end
          title.replaceChildren(lead+' ',accent)
          credit.textContent=name
          credit.hidden=!name
          return document.querySelector('#chatComposer').getBoundingClientRect().bottom>innerHeight+1
        })
        title.replaceChildren(...original)
        credit.textContent=author
        credit.hidden=hidden
        return tooTall
      })
      assert.deepEqual(clipped,[],JSON.stringify({width,height,clipped}))
    }
    if(width===390)await shot('home-composer')
    if(width===730 && topTabs){
      assert.ok(box.orderedRows,'Suggestions should be left-aligned rows')
      await shot('ask-compact-desktop')
    }
    if(width===1366)await shot('ask-desktop')
    const model=q('#modelPicker')
    const fits=await model.evaluate(row=>{
      const label=row.querySelector('#engineLabel'),saved=label.textContent
      label.textContent='Gemini 4 Hydrogen Preview Extended Name'
      const box=row.getBoundingClientRect()
      const controls=row.closest('#chatComposer')
      const add=controls.querySelector('[data-open=quickMenu]').getBoundingClientRect()
      const voice=controls.querySelector('#voiceChat').getBoundingClientRect()
      const ok=label.getBoundingClientRect().width>0 && box.width>=44 && box.left>=add.right-1 &&
        box.right<=voice.left+1 && voice.right<=innerWidth+1 && row.scrollWidth<=row.clientWidth+1
      label.textContent=saved
      return ok
    })
    assert.ok(fits,'Composer model picker overflow at '+width+'px')
    await q('#chatInput').focus()
    const after=await q('#chatComposer').boundingBox()
    assert.ok(Math.abs(after.height-box.height)<=1, JSON.stringify({width,height,before:box.height,after:after.height}))
    assert.ok(await q('#quickActions').isVisible())
    await q('#chatInput').blur()
  }
  const navigation='.sidebar-tools'
  const tab = async href=>{
    await q('.ios-navbar button[data-open=historySheet]:visible').click()
    await nav(()=>q(navigation+' a[href="'+href+'"]').click())
  }
  const measureNavigation=()=>page.evaluate(selector=>{
    const header=document.querySelector('.ios-navbar')
    const bounds=element=>{
      const {left,top,width,height}=element.getBoundingClientRect()
      return [left,top,width,height].map(Math.round)
    }
    const style=getComputedStyle(header)
    return {
      header:bounds(header),
      surface:[style.backgroundColor,style.borderBottomColor,style.borderBottomWidth],
      brand:bounds(header.querySelector('.brand')),
      tools:bounds(header.querySelector('.right-tools')),
      tabs:[...document.querySelectorAll(selector+' a')].map(bounds)
    }
  },navigation)
  for(const width of touch?[390]:[730,1366]){
    await page.setViewportSize({width,height:768})
    const initial=await measureNavigation()
    for(const path of ['/calendar','/library','/pantry','/plan/grocery','/cooking']){
      await tab(path)
      assert.equal(await q(`${navigation} [aria-current=page]`).getAttribute('href'),path)
      const layout=await measureNavigation()
      const logoCenter=layout.brand[0]+layout.brand[2]/2
      const headerCenter=layout.header[0]+layout.header[2]/2
      assert.ok(Math.abs(logoCenter-headerCenter)<=2, JSON.stringify(layout))
      assert.equal(layout.header[3],initial.header[3])
      assert.ok(await q('.close-tool').isVisible())
    }
    await nav(()=>q('.close-tool').click())
    await q('#chatWorkspace[data-ready=true]').waitFor()
    assert.equal(await q('.sidebar-tools [aria-current],.close-tool').count(),0)
  }
  assert.equal(await page.title(),'Agent · Arby')
  const ready = ()=>q('#chatWorkspace[data-ready=true]').waitFor()
  await ready()
  const moving = ()=>page.evaluate(()=>getComputedStyle(document.querySelector('.ember-wash'),'::after').animationName)
  await page.emulateMedia({reducedMotion:'no-preference'})
  assert.equal(await moving(),'none','Returning to Agent must not replay the glow')
  await visit('/chat?new=1')
  await ready()
  assert.ok(await q('.ember-wash').evaluate(node=>Math.abs(node.clientHeight-Math.min(window.innerHeight*.42,410))<=1))
  assert.equal(await moving(),'ember-drift')
  const glowTransform = () => page.evaluate(() =>
    getComputedStyle(document.querySelector('.ember-wash'),'::after').transform
  )
  // The two colors must actually travel, including above the native composer.
  await page.waitForFunction(()=>{
    const wash=document.querySelector('.ember-wash')
    const shift=layer=>new DOMMatrix(getComputedStyle(wash,layer).transform)
    return shift('::after').m41 < -innerWidth*.25 && shift('::after').m42 < -16 &&
      shift('::before').m41 > innerWidth*.12
  },null,{timeout:3600})
  await page.waitForFunction(() =>
    getComputedStyle(document.querySelector('.ember-wash'),'::after').transform === 'none',
  null,{timeout:5200})
  assert.equal(await glowTransform(),'none')
  await page.evaluate(()=>document.dispatchEvent(new Event('rb-agent-visible')))
  assert.equal(await moving(),'ember-drift')
  await q('.ios-navbar .avatar').click()
  await q('[data-glow-toggle]').click()
  assert.equal(await moving(),'none')
  await q('#accountSheet [data-close]').click()
  await q('#chatInput').fill('Keep this thought')
  await tab('/calendar')
  const other=q('[data-show-day][aria-pressed=false]').first()
  const day=await other.getAttribute('data-show-day')
  await other.click()
  await q('#quickName').fill('Late snack')
  await tab('/library')
  await q('#recipeSearch').fill('tomato')
  await tab('/plan/grocery')
  await q('#shoppingInput').fill('Basil')
  await tab('/cooking')
  await tab('/calendar')
  assert.equal(await q('#planPage').getAttribute('data-date'),day)
  assert.equal(await q('#quickName').inputValue(),'Late snack')
  await tab('/library')
  assert.equal(await q('#recipeSearch').inputValue(),'tomato')
  await tab('/plan/grocery')
  assert.equal(await q('#shoppingInput').inputValue(),'Basil')
  await tab('/pantry')
  await q('#pantryList').fill('3 lemons')
  await tab('/calendar')
  await tab('/pantry')
  assert.equal(await q('#pantryList').inputValue(),'3 lemons')
  await nav(()=>q('.close-tool').click())
  await ready()
  assert.equal(await moving(),'none')
  assert.equal(await q('#chatInput').inputValue(),'Keep this thought')
  await q('#chatInput').fill('')
  await q('.ios-navbar .avatar').click()
  await q('[data-glow-toggle]').click()
  await q('#accountSheet [data-close]').click()
  await page.emulateMedia({reducedMotion:'reduce'})
  await page.evaluate(()=>document.dispatchEvent(new Event('rb-agent-visible')))
  assert.equal(await moving(),'none')
  await page.emulateMedia({reducedMotion:'no-preference'})
  await page.setViewportSize({width:390,height:844})
  const input=q('#chatInput')
  await input.press('Tab')
  assert.equal(await input.inputValue(),await input.getAttribute('data-suggestion'))
  assert.ok(await q('#sendChat').isVisible())
  assert.equal(await q('#voiceChat').isVisible(),false)
  assert.ok(await q('#quickActions').isVisible())
  assert.equal(await input.inputValue(),await input.getAttribute('data-suggestion'))
  await input.fill('1 cup chopped tomatoes\n'.repeat(80))
  const visible=await page.evaluate(async()=>{
    const vp=visualViewport
    Object.defineProperty(vp,'height',{configurable:true,value:420})
    vp.dispatchEvent(new Event('resize'))
    await new Promise(requestAnimationFrame)
    const composer=document.querySelector('#chatComposer').getBoundingClientRect()
    const field=document.querySelector('#chatInput')
    const result={height:composer.height,bottom:composer.bottom,scrolls:field.scrollHeight>field.clientHeight,
      actionsHidden:document.querySelector('#quickActions').getClientRects().length===0}
    delete vp.height
    vp.dispatchEvent(new Event('resize'))
    return result
  })
  assert.ok(visible.actionsHidden && visible.scrolls && visible.height<280 && visible.bottom<=420,JSON.stringify(visible))
  await q('#expandComposer').click()
  assert.equal(await q('#expandComposer').getAttribute('aria-expanded'),'true')
  assert.equal(await q('#quickActions').isVisible(),false)
  await input.press('Escape')
  assert.equal(await q('#expandComposer').getAttribute('aria-expanded'),'false')
  assert.match(await input.inputValue(),/tomatoes/)
  await input.fill('')
  assert.ok(await q('#voiceChat').isVisible())
  assert.equal(await q('#sendChat').isVisible(),false)
  // Reach the bottom immediately when the response appears, before the next frame.
  // A delayed app scroll must never move a reader back to the beginning.
  let releaseFirstTurn
  const firstTurnGate = new Promise(resolve=>{releaseFirstTurn=resolve})
  await page.route('**/api/conversations/new/messages',async route=>{
    await firstTurnGate
    await route.continue()
  },{times:1})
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
  try {
    await button('Send message').click()
    await q('body.first-turn-pending').waitFor()
    assert.equal(await q('.ember-wash').evaluate(node=>getComputedStyle(node).opacity),'1')
  } finally {
    releaseFirstTurn()
  }
  await q('.proposal-actions .primary').waitFor()
  await q('.ember-wash').waitFor({state:'hidden'})
  await checkHomeIndicatorClearance()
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
      if(composer.bottom>window.innerHeight+.5)issues.push(['composer position',composer.bottom])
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

  // A full catalog must fit on a compact phone and leave effort reachable.
  await visit('/chat?new=1')
  await q('#chatWorkspace[data-ready=true]').waitFor()
  const names=['Gemini 4 Helium','Gemini 4 Hydrogen','Gemini 4 Carbon','GPT-6.3 Astra','GPT-6.2 Sol',
    'GPT-6.1 Terra','Claude Sonnet 5.5','Claude Opus 5.5','Claude Fable 5.2','Grok 4.7']
  const refresh=labels=>q('#chatModel').evaluate((menu,labels)=>{
    menu.dispatchEvent(new CustomEvent('arby:models',{detail:labels.map(name=>({
      name,id:name==='Gemini 4 Helium'?'gemini-helium':name.toLowerCase().replaceAll(' ','-'),
      recipient:'fixture',providerName:'Test',curated:true,effort:true
    }))}))
  },labels)
  await refresh(names.slice(1))
  await refresh(names)
  await q('#modelPicker').click()
  assert.deepEqual(await q('#modelChoices button span').allTextContents(),['Built-in',...names])
  await q('#modelChoices [data-model=gemini-helium]').click()
  await q('#modelPicker').click()
  await q('#modelPopover').waitFor({state:'hidden'})
  assert.equal(await q('#engineLabel').textContent(),'Helium')
  assert.equal(await q('#modelPicker').getAttribute('title'),'Gemini 4 Helium')
  const theme=await page.evaluate(()=>matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light')
  await shot('agent-header-'+theme)
  await page.setViewportSize({width:320,height:568})
  await q('#modelPicker').click()
  await q('#modelChoices [data-model="grok-4.7"]').click()
  assert.equal(await q('#chatModel').inputValue(),'grok-4.7')
  assert.ok(await q('#effortControl').evaluate(node=>node.getBoundingClientRect().bottom<=innerHeight))
  await q('#effortControl').getByText('Low',{exact:true}).click()
  assert.equal(await q('#chatEffort').inputValue(),'low')
  await page.setViewportSize({width:390,height:844})
  await visit('/calendar')
  await shot('plan-header-'+theme)

  // A SwiftUI text field resizes the whole WebView. Reserve its measured
  // height and a notched header, then check quotes fit without page scroll.
  await visit('/chat?new=1')
  await ready()
  await page.evaluate(()=>{
    document.body.classList.add('native-agent','native-typing')
    document.body.style.setProperty('--native-height','120px')
    document.querySelector('.ios-navbar').style.paddingTop='58px'
  })
  for (const width of [320,390]) {
    await page.setViewportSize({width,height:455})
    assert.equal(await q('#quickActions').isVisible(),false)
    assert.ok(await q('.chef-produce').isVisible())
    const fit=await page.evaluate(()=>{
      const heading=document.getElementById('heroQuote')
      const credit=document.getElementById('quoteCredit')
      const bounds=selector=>document.querySelector(selector).getBoundingClientRect()
      return JSON.parse(heading.dataset.greetings).every(([lead,end,author])=>{
        heading.textContent=lead+' '+end
        credit.textContent=author
        return bounds('.chef-produce').top >= bounds('.ask-intro').top &&
          bounds('#quoteCredit').bottom <= bounds('#chatComposer').top &&
          document.documentElement.scrollHeight<=innerHeight+1
      })
    })
    assert.ok(fit,'Welcome must fit above the native composer at '+width+'px')
  }
  await page.evaluate(()=>document.body.style.setProperty('--native-height','230px'))
  assert.equal(await q('#heroQuote').isVisible(),false)
  assert.ok(await page.evaluate(()=>document.documentElement.scrollHeight<=innerHeight+1))
})
