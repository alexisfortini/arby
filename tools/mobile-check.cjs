/* Headless layout smoke tests against an isolated test account. No production account writes. */
const fs = require('node:fs')
const {chromium, webkit} = require('playwright')
const {AxeBuilder} = require('@axe-core/playwright')
const base = process.env.RB_TEST_URL || 'http://127.0.0.1:5017'
const folder = 'state/.qa'
fs.mkdirSync(folder, {recursive:true})
const sizes = {mobile:[390,844], mini:[320,640], desktop:[1440,960], tablet:[820,1050], large:[430,932], landscape:[844,390], laptop:[1280,720]}
const targets = process.argv.slice(2)
const widths = (process.env.RB_SIZES || 'desktop,mobile').split(',')
const screenshots = process.env.RB_KEEP !== '0'
const audit = process.env.RB_AUDIT === '1'
const engine = process.env.RB_BROWSER || 'chrome'
const useTestAccount = process.env.RB_SIGNED_IN === '1'
const errors = []
async function run () {
  const browser = engine === 'webkit' ? await webkit.launch() : await chromium.launch({channel:engine,headless:true})
  try {
    const context = await browser.newContext({baseURL:base,timezoneId:'America/Los_Angeles',colorScheme:process.env.RB_THEME || 'light'})
    const page = await context.newPage()
    page.on('pageerror',e=>errors.push(page.url()+' '+e.message))
    page.on('response',r=>{if (r.status()>=400) errors.push(r.url()+' '+r.status())})
    if(useTestAccount){
      if(base!=='http://127.0.0.1:5017') throw Error('Only use the isolated QA backend')
      const token = require('node:crypto').randomBytes
      await page.goto('/register')
      await page.locator('#email').fill('layout-'+token(8).toString('hex')+'@example.test')
      await page.locator('#password').fill(token(18).toString('hex'))
      await Promise.all([page.waitForURL(base+'/'),page.locator('form.form-stack button[type=submit]').click()])
      if(!await page.locator('body').getAttribute('data-account')) throw Error('Registration failed')
    }
    for(const mode of widths) {
      const [width,height] = sizes[mode]
      await page.setViewportSize({width,height})
      for (const route of targets.length ? targets : ['/']) {
        await page.goto(route,{waitUntil:'domcontentloaded'})
        await page.evaluate(async()=>{ await document.fonts.ready; await Promise.all([...document.images].filter(i=>i.loading!=='lazy').map(i=>i.decode().catch(()=>null))) })
        await page.waitForTimeout(100)
        const name = (route==='/'?'home':route.replace(/[^A-Za-z0-9-]+/g,'-').replace(/^-/,'')).slice(0,56)
        const details = await page.evaluate(()=>{
          const width=document.documentElement.clientWidth
          const bad = [...document.querySelectorAll('body *')].filter(el=>{
            const r=el.getBoundingClientRect()
            return (r.left< -1 || r.right>width+1) && r.width>0 && !el.closest('.food-grid[data-picks],.ios-scroller,.scroll-x,.table-scroll,.message-table')
          }).slice(0,6).map(el=>el.tagName+'.'+String(el.className).slice(0,35))
          return {width:document.body.scrollWidth,height:document.body.scrollHeight,bad,missing:[...document.querySelectorAll('svg[data-lucide]')].map(s=>s.dataset.lucide).filter(k=>!window.RB_ICONS[k])}
        })
        if(details.width>width+1 || details.bad.length || details.missing.length) errors.push([mode, route,details])
        console.log(mode,route,details.width,details.height)
        if(screenshots) await page.screenshot({path:`${folder}/${mode}-${name}.png`,fullPage:process.env.RB_FULL==='1',animations:'disabled'})
        if(audit) {
          const report=await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa','wcag21a','wcag21aa']).analyze()
          if(report.violations.length) errors.push([mode,route,report.violations.map(v=>[v.id,v.nodes.slice(0,4).map(n=>[n.target,n.failureSummary])])])
        }
      }
    }
    if(useTestAccount) await page.evaluate(async()=>{await fetch('/logout',{method:'POST'})})
  } finally {await browser.close()}
  if(errors.length) {console.error(JSON.stringify(errors));process.exitCode=1}
}
run().catch(e=>{console.error(e);process.exitCode=1})
