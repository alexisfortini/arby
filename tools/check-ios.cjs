/* Static checks available on Windows. A real Xcode build and device tests remain essential. */
const fs = require('node:fs')
const path = require('node:path')
const assert = require('node:assert/strict')
const {spawnSync} = require('node:child_process')
const {registerDynamicLanguage, parse} = require('@ast-grep/napi')
const {XcodeProject} = require('@bacons/xcode')
registerDynamicLanguage({swift:require('@ast-grep/lang-swift')})
const project = XcodeProject.open('ios/RBKitchen.xcodeproj/project.pbxproj')
const targets = Object.fromEntries(project.rootObject.props.targets.map(t=>[t.props.name,t]))
assert.deepEqual(Object.keys(targets).sort(),['RBKitchen','RBShare','RBTests'])
assert.equal(targets.RBKitchen.props.dependencies[0].props.target.props.name,'RBShare')
assert.equal(targets.RBTests.props.dependencies[0].props.target.props.name,'RBKitchen')
const referenced=new Set()
function scan(group,folder) {
  for(const object of group.props.children) {
    if(object.props.name==='Products') continue
    const file=path.join(folder,object.props.path)
    assert.ok(fs.existsSync(file),'Missing file '+file)
    if(object.props.children) scan(object,file)
    else referenced.add(file)
  }
}
scan(project.rootObject.props.mainGroup,'ios')
const sources=new Set()
for(const [name,t] of Object.entries(targets)){
  const phases=t.props.buildPhases
  const list=phases.flatMap(p=>p.props.files.map(f=>f.props.fileRef.props.path))
  assert.equal(new Set(list).size,list.length)
  if(name!=='RBTests') assert.ok(list.includes('PrivacyInfo.xcprivacy')&&list.includes('KitchenFiles.swift'))
  if(name==='RBKitchen') assert.ok(list.includes('RBShare.appex')&&list.includes('Assets.xcassets'))
  if(name==='RBShare')assert.ok(!list.includes('StoreLab.swift'))
  for(const f of list.filter(f=>f.endsWith('.swift'))) sources.add(f)
  console.log(name,list.join(', '))
}
function sourceForMode(code,debug) {
  // Parse both branches of the app's build flag. Conditional compilation
  // inside a Swift switch body is outside tree-sitter's generic grammar.
  let include=true
  const branch=code.split('\n').map(line=>{
    if(line.trim()==='#if DEBUG'){include=debug;return ''}
    if(line.trim()==='#else'){ include=!include;return '' }
    if(line.trim()==='#endif'){include=true;return ''}
    return include?line:''
  }).join('\n')
  if(!debug) assert(!branch.includes('product.purchase(') && !branch.includes('RBStoreLab/'))
  return branch
}
for(const f of fs.readdirSync('ios',{recursive:true}).filter(f=>f.endsWith('.swift')&&!f.startsWith('build'))){
  assert(referenced.has(path.join('ios',f)),f+' missing from project')
  assert(sources.has(path.basename(f)),f+' missing from sources')
  const code=fs.readFileSync(path.join('ios',f),'utf8')
  for(const debug of [true,false]){
    const tree=parse('swift',sourceForMode(code,debug))
    const errors=tree.root().findAll({rule:{kind:'ERROR'}})
    if(errors.length) throw Error(JSON.stringify([f,{debug},errors.map(e=>[e.range().start.line+1,e.text().slice(0,80)])]))
  }
}
console.log('Swift grammar checked in Debug and Release')
const python=process.platform==='win32'&&fs.existsSync('.venv/Scripts/python.exe')?'.venv/Scripts/python.exe':process.platform==='win32'?'python':'python3'
const result=spawnSync(python,['tools/check_ios_files.py'],{stdio:'inherit'})
if(result.error) throw result.error
process.exitCode=result.status||0
