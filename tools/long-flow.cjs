/* Exercise long and unbroken user content, lists over 50, and enlarged type on a phone. */
require('./flow.cjs')('Long names, large collections and enlarged text',async({assert,q,page,visit,post,shot,button})=>{
  const name='The Sunday '+('noodles'.repeat(20))+' 🍋'
  const records=Array.from({length:57},(_,n)=>n===0?name:'Shopping item '+String(n+1).padStart(2,'0'))
  const today=await page.evaluate(()=>localDateISO())
  await post('/api/kitchen/shop',{items:records})
  await post('/api/kitchen/pantry',{text:records.join('\n')})
  const recipe={name,ingredients:[name,'1 tsp sugar'],instructions:['Stir '+name+' for 2 minutes.','Eat.']}
  await post('/api/kitchen/entry',{recipe,date:today})
  const data=await post('/api/kitchen/recipe',{recipe})
  for(const item of records.slice(1))await post('/api/kitchen/recipe',{recipe:{name:item}})
  const problems=[]
  for (const [address,slug,rows] of [
    ['/','home'],['/calendar','plan'],['/plan/grocery','shop','.shop-row'],
    ['/ideas','preferences'],['/cooking','cooking-hub'],['/pantry','pantry','.pantry-row'],['/library','recipes','.library-recipe'],
    ['/library/view/'+data.id,'recipe'],['/plan/cook','cook'],['/settings','settings']]) {
    await visit(address)
    if(rows) {
      assert.ok(await q(rows).count()>50,rows)
      await q(rows).last().scrollIntoViewIfNeeded()
      const last=await q(rows).last().boundingBox()
      assert.ok(last && last.height>10,rows)
      await page.evaluate(()=>window.scrollTo(0,0))
    }
    for(const size of [16,20,24,32]) {
      const report=await page.evaluate(async size=>{
        document.documentElement.style.fontSize=size+'px'
        await document.fonts.ready
        await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))
        const width=document.documentElement.clientWidth
        const overflow=document.body.scrollWidth-width
        const targets=[...document.querySelectorAll('header,main,.ios-tab-bar a,button,form,.menu-item,.plan-row,.shop-row,.pantry-row,.library-recipe,.composer,.proposal-row')]
        const issues=targets.filter(el=>{
          const r=el.getBoundingClientRect()
          if(!r.width||el.closest('.food-grid[data-picks],.ios-scroller,.scroll-x,.table-scroll,.message-table,.repeat-strip'))return false
          return r.left<-1||r.right>width+1
        }).slice(0,4).map(el=>[el.tagName,el.className,el.id,el.innerText?.slice(0,30)])
        if(overflow>1)for(const el of document.querySelectorAll('body *')) {
          const bounds=el.getBoundingClientRect()
          if(bounds.right>width+1 && bounds.width && !el.closest('.food-grid[data-picks],.ios-scroller,.scroll-x,.table-scroll,.message-table,.repeat-strip'))issues.push([el.tagName,el.className?.baseVal||el.className,el.id,Math.round(bounds.right-width)])
          if(issues.length>8)break
        }
        return {overflow,issues}
      },size)
      if(report.overflow>1 || report.issues.length)problems.push({slug,size,...report})
      if(size===20)await shot('large-'+slug)
      if(size===32)await page.screenshot({path:'state/.qa/xx-'+slug+'.png'})
    }
    if(slug==='recipes'){
      await q('#recipeSearch').fill('item 57')
      assert.equal(await q('.library-recipe:visible').count(),1)
      assert.match(await q('.library-recipe:visible').textContent(),/item 57/)
    }
  }
  assert.deepEqual(problems,[])
},{local:true})
