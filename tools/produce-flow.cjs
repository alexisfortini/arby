// Exercise the real SVG references, including a complete cycle and its boundary.
require('./flow.cjs')('Ask illustration rotation',async({assert,page,q,visit})=>{
  const drawing=async()=>{
    await q('#chatWorkspace[data-ready] .chef-produce').waitFor()
    return q('.chef-produce use').evaluate(use=>{
      const {x,y,width,height}=use.getBBox()
      // WebKit includes the rotated corners of the orange slice's bounding box.
      const margin=use.getAttribute('href')==='#produce-orange'?6:0
      if (width<90 || height<90 || x<0 || y<0 || x+width>142+margin || y+height>124+margin) {
        throw Error(JSON.stringify({href:use.getAttribute('href'),x,y,width,height}))
      }
      return use.getAttribute('href')
    })
  }
  const ids=await q('.chef-produce defs > g[id]').evaluateAll(groups=>groups.map(g=>'#'+g.id))
  assert.equal(ids.length,9)
  const palette=await q('.chef-produce').evaluate(art=>{
    const paint=[...art.querySelectorAll('defs g, defs g *')].flatMap(node=>{
      const style=getComputedStyle(node)
      return [style.fill,style.stroke]
    })
    return {
      ink:getComputedStyle(art).color,
      canvas:getComputedStyle(document.documentElement).backgroundColor,
      paints:[...new Set(paint)].sort()
    }
  })
  assert.equal(palette.ink,'rgb(255, 135, 54)')
  if(process.env.RB_THEME==='dark') assert.equal(palette.canvas,'rgb(0, 0, 0)')
  assert.deepEqual(palette.paints,['none',palette.canvas,palette.ink].sort())

  async function greeting(){
    await q('#chatWorkspace[data-ready]').waitFor()
    return (await q('#heroQuote').textContent()).trim()
  }
  const quotes=[await greeting()]
  const seen=[await drawing()]
  assert.equal(seen[0],'#produce-orange')
  for (let i=1;i<=ids.length;i++){
    await visit(i%2 ? '/chat?new=1' : '/')
    seen.push(await drawing())
    quotes.push(await greeting())
  }
  assert.equal(new Set(quotes).size,quotes.length)
  const finalQuote=await q('#heroQuote').evaluate(heading=>{
    const titles=JSON.parse(heading.dataset.greetings).map(([lead,end])=>lead+' '+end)
    const last=titles.pop()
    window.RB.store.set('arby-chef-quote-cycle',JSON.stringify(titles))
    return last
  })
  assert.deepEqual(seen.slice(0,-1).sort(),[...ids].sort())
  assert.notEqual(seen.at(-2),seen.at(-1))
  await q('#chatInput').fill('A draft in progress')
  await q('#chatInput').press('Escape')
  assert.equal(await drawing(),seen.at(-1))
  await visit('/chat?new=1')
  assert.equal(await greeting(),finalQuote)
  await visit('/chat?new=1')
  assert.notEqual(await greeting(),finalQuote)
  await page.evaluate(()=>localStorage.setItem('arby-produce','corrupt'))
  await visit('/')
  assert.equal(await drawing(),'#produce-orange')
  // Contact sheet uses the same paths, colors and fills as the home screen.
  await page.setViewportSize({width:680,height:680})
  await page.evaluate(ids=>{
    const art=document.querySelector('.chef-produce')
    const sheet=art.cloneNode(false)
    sheet.setAttribute('id','produce-sheet')
    sheet.setAttribute('viewBox','0 0 588 540')
    sheet.style.cssText='position:fixed;inset:0;width:588px;height:540px;z-index:999;background:var(--bg)'
    ids.forEach((id,i)=>{
      const item=art.querySelector('use').cloneNode()
      item.setAttribute('href',id)
      item.setAttribute('transform','translate('+(27+196*(i%3))+' '+(28+180*Math.floor(i/3))+')')
      sheet.append(item)
    })
    document.body.append(sheet)
  },ids)
  const theme=process.env.RB_THEME||'light'
  const path=process.env.RB_SAVE_PRODUCE==='1'?'docs/screens/produce.png':'state/.qa/flow-produce-'+theme+'.png'
  await q('#produce-sheet').screenshot({path,animations:'disabled'})
},{local:true,scale:2})
