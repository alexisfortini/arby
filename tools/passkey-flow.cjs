// Use only Chromium's in-memory virtual authenticator and a new dummy kitchen.
const crypto = require('node:crypto')
require('./flow.cjs')('Passkey creation, password recovery, sign-in and revocation',async({assert,page,context,nav,q,button,visit,post,shot})=>{
  const cdp = await context.newCDPSession(page)
  await cdp.send('WebAuthn.enable')
  const {authenticatorId}=await cdp.send('WebAuthn.addVirtualAuthenticator',{options:{
    protocol:'ctap2',transport:'internal',hasResidentKey:true,hasUserVerification:true,
    automaticPresenceSimulation:true,isUserVerified:true
  }})
  const original=crypto.randomBytes(22).toString('hex')
  const password=crypto.randomBytes(22).toString('hex')
  try {
    await visit('/register')
    const email = 'device-'+crypto.randomBytes(7).toString('hex')+'@example.test'
    await q('#email').fill(email)
    await q('#password').fill(original)
    await nav(()=>button('Create account').click())
    const identity=await q('body').getAttribute('data-account')
    await visit('/settings/security')
    await q('#passkeyName').fill('QA device')
    await q('#passkeyPassword').fill(original)
    await nav(()=>q('#registerPasskey').click())
    assert.equal(await q('form[action*="/passkey/remove"]').count(),1)
    await shot('registered-key')
    // Headless browsers have no password-manager picker. Hold its request until
    // the test chooses a passkey, then sign with the real virtual authenticator.
    await page.addInitScript(()=>{
      PublicKeyCredential.isConditionalMediationAvailable = async()=>true
      const get = navigator.credentials.get.bind(navigator.credentials)
      navigator.credentials.get = request=>{
        if(request.mediation !== 'conditional') {
          if(window.choosePasskey) throw Error('Autofill was not cancelled')
          return get(request)
        }
        return new Promise((resolve,reject)=>{
          request.signal.addEventListener('abort',()=>{
            delete window.choosePasskey
            reject(new DOMException('Cancelled','AbortError'))
          })
          window.choosePasskey=()=>resolve(get({publicKey:request.publicKey}))
        })
      }
    })
    const ready = async()=>{
      await page.waitForFunction(()=>!!window.choosePasskey)
      assert.equal(await q('#email').getAttribute('autocomplete'),'username webauthn')
      assert.equal(await q('#passkeyStatus').textContent(),'')
      assert.equal(await q('#loginPasskey').isEnabled(),true)
    }
    await visit('/settings')
    await nav(()=>q('main form[action="/logout"] button').click())
    await visit('/pantry')
    assert.equal(new URL(page.url()).pathname,'/login')
    await ready()
    await nav(()=>q('a[href="/forgot-password"]').click())
    await shot('passkey-recovery')
    await nav(()=>q('#recoverPasskey').click())
    assert.equal(new URL(page.url()).pathname,'/reset-password')
    assert.equal(await q('body').getAttribute('data-account'),'')
    assert.equal(await q('input[name=account]').inputValue(),identity)
    await shot('passkey-password')
    await q('#new-password').fill(password)
    await q('#confirm-password').fill(password)
    await nav(()=>button('Save new password').click())
    assert.equal(new URL(page.url()).pathname,'/login')
    assert.equal(await q('body').getAttribute('data-account'),'')
    const logout = async()=>{
      await visit('/settings')
      await nav(()=>q('main form[action="/logout"] button').click())
    }
    await visit('/login?next=/pantry')
    await ready()
    await q('#email').fill(email)
    await q('#password').fill(password)
    await nav(()=>button('Sign in').click())
    assert.equal(await q('body').getAttribute('data-account'),identity)
    await logout()
    await visit('/login?next=/pantry')
    await ready()
    await q('#remember').uncheck()
    await nav(()=>page.evaluate(()=>window.choosePasskey()))
    assert.equal(await q('body').getAttribute('data-account'),identity)
    assert.equal(new URL(page.url()).pathname,'/pantry')
    assert.equal((await context.cookies()).some(c=>c.name==='remember_token'),false)
    await logout()
    await visit('/login?next=/pantry')
    await ready()
    await nav(()=>q('#loginPasskey').click())
    assert.equal(await q('body').getAttribute('data-account'),identity)
    assert.equal(new URL(page.url()).pathname,'/pantry')
    await post('/api/kitchen/pantry',{text:'Oranges'})
    await visit('/pantry')
    assert.equal(await q('.pantry-row').count(),1)
    await visit('/settings/security')
    await q('summary').filter({hasText:'QA device'}).click()
    await q('form[action*="/passkey/remove"] [name=password]').fill(password)
    await nav(()=>button('Remove passkey').click())
    assert.equal(await q('form[action*="/passkey/remove"]').count(),0)
    await visit('/settings?tab=account')
    await q('summary').filter({hasText:'Delete account'}).click()
    const deletion=q('form[action="/settings/account/delete"]')
    await deletion.locator('[name=current_password]').fill(password)
    await deletion.locator('[name=confirmation]').fill('DELETE')
    page.once('dialog',d=>d.accept())
    await nav(()=>button('Permanently delete account').click())
    assert.equal(await q('body').getAttribute('data-account'),'')
  } finally {
    await cdp.send('WebAuthn.removeVirtualAuthenticator',{authenticatorId})
    await cdp.send('WebAuthn.disable')
  }
},{public:true,local:true,localhost:true})
