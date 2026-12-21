/* Generate and independently decode the exact beta URL. No external QR service. */
const QRCode = require('qrcode')
const decode = require('jsqr')
const sharp = require('sharp')
const assert = require('node:assert/strict')
const {execFileSync}=require('node:child_process')
const fs = require('node:fs')
const url='https://rb2-preview---arby-7om57xrfla-uc.a.run.app/'
;(async()=>{
  const image=await QRCode.toBuffer(url,{scale:9,margin:4,errorCorrectionLevel:'Q',color:{dark:'#173b2fff',light:'#ffffffff'}})
  const {data,info}=await sharp(image).ensureAlpha().raw().toBuffer({resolveWithObject:true})
  assert.equal(decode(new Uint8ClampedArray(data),info.width,info.height)?.data,url)
  fs.writeFileSync('docs/launch/phone-test.png',image)
  console.log('Phone QR verified against the isolated beta URL')
  const local=process.platform==='win32'?'.venv/Scripts/python.exe':'.venv/bin/python'
  execFileSync(fs.existsSync(local)?local:process.platform==='win32'?'python':'python3',
    ['-X','utf8','tools/build-owner.py',url],{stdio:'inherit'})
})().catch(error=>{console.error(error);process.exitCode=1})
