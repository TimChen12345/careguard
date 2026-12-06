import test from 'node:test'
import assert from 'node:assert/strict'
import {createLiveDemoWindow,canSimulateLatest} from '../lib/demo/live-stream.mjs'
const user={id:'live-test',email:'test@example.test'}
test('each tick advances real sample time and slides the window without changing earlier points',()=>{
 const a=createLiveDemoWindow(user,'sleep',{now:new Date('2026-12-06T10:00:00Z')})
 const b=createLiveDemoWindow(user,'sleep',{now:new Date('2026-12-06T10:00:02Z')})
 assert.equal(a.length,60)
 assert.deepEqual(a.slice(1),b.slice(0,-1))
 assert.equal(b.at(-1).recorded_at,'2026-12-06T10:00:02.000Z')
 assert.equal(new Date(a.at(-1).recorded_at)-new Date(a[0].recorded_at),118000)
 assert(a.every(r=>r.is_sample&&r.generation_model==='live_demo_v1'&&r.in_bed))
 assert(a.every(r=>r.sleep_stage==='awake'))
 assert(new Set(a.map(r=>r.heart_rate)).size>1)
})
test('stream stays account scoped and never switches real device data into simulation',()=>{
 const now=new Date('2026-12-06T10:00:00Z')
 const a=createLiveDemoWindow(user,'imu',{now})
 const b=createLiveDemoWindow({id:'other'},'imu',{now})
 assert.notEqual(a[0].subject_id,b[0].subject_id)
 assert.notDeepEqual(a.map(r=>r.acc_x),b.map(r=>r.acc_x))
 assert(!canSimulateLatest([{recorded_at:now.toISOString(),heart_rate:70}]))
 assert(!canSimulateLatest([]))
 assert(canSimulateLatest([{is_sample:true,source_type:'synthetic'}]))
})
test('database pool is shared across module reloads instead of leaking on hot updates',async()=>{
 const previous={database:process.env.MYSQL_DATABASE,user:process.env.MYSQL_USER}
 process.env.MYSQL_DATABASE||='pool_test'
 process.env.MYSQL_USER||='pool_test'
 const first=await import('../lib/data/mysql.mjs?pool-test-first')
 const second=await import('../lib/data/mysql.mjs?pool-test-second')
 try { assert.equal(first.getPool(),second.getPool()) }
 finally {
  await first.closePool()
  if(previous.database===undefined)delete process.env.MYSQL_DATABASE;else process.env.MYSQL_DATABASE=previous.database
  if(previous.user===undefined)delete process.env.MYSQL_USER;else process.env.MYSQL_USER=previous.user
 }
})
