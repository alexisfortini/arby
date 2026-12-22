// Render only synthetic text in the QA browser. Never use private photos or a real camera.
require('./flow.cjs')('On-device printed recipe and receipt recognition with network isolation',async({
  assert,page,q,button,visit,shot,nav
})=>{
  const origin=new URL(page.url()).origin
  const traffic=[], photos=[]
  page.on('request',request=>{
    if(!request.url().startsWith('http'))return
    if(request.url().includes('/vendor/print/'))photos.push(new URL(request.url()).pathname)
    traffic.push([request.method(),new URL(request.url()).origin,new URL(request.url()).pathname])
  })
  page.setDefaultTimeout(43000)
  async function picture(lines) {
    const base64=await page.evaluate(lines=>{
      const canvas=document.createElement('canvas')
      canvas.width=1350
      canvas.height=180+lines.length*88
      const ctx=canvas.getContext('2d')
      ctx.fillStyle='#fbfbf8';ctx.fillRect(0,0,canvas.width,canvas.height)
      ctx.fillStyle='#141417';ctx.font='48px Arial, sans-serif'
      lines.forEach((s,i)=>ctx.fillText(s,108,115+88*i))
      return canvas.toDataURL('image/png').split(',')[1]
    },lines)
    return {name:'only-in-this-browser.png',mimeType:'image/png',buffer:Buffer.from(base64,'base64')}
  }
  function verify(){
    assert.equal(traffic.filter(([method,domain])=>domain!==origin||method!=='GET').length,0,JSON.stringify(traffic))
    assert.ok(photos.some(s=>s.endsWith('eng.traineddata.gz')),JSON.stringify(photos))
    assert.ok(photos.some(s=>s.endsWith('core.wasm.js')))
    assert.ok(photos.some(s=>s.endsWith('worker.min.js')))
  }
  await visit('/library/import-review?kind=photo')
  const recipe=await picture(['Lime Tea','Ingredients:','2 fresh limes','4 cups water','Directions:','Squeeze the limes.','Stir and serve.'])
  const reader=q('[data-read-print=recipe]')
  assert.equal(photos.length,0)
  await shot('printed-recipe')
  traffic.length=0
  await reader.locator('input').setInputFiles(recipe)
  await q('#importText:visible,[data-failed=true]:visible').first().waitFor()
  assert.ok(await q('#importText').isVisible(),await reader.innerText())
  const raw=await q('#importText').inputValue()
  assert.match(raw,/Lime Tea/i)
  assert.match(raw,/cups water/i)
  verify()
  await shot('printed-text')
  await nav(()=>q('#reviewImport').click())
  assert.equal(await q('#recipeEditor [name=name]').inputValue(),'Lime Tea')
  // Photo preview remains local until the cook chooses to insert the text.
  await visit('/chat?new=1')
  await q('#chatWorkspace[data-ready=true]').waitFor()
  await q('#chatInput').fill('Keep this note')
  traffic.length=0
  await q('#chatPhoto').setInputFiles(recipe)
  await q('#insertPhotoText').waitFor()
  assert.match(await q('#photoDraft details').innerText(),/Lime Tea/i)
  await q('#removePhoto').click()
  assert.equal(await q('#chatInput').inputValue(),'Keep this note')
  assert.equal(await q('#photoDraft img').count(),0)
  await q('#chatPhoto').setInputFiles(recipe)
  await q('#insertPhotoText').click()
  assert.match(await q('#chatInput').inputValue(),/^Keep this note\nLime Tea/i)
  assert.equal(await q('#photoDraft').isVisible(),false)
  verify()
  await visit('/pantry')
  await button('Scan').click()
  const receipt=await picture(['Store receipt','MANGOES  4.50','FRESH LEMONS  3.99','Subtotal  8.49','CARD ENDING 1234','Thank you'])
  const camera=q('#scanItems [data-read-print=receipt] input')
  await camera.setInputFiles(receipt)
  await q('#scanItems [data-stop-scan]').click()
  assert.ok(await camera.isEnabled())
  traffic.length=0
  await camera.setInputFiles(receipt)
  await q('#receiptPreview:visible,[data-failed=true]:visible').first().waitFor()
  assert.ok(await q('#receiptPreview').isVisible(),await q('#scanItems').innerText())
  const lines=await q('#receiptLines').inputValue()
  assert.match(lines,/MANGOES/i)
  assert.match(lines,/LEMONS/i)
  assert.doesNotMatch(lines,/1234|subtotal|[.]50/i)
  verify()
  await shot('printed-receipt')
  const delivered=page.waitForRequest(r=>r.url().endsWith('/api/kitchen/pantry'))
  await nav(()=>q('#receiptAdd').click())
  const payload=(await delivered).postDataJSON()
  assert.deepEqual(payload,{lines:lines.split('\n')})
  assert.equal(await q('.pantry-row').count(),2)
})
