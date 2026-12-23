// Protected runner only. The sole mutation adds one processed build to Arby Internal.
import { sign } from 'node:crypto'
import { setTimeout as delay } from 'node:timers/promises'
import { pathToFileURL } from 'node:url'

const app = '6850923112'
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

async function apple(path, buildId) {
  const method = buildId ? 'POST' : 'GET'
  const result = await fetch('https://api.appstoreconnect.apple.com/v1/'+path, {
    method, redirect:'error', signal:AbortSignal.timeout(15000),
    headers:{Authorization:authorization(), 'Content-Type':'application/json'},
    body:buildId ? JSON.stringify({data:[{type:'builds',id:buildId}]}) : undefined
  })
  if (!result.ok) {
    throw Object.assign(Error('Apple '+method+' '+path.split('?')[0]+' returned '+result.status),
                        {status:result.status})
  }
  return result.status === 204 ? null : result.json()
}

function only(rows, label) {
  if (rows.length!==1 || !/^[0-9a-f-]{36}$/i.test(rows[0].id)) throw Error('Expected one matching '+label)
  return rows[0]
}

async function readBuild(request, version, number) {
  const result = await request('builds?'+new URLSearchParams({
    'filter[app]':app, 'filter[version]':number, include:'preReleaseVersion,buildBetaDetail'
  }))
  const related = (b,key) => result.included?.find(x=>x.id===b.relationships?.[key]?.data?.id)?.attributes
  const rows = result.data.filter(b=>{
    const v = related(b,'preReleaseVersion')
    return v?.version===version && v.platform==='IOS' && b.attributes.version===number
  })
  if (result.links?.next) throw Error('Check build pagination')
  if (!rows.length) return null
  const row = only(rows, 'Arby iOS build')
  const a = row.attributes
  const state = related(row,'buildBetaDetail')?.internalBuildState
  console.log('Arby Beta',version,'('+number+')',a.processingState,'Internal',state,'Non-exempt encryption',a.usesNonExemptEncryption ?? 'unset')
  if (a.processingState==='PROCESSING') return null
  if (a.processingState!=='VALID' || a.expired!==false) throw Error('Build is not eligible')
  return {id:row.id, state, encryption:a.usesNonExemptEncryption}
}

export async function checkInternal({version, number, distribute=false, request=apple, wait=delay, attempts=60}) {
  if (!/^\d+\.\d+\.\d+$/.test(version ?? '') || !/^[1-9]\d*$/.test(number ?? '')) {
    throw Error('Check the release version and build number')
  }
  // Short App Store Connect outages can happen while processing. Only retry reads.
  const read = async path => {
    for (let retry=0; ; retry++) {
      try {
        return await request(path)
      } catch (error) {
        if (retry>=2 || !([429,500,502,503,504].includes(error.status) ||
            ['TimeoutError','TypeError'].includes(error.name))) throw error
        await wait(15000 * (retry+1))
      }
    }
  }
  let submitted = false
  let buildId, groupId
  for (let i=0; i<(distribute ? attempts : 1); i++) {
    if (i) await wait(15000)
    const build = await readBuild(read, version, number)
    if (!build) {
      console.log('Waiting for Apple to process this build')
      continue
    }
    if (buildId && build.id!==buildId) throw Error('Build identity changed')
    buildId = build.id
    const groups = await read('apps/'+app+'/betaGroups?limit=200')
    if (groups.links?.next) throw Error('Check group pagination')
    const group = only(groups.data.filter(g=>g.attributes.isInternalGroup===true &&
      g.attributes.name===groupName), 'internal group')
    if (groupId && group.id!==groupId) throw Error('Group identity changed')
    groupId = group.id
    const path = 'betaGroups/'+group.id+'/relationships/builds'
    const links = await read(path+'?limit=200')
    if (links.links?.next) throw Error('Check group build pagination')
    const assigned = links.data.some(b=>b.type==='builds' && b.id===build.id)
    console.log(groupName,'assigned',assigned)
    if (build.encryption!==false || build.state==='MISSING_EXPORT_COMPLIANCE') {
      throw Error('Check export compliance for this build in App Store Connect. No declaration submitted.')
    }
    if (assigned && build.state==='IN_BETA_TESTING') return
    if (!distribute) break
    if (assigned || submitted || group.attributes.hasAccessToAllBuilds) continue
    if (!['READY_FOR_BETA_TESTING','IN_BETA_TESTING'].includes(build.state)) continue
    // Never blindly repeat a POST after an ambiguous timeout or conflict.
    submitted = true
    try {
      await request(path, build.id)
      console.log('Requested assignment to',groupName)
    } catch (error) {
      if (![409,500,502,503,504].includes(error.status) &&
          !['TimeoutError','TypeError'].includes(error.name)) throw error
      console.log('Assignment uncertain. Checking membership again.')
    }
  }
  throw Error('Internal testing is not confirmed. Recheck this build without uploading again.')
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const distribute = process.argv[2] === '--distribute'
  if (distribute && (process.env.GITHUB_REF!=='refs/heads/main' ||
      process.env.GITHUB_REPOSITORY!=='alexisfortini/arby' ||
      process.env.GITHUB_ACTOR!=='alexisfortini' || process.env.GITHUB_TRIGGERING_ACTOR!=='alexisfortini')) {
    throw Error('Internal distribution requires the repository owner on main')
  }
  checkInternal({version:process.env.IOS_VERSION, number:process.env.BUILD_NUMBER, distribute})
    .catch(error=>{console.error(error.message);process.exitCode=1})
}
