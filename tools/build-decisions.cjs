// Build the private offline review without a bundler or an external resource request.
const fs=require('node:fs')
const path=require('node:path')
const read=p=>fs.readFileSync(p,'utf8').replace(/\r\n?/g,'\n')
const studio='docs/launch/studio/'
if (!fs.existsSync(studio + 'questions.json')) {
  console.error('The optional owner workbook is local to the maintainer. For app setup, see DEVELOPMENT.md.')
  process.exit(1)
}
const load=name=>read(studio+name)
const asset=(name,type)=>{
  const data=type==='image/svg+xml'?Buffer.from(read(name)):fs.readFileSync(name)
  return 'data:'+type+';base64,'+data.toString('base64')
}
const font=file=>asset('app/web/static/vendor/'+file+'-latin-standard-normal.woff2','font/woff2')
const groups=JSON.parse(load('questions.json'))
const keys=new Set()
const images={}
for(const group of groups) {
  for(const [name] of group.images)images[name]=asset(studio+'previews/'+name+'.webp','image/webp')
  for(const [k,,,options] of group.items){
    if(keys.has(k)||!options.length)throw Error('Check '+k)
    keys.add(k)
  }
}
const css=load('studio.css').replace('__DM__',()=>font('dm-sans')).replace('__FRAUNCES__',()=>font('fraunces'))
const library=JSON.stringify({groups,images}).replaceAll('<','\\u003c')
const licenses=['dm-sans','fraunces'].map(f=>read('app/web/static/vendor/'+f+'-LICENSE.txt')).join('\n')
const result=load('template.html')
  .replaceAll('__MARK__',()=>asset('app/web/static/rb-mark.svg','image/svg+xml'))
  .replace('__CSS__',()=>css)
  .replace('__DATA__',()=>library)
  .replace('__JS__',()=>load('studio.js'))
  .replace('</head>',()=>'\n<!-- Included font licenses\n'+licenses.replaceAll('--','—')+'\n-->\n</head>')
const file=path.resolve(studio,'..','decisions.html')
fs.writeFileSync(file,result,'utf8')
console.log(keys.size+' questions, '+Object.keys(images).length+' screens, '+Math.ceil(fs.statSync(file).size/1024)+' KiB')
