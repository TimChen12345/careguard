import test from 'node:test'
import assert from 'node:assert/strict'
import { randomUUID } from 'node:crypto'
import { getPool, closePool, importRows, createClient, executeQuery } from '../lib/data/mysql.mjs'
import { hashPassword, verifyPassword } from '../lib/auth/password.mjs'
import { parseCsv } from '../scripts/import-data.mjs'

test('MySQL storage, password validation and data boundaries', async () => {
 const subject = `test-${randomUUID()}`, userId=randomUUID(), email=`${userId}@example.test`
 try {
  await getPool().execute("INSERT INTO users(id,email,password_hash,role) VALUES(?,?,?,'member')",[userId,email,hashPassword('test-password-123')])
  const [users]=await getPool().execute('SELECT password_hash FROM users WHERE id=?',[userId])
  assert(verifyPassword('test-password-123',users[0].password_hash))
  assert(!verifyPassword('wrong',users[0].password_hash))
  assert.throws(()=>hashPassword('short'))
  const row={subject_id:subject,date:'2026-11-01',steps:1234,result:{quality:'ready'}}
  await importRows('daily_motion_summary',[row,{...row,date:'2026-12-01',steps:7}],userId)
  await importRows('daily_motion_summary',[{...row,steps:5678}],userId)
  const result=await createClient({id:userId}).from('daily_motion_summary').select('*').eq('subject_id',subject).gte('date','2026-11-01').lt('date','2026-12-01').order('date').range(0,9)
  assert.equal(result.error,null)
  assert.equal(result.data.length,1)
  assert.equal(result.data[0].steps,5678)
  assert.deepEqual(result.data[0].result,{quality:'ready'})
  const selected=await createClient({id:userId}).from('daily_motion_summary').select('date,steps').eq('subject_id',subject).order('date',{ascending:false}).limit(1).maybeSingle()
  assert.deepEqual(selected.data,{date:'2026-12-01',steps:7})
  assert((await executeQuery({table:'users',filters:[],orders:[]},{id:userId})).error)
  assert((await executeQuery({table:'daily_motion_summary',filters:[["x') OR 1=1 --",'=',subject]],orders:[]},{id:userId})).error)
  assert((await executeQuery({table:'daily_motion_summary',filters:[],orders:[],limit:-1},{id:userId})).error)
  await assert.rejects(importRows('daily_motion_summary',[{subject_id:subject}],userId),/Missing key/)
  await getPool().execute('INSERT INTO sessions(token_hash,user_id,expires_at) VALUES(?,?,DATE_ADD(UTC_TIMESTAMP(),INTERVAL 1 DAY))',['a'.repeat(64),userId])
  await getPool().execute('DELETE FROM users WHERE id=?',[userId])
  const [sessions]=await getPool().execute('SELECT * FROM sessions WHERE user_id=?',[userId])
  assert.equal(sessions.length,0)
  assert.deepEqual(parseCsv('date,steps,note\n2026-11-01,123,"a,b"\n'),[{date:'2026-11-01',steps:123,note:'a,b'}])
 } finally {
  await getPool().execute("DELETE FROM records WHERE JSON_UNQUOTE(JSON_EXTRACT(document,'$.subject_id'))=?",[subject])
  await getPool().execute('DELETE FROM users WHERE id=?',[userId])
  await closePool()
 }
})
