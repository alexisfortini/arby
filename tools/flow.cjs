/* Headless integration harness. Set RB_TEST_URL for an isolated backend. */
const assert = require('node:assert/strict')
const fs = require('node:fs')
const { chromium, webkit } = require('playwright')
const {AxeBuilder} = require('@axe-core/playwright')
module.exports = function flow(title, test, opt={}) {
  let baseURL = process.env.RB_TEST_URL || 'http://127.0.0.1:5017'
  if(opt.local && new URL(baseURL).origin !== 'http://127.0.0.1:5017') throw Error('Account journeys run only on the isolated test server')
  if(opt.local && opt.localhost) baseURL='http://localhost:5017'
  const folder = 'state/.qa'
  fs.mkdirSync(folder,{recursive:true})
  ;(async()=>{
    const errors = []
    const engine = process.env.RB_BROWSER || 'chrome'
    const browser = engine==='webkit' ? await webkit.launch() : await chromium.launch({channel:engine})
    const width=Number(process.env.RB_WIDTH || 390)
    const context = await browser.newContext({baseURL,timezoneId:'America/Los_Angeles',isMobile:width<800,hasTouch:width<800, deviceScaleFactor:opt.scale||1, viewport:{width:opt.width||width,height:opt.height||844},colorScheme:process.env.RB_THEME||'light'})
    const page = await context.newPage()
    if(opt.init) await page.addInitScript(opt.init)
    const q = s=>page.locator(s)
    const shot = async name=>{
      await page.waitForTimeout(230)
      await page.screenshot({path:folder+'/flow-'+name+'.png',animations:'disabled'})
      if (await page.evaluate(()=>document.body.scrollWidth>window.innerWidth+1)) errors.push(name+' horizontal overflow')
      if(process.env.RB_AUDIT==='1') {
        const report=await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa','wcag21a','wcag21aa']).analyze()
        if(report.violations.length) errors.push([name,report.violations.map(v=>[v.id,v.nodes.slice(0,3).map(n=>[n.target,n.failureSummary])])])
      }
    }
    const button = text=>page.getByRole('button',{name:text,exact:true}).last()
    const visit = async url=>{await page.goto(url); await page.waitForLoadState('load')}
    const post = (url,data)=>page.evaluate(([url,data])=>window.RB.request(url,data),[url,data])
    const nav = async fn=>{await Promise.all([page.waitForEvent('load'),fn()])}
    page.setDefaultTimeout(8000)
    page.on('pageerror',e=>{errors.push(e.message);console.error(e.message)})
    page.on('response',async r=>{if(r.status()>=400){const problem=[r.url(),r.status()];errors.push(problem);console.error(problem, (await r.text().catch(()=>'' )).slice(0,200))}})
    try{
      await visit('/')
      if(!opt.public) {
        if(!/^http:\/\/(127\.0\.0\.1|localhost):(5017|502[1-3])$/.test(baseURL))
          throw Error('Use beta-flow for disposable hosted accounts')
        const token = require('node:crypto').randomBytes
        await visit('/register')
        await q('#email').fill('flow-'+token(6).toString('hex')+'@example.test')
        await q('#password').fill(token(18).toString('hex'))
        await nav(()=>button('Create account').click())
        assert.ok(await q('body').getAttribute('data-account'), 'Registration failed')
      }
      await test({assert,page,context,visit,q,shot,button,post,nav})
      if(errors.length) throw Error(JSON.stringify(errors))
      console.log(title+' · '+engine+' '+width+' OK')
    } catch(e) {
      await page.screenshot({path:folder+'/flow-failure.png',animations:'disabled'}).catch(()=>{})
      console.error(e.stack, (await q('body').innerText()).slice(0,700))
      process.exitCode=1
    } finally {
      await page.evaluate(()=>document.body.dataset.account?fetch('/logout',{method:'POST'}):null).catch(()=>{})
      await browser.close()
    }
  })().catch(e=>{console.error(e);process.exitCode=1})
}
