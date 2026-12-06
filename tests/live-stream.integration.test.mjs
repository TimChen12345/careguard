import test from 'node:test'
import assert from 'node:assert/strict'
import {randomUUID} from 'node:crypto'
import {getPool,importRows,closePool} from '../lib/data/mysql.mjs'
import {hashPassword} from '../lib/auth/password.mjs'
import {monitoringIdentity} from '../lib/auth/identity.mjs'
const base=process.env.TEST_BASE_URL||'http://localhost:3011'
test('authenticated live APIs advance the demo window without modifying stored history',async()=>{
 const user={id:randomUUID()},password='live-stream-test-password'
 user.email=`${user.id}@example.test`
 const identity=monitoringIdentity(user)
 try {
  await getPool().execute("INSERT INTO users(id,email,password_hash,role) VALUES(?,?,?,'member')",[user.id,user.email,hashPassword(password)])
  const common={subject_id:identity.subjectId,is_sample:true,source_type:'synthetic',generation_model:'older_adult_routine_v2',recorded_at:'2026-12-01T00:00:00.000Z'}
  await importRows('imu_vitals_live',[common],user.id)
  await importRows('sleep_vitals_live',[{...common,device_id:identity.deviceId,heart_rate:64}],user.id)
  const login=await fetch(base+'/api/auth/login',{method:'POST',headers:{'Content-Type':'application/json',Origin:base},body:JSON.stringify({email:user.email,password})})
  assert.equal(login.status,200)
  const headers={Cookie:login.headers.get('set-cookie').split(';')[0]}
  const first={}
  for(const kind of ['sleep','imu']) {
   const response=await fetch(`${base}/api/${kind}-vitals-live`,{headers})
   assert.equal(response.status,200)
   first[kind]=await response.json()
   assert.equal(first[kind].length,60)
   assert(first[kind].every(row=>row.subject_id===identity.subjectId&&row.generation_model==='live_demo_v1'))
  }
  await new Promise(resolve=>setTimeout(resolve,2200))
  for(const kind of ['sleep','imu']) {
   const next=await fetch(`${base}/api/${kind}-vitals-live`,{headers}).then(r=>r.json())
   assert.equal(next.length,60)
   assert(next[0].recorded_at>first[kind][0].recorded_at)
   assert(Math.abs(Date.now()-new Date(next[0].recorded_at).getTime())<5000)
   const historical=await fetch(`${base}/api/${kind}-vitals-live?mode=history`,{headers}).then(r=>r.json())
   assert.equal(historical.length,1)
   assert.equal(historical[0].recorded_at,common.recorded_at)
   const param=kind==='sleep'?'deviceId':'subjectId'
   const foreign=await fetch(`${base}/api/${kind}-vitals-live?${param}=someone-else`,{headers}).then(r=>r.json())
   assert.deepEqual(foreign,[])
  }
  const [counts]=await getPool().execute('SELECT COUNT(*) AS count FROM records WHERE owner_user_id=?',[user.id])
  assert.equal(counts[0].count,2)
 } finally {
  await getPool().execute('DELETE FROM users WHERE id=?',[user.id])
  await getPool().execute('DELETE FROM login_attempts WHERE identity_hash=SHA2(?,256)',[user.email])
  await closePool()
 }
})
