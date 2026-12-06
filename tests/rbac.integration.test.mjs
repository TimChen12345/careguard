import test from 'node:test'
import assert from 'node:assert/strict'
import { randomUUID } from 'node:crypto'
import { getPool, closePool, importRows, executeQuery } from '../lib/data/mysql.mjs'
import { hashPassword } from '../lib/auth/password.mjs'
import { monitoringIdentity } from '../lib/auth/identity.mjs'
import { reportDateKey } from '../src/utils/reportTime.mjs'
import { buildOlderAdultDemo } from '../lib/demo/older-adult.mjs'
const base=process.env.TEST_BASE_URL || 'http://localhost:3011'

test('two accounts, including admin, cannot cross-read health data or public exports', async () => {
 const users=['admin','member'].map(role=>({id:randomUUID(),role,password:'rbac-test-password'}))
 let cookies=[]
 const post=(cookie,body)=>fetch(base+'/api/data',{method:'POST',headers:{'Content-Type':'application/json',Origin:base,Cookie:cookie},body:JSON.stringify(body)})
 try {
  for(const user of users) {
   user.email=`${user.id}@example.test`
   await getPool().execute('INSERT INTO users(id,email,password_hash,role) VALUES(?,?,?,?)',[user.id,user.email,hashPassword(user.password),user.role])
   user.identity=monitoringIdentity(user)
   const shared={subject_id:'shared-id',date:'2026-12-01',steps:user.role==='admin'?1234:5678}
   await importRows('daily_motion_summary',[shared],user.id)
   await importRows('imu_vitals_live',[{subject_id:user.identity.subjectId,recorded_at:'2026-12-06T00:00:00Z',label:'SITTING'}],user.id)
   await importRows('sleep_vitals_live',[{device_id:user.identity.deviceId,recorded_at:'2026-12-06T00:00:00Z',heart_rate:64}],user.id)
   const login=await fetch(base+'/api/auth/login',{method:'POST',headers:{'Content-Type':'application/json',Origin:base},body:JSON.stringify({email:user.email,password:user.password})})
   assert.equal(login.status,200)
   cookies.push(login.headers.get('set-cookie').split(';')[0])
  }
  for(let i=0;i<2;i++) {
   const own=users[i],other=users[1-i],cookie=cookies[i]
   // Even caller-supplied owner IDs, wildcard projections and no filters stay scoped.
   const response=await post(cookie,{table:'daily_motion_summary',filters:[],orders:[],columns:'*',owner_user_id:other.id,userId:other.id,role:'admin'})
   assert.equal(response.status,200)
   const result=await response.json()
   assert.equal(result.data.length,1)
   assert.equal(result.data[0].steps,i===0?1234:5678)
   const filtered=await post(cookie,{table:'daily_motion_summary',filters:[['steps','=',i===0?5678:1234]],orders:[]})
   assert.deepEqual((await filtered.json()).data,[])
   for(const [path,param,foreign] of [['imu-vitals-live','subjectId',other.identity.subjectId],['sleep-vitals-live','deviceId',other.identity.deviceId]]) {
    const local=await fetch(`${base}/api/${path}`,{headers:{Cookie:cookie}})
    assert.equal((await local.json()).length,1)
    const foreignResponse=await fetch(`${base}/api/${path}?${param}=${encodeURIComponent(foreign)}`,{headers:{Cookie:cookie}})
    assert.deepEqual(await foreignResponse.json(),[])
   }
   assert.equal((await post(cookie,{table:'imu_stride_samples',filters:[],orders:[]})).status,403)
   const forgedScore=await fetch(`${base}/api/imu-score?date=2026-12-05&userId=${other.id}&subjectId=${other.identity.subjectId}`,{headers:{Cookie:cookie}})
   assert.equal(forgedScore.status,200)
   const scopedScore=await forgedScore.json()
   assert.equal(scopedScore.score,null)
   assert(scopedScore.metrics.every(metric=>metric.current===null))
  }
  assert((await executeQuery({table:'daily_motion_summary',filters:[],orders:[]})).error)
  await assert.rejects(importRows('daily_motion_summary',[]),/owner/)
  for(const path of ['/data/daily_sleep_summary.csv','/data/sleep-report.json','/data/generated_imu_opensim_moco_august_2026.csv']) assert.equal((await fetch(base+path)).status,404)
 } finally {
  for(const user of users) {
   await getPool().execute('DELETE FROM users WHERE id=?',[user.id])
   await getPool().execute('DELETE FROM login_attempts WHERE identity_hash=SHA2(?,256)',[user.email || ''])
  }
  await closePool()
 }
})

test('older-adult demo has consistent dates, sleep and activity instead of arbitrary noise', () => {
 const now=new Date('2026-12-06T09:00:00Z')
 const user={id:'demo-a',email:'a@example.test'}
 const {data}=buildOlderAdultDemo(user,now)
 assert.equal(data.daily_sleep_summary.length,67)
 assert.equal(data.daily_motion_summary.length,67)
 assert.equal(data.sleep_vitals_live.length,60)
 for(const row of data.daily_sleep_summary) {
  const timeInBed=(new Date(row.session_end)-new Date(row.session_start))/60000
  assert(row.sleep_duration_min<=timeInBed)
  assert(row.sleep_duration_min>=420 && row.sleep_duration_min<=540)
  assert(Math.abs(row.sleep_efficiency-row.sleep_duration_min/timeInBed*100)<.01)
  assert(new Date(row.session_end)<=now)
 }
 const rows=data.imu_motion_records
 assert(rows.every(row=>new Date(row.recorded_at)<=now))
 assert(rows.some(row=>row.activity==='walking'))
 assert(rows.some(row=>row.activity==='sleep'))
 for(const day of data.daily_motion_summary.filter(row=>row.date.startsWith('2026-12'))) {
  const raw=rows.filter(row=>reportDateKey(row.recorded_at)===day.date)
  assert.equal(day.steps,raw.reduce((sum,row)=>sum+row.sensor_position_offset_y_m,0))
  assert.equal(day.records,raw.length)
 }
 const other=buildOlderAdultDemo({id:'demo-b',email:'b@example.test'},now)
 assert.notEqual(other.identity.subjectId,data.imu_motion_records[0].subject_id)
})
