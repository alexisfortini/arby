// No credentials, uploads or network. Each state transition is an Apple API fixture.
import assert from 'node:assert/strict'
import test from 'node:test'
import { checkInternal } from './testflight-status.mjs'

const buildId = '12345678-abcd-1234-1234-aaaaaaaaaaaa'
const internalId = '11111111-abcd-1234-1234-bbbbbbbbbbbb'
const target = 'betaGroups/'+internalId+'/relationships/builds'
const ready = 'READY_FOR_BETA_TESTING'
const testing = 'IN_BETA_TESTING'

function scenario(states, {automatic=false, noInternal=false, postError}={}) {
  let current, polls=0
  const writes = []
  const request = async (path, id) => {
    if (id) {
      writes.push({path, id})
      if (postError) throw postError
      return null
    }
    if (path.startsWith('builds?')) {
      current = states[Math.min(polls++, states.length-1)]
      const params = new URLSearchParams(path.split('?')[1])
      assert.equal(params.get('filter[app]'), '6850923112')
      assert.equal(params.get('filter[version]'), '3')
      if (!current) return {data:[]}
      const {phase='VALID', expired=false, encryption=false, version='2.9.4',
             state=ready, platform='IOS'} = current
      return {data:[{
        id:current.id ?? buildId, attributes:{version:'3',processingState:phase,expired,usesNonExemptEncryption:encryption},
        relationships:{preReleaseVersion:{data:{id:'version'}},buildBetaDetail:{data:{id:'details'}}}
      }],included:[{id:'version',attributes:{version,platform}},{id:'details',attributes:{internalBuildState:state}}]}
    }
    if (path==='apps/6850923112/betaGroups?limit=200') {
      const groups = [{id:buildId,attributes:{name:'Arby Internal',isInternalGroup:false}}]
      if (!noInternal) groups.push({id:internalId,attributes:{name:'Arby Internal',isInternalGroup:true,
                                                           hasAccessToAllBuilds:automatic}})
      return {data:groups}
    }
    assert.equal(path, target+'?limit=200')
    return {data:current.assigned ? [{type:'builds',id:buildId}] : []}
  }
  const run = (distribute=true) => checkInternal({request, distribute, version:'2.9.4',number:'3',
                                                attempts:states.length, wait:async()=>{}})
  return {run,writes}
}

test('wait for processing and confirm exact group membership and testing after just one POST', async()=>{
  const {run,writes}=scenario([null,{phase:'PROCESSING'}, {}, {}, {assigned:true}, {state:testing,assigned:true}])
  await run()
  assert.deepEqual(writes,[{path:target,id:buildId}])
})

test('retry temporary read failures without ever repeating an assignment',async()=>{
  const delays = []
  let reads = 0
  const simulate = status => checkInternal({
    version:'2.9.4', number:'3', wait:async ms=>{delays.push(ms)},
    request:async (path, id)=>{
      assert.equal(id,undefined)
      reads++
      throw Object.assign(new Error('GET unavailable'),{status})
    }
  })
  await assert.rejects(simulate(503),/GET unavailable/)
  assert.equal(reads,3)
  assert.deepEqual(delays,[15000,30000])
  await assert.rejects(simulate(403),/GET unavailable/)
  assert.equal(reads,4)
})

test('status mode never distributes, even when Apple is ready',async()=>{
  const {run,writes}=scenario([{}])
  await assert.rejects(run(false),/not confirmed/)
  assert.deepEqual(writes,[])
  await scenario([{state:testing,assigned:true}]).run(false)
})

test('never submit a compliance answer or distribute an ineligible build',async()=>{
  for (const build of [{phase:'INVALID'}, {expired:true}, {encryption:null}, {encryption:true},
      {state:'MISSING_EXPORT_COMPLIANCE'}, {platform:'TV_OS'}, {version:'2.9.5'}]) {
    const {run,writes}=scenario([build])
    await assert.rejects(run())
    assert.deepEqual(writes,[])
  }
  const external=scenario([{}], {noInternal:true})
  await assert.rejects(external.run(),/internal group/)
  assert.deepEqual(external.writes,[])
})

test('automatic distribution and previously assigned builds are read-only',async()=>{
  for (const automatic of [false,true]) {
    const {run,writes}=scenario([{assigned:!automatic},{state:testing,assigned:true}],{automatic})
    await run()
    assert.deepEqual(writes,[])
  }
})

test('recheck a conflict or indeterminate write without replaying the POST',async()=>{
  for (const postError of [Object.assign(new Error(),{status:409}),new DOMException('timeout','TimeoutError')]) {
    const {run,writes}=scenario([{}, {}, {state:testing,assigned:true}],{postError})
    await run()
    assert.deepEqual(writes,[{path:target,id:buildId}])
  }
  const forbidden = scenario([{},{}],{postError:Object.assign(new Error('forbidden'),{status:403})})
  await assert.rejects(forbidden.run(),/forbidden/)
  assert.equal(forbidden.writes.length,1)
})

test('fail if Apple never confirms testing or changes the selected build', async()=>{
  await assert.rejects(scenario([{assigned:true}]).run(),/not confirmed/)
  await assert.rejects(scenario([{state:testing}]).run(),/not confirmed/)
  await assert.rejects(scenario([{}, {id:internalId,assigned:true,state:testing}]).run(),/identity changed/)
})
