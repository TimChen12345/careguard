import test from 'node:test'
import assert from 'node:assert/strict'
import { randomUUID } from 'node:crypto'
import { getPool, closePool } from '../lib/data/mysql.mjs'
import { hashPassword } from '../lib/auth/password.mjs'
const base = process.env.TEST_BASE_URL || 'http://localhost:3011'
test('HTTP authentication, permissions, password changes and session revocation', async () => {
 const id=randomUUID(), email=`${id}@example.test`, password='temporary-test-password'
 let cookie=''
 async function post(path, body, override={}) {
  return fetch(base+path,{method:'POST',headers:{'Content-Type':'application/json',Origin:base,Cookie:cookie,...override},body:JSON.stringify(body),redirect:'manual'})
 }
 try {
  await getPool().execute("INSERT INTO users(id,email,password_hash,role) VALUES(?,?,?,'member')",[id,email,hashPassword(password)])
  const query={table:'daily_motion_summary',filters:[],orders:[],limit:1}
  assert.equal((await post('/api/data',query)).status,401)
  assert.equal((await fetch(base+'/',{redirect:'manual'})).status,307)
  assert.equal((await post('/api/auth/login',{email,password:'wrong'})).status,401)
  assert.equal((await post('/api/auth/login',{email,password},{Origin:'https://example.invalid'})).status,500)
  const login=await post('/api/auth/login',{email,password})
  assert.equal(login.status,200)
  assert.match(login.headers.get('set-cookie'),/HttpOnly/i)
  cookie=login.headers.get('set-cookie').split(';')[0]
  assert.equal((await fetch(base+'/api/health',{headers:{Cookie:cookie}})).status,200)
  assert.equal((await post('/api/data',query)).status,200)
  assert.equal((await post('/api/data',{...query,table:'users'})).status,400)
  assert.equal((await fetch(base+'/admin/members',{headers:{Cookie:cookie},redirect:'manual'})).status,307)
  assert.equal((await post('/api/auth/password',{password:'new-test-password',currentPassword:'wrong'})).status,400)
  assert.equal((await post('/api/auth/password',{password:'new-test-password',currentPassword:password})).status,200)
  assert.equal((await post('/api/data',query)).status,401)
  const next=await post('/api/auth/login',{email,password:'new-test-password'})
  assert.equal(next.status,200)
  cookie=next.headers.get('set-cookie').split(';')[0]
  assert.equal((await post('/api/auth/logout',{})).status,200)
  assert.equal((await post('/api/data',query)).status,401)
  // Verify the configured admin can sign in without exposing credentials.
  if(process.env.SEED_ADMIN_EMAIL && process.env.SEED_ADMIN_PASSWORD) {
   const admin=await post('/api/auth/login',{email:process.env.SEED_ADMIN_EMAIL,password:process.env.SEED_ADMIN_PASSWORD})
   assert.equal(admin.status,200)
   cookie=admin.headers.get('set-cookie').split(';')[0]
   assert.equal((await fetch(base+'/admin/members',{headers:{Cookie:cookie}})).status,200)
   await post('/api/auth/logout',{})
  }
 } finally {
  await getPool().execute('DELETE FROM users WHERE id=?',[id])
  await getPool().execute('DELETE FROM login_attempts WHERE identity_hash=SHA2(?,256)',[email])
  await closePool()
 }
})
