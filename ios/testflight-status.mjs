// No third-party dependencies. Keep Apple credentials in the protected environment.
import { sign } from 'node:crypto'
import { setTimeout as delay } from 'node:timers/promises'

const app = '6850923112'
const version = '2.9.4'
const number = '3'
const release = process.env.RELEASE_BUILD_3 === 'true'
const groupName = 'Arby Internal'
const encode = obj => Buffer.from(JSON.stringify(obj)).toString('base64url')

function authorization() {
  const now = Math.floor(Date.now()/1000)
  const header = encode({alg:'ES256', kid:process.env.ASC_KEY_ID, typ:'JWT'})
  const data = encode({iss:process.env.ASC_ISSUER_ID, iat:now-10, exp:now+240, aud:'appstoreconnect-v1'})
  const message = header+'.'+data
  const signature = sign('sha256', Buffer.from(message), {
    key:process.env.ASC_PRIVATE_KEY, dsaEncoding:'ieee-p1363'
  })
  return 'Bearer '+message+'.'+signature.toString('base64url')
}

async function apple(path, method='GET', data) {
  if (!release && method !== 'GET') throw Error('Read-only check')
  const result = await fetch('https://api.appstoreconnect.apple.com/v1/'+path, {
    method, redirect:'error', signal:AbortSignal.timeout(15000),
    headers: {Authorization:authorization(), 'Content-Type':'application/json'},
    body:data ? JSON.stringify({data}) : undefined
  })
  if (result.status === 204) return
  const json = await result.json()
  if (!result.ok) {
    const codes = (json.errors || []).map(e=>String(e.code).replace(/[^A-Za-z0-9_.-]/g,'')).join(', ')
    throw Error('Apple '+method+' '+path.split('?')[0]+' returned '+result.status+' '+codes)
  }
  return json
}

function only(rows, label) {
  if (rows.length!==1 || !/^[0-9a-f-]{36}$/i.test(rows[0].id)) throw Error('Expected one matching '+label)
  return rows[0]
}

async function readBuild() {
  const result = await apple('builds?'+new URLSearchParams({
    'filter[app]':app, 'filter[version]':number, include:'preReleaseVersion,buildBetaDetail'
  }))
  const related = (b,key) => result.included?.find(x=>x.id===b.relationships?.[key]?.data?.id)?.attributes
  const row = only(result.data.filter(b=>{
    const v = related(b,'preReleaseVersion')
    return v?.version===version && v.platform==='IOS' && b.attributes.version===number
  }), 'Arby iOS build')
  const a = row.attributes
  const state = related(row,'buildBetaDetail')?.internalBuildState
  console.log('Arby Beta',version,'('+number+')',a.processingState,'Internal',state,'Non-exempt encryption',a.usesNonExemptEncryption ?? 'unset')
  if (a.processingState!=='VALID' || a.expired!==false || !state) throw Error('Build is not eligible')
  return {id:row.id, encryption:a.usesNonExemptEncryption, state}
}

async function main() {
  let build = await readBuild()
  const groups = await apple('apps/'+app+'/betaGroups?limit=200')
  const group = only(groups.data.filter(g=>g.attributes.isInternalGroup===true && g.attributes.name===groupName), 'internal group')
  const path = 'betaGroups/'+group.id+'/relationships/builds'
  const member = async () => {
    const links = await apple(path+'?limit=200')
    if (links.links?.next) throw Error('Check group pagination')
    const assigned = links.data.some(b=>b.type==='builds' && b.id===build.id)
    console.log(groupName,'assigned',assigned)
    return assigned
  }
  const assigned = await member()
  if (!release) return
  if (build.encryption===true) throw Error('Existing declaration conflicts with approval')
  if (build.encryption == null) {
    if (build.state!=='MISSING_EXPORT_COMPLIANCE') throw Error('Confirm the compliance state in App Store Connect')
    await apple('builds/'+build.id, 'PATCH', {
      type:'builds', id:build.id, attributes:{usesNonExemptEncryption:false}
    })
    console.log('Apple accepted compliance for build 3')
  }
  let added = assigned
  for (let count=0; count<12; count++) {
    await delay(4000)
    const current = await readBuild()
    if (current.id!==build.id || current.encryption!==false) throw Error('Verify build and declaration')
    if (current.state==='MISSING_EXPORT_COMPLIANCE') continue
    if (await member()) {
      if (current.state==='IN_BETA_TESTING') return
    } else if (!added && !group.attributes.hasAccessToAllBuilds && current.state==='READY_FOR_BETA_TESTING') {
      await apple(path,'POST',[{type:'builds',id:build.id}])
      console.log('Assigned build 3 to Arby Internal')
      added = true
    }
  }
  throw Error('Confirm internal tester availability in App Store Connect')
}

main().catch(error=>{
  console.error(error.message)
  process.exitCode=1
})
