import { NextResponse } from 'next/server'
import { cookies } from 'next/headers'
import { randomBytes, createHash } from 'node:crypto'
import { getPool } from '../../../../lib/data/mysql.mjs'
import { hashPassword, verifyPassword } from '../../../../lib/auth/password.mjs'
import { cookieName, tokenHash, requireUser, checkOrigin } from '../../../../lib/auth/server'
export const runtime = 'nodejs'
export async function POST(request, {params}) {
 try {
  checkOrigin(request)
  const {action} = await params
  const body = await request.json()
  const store = await cookies()
  if (action === 'login') {
   const email = String(body.email || '').trim().toLowerCase()
   const identity = createHash('sha256').update(email).digest('hex')
   const db = getPool()
   await db.execute('INSERT INTO login_attempts(identity_hash,attempts,window_start) VALUES(?,1,UTC_TIMESTAMP()) ON DUPLICATE KEY UPDATE attempts=IF(window_start<UTC_TIMESTAMP()-INTERVAL 15 MINUTE,1,attempts+1), window_start=IF(window_start<UTC_TIMESTAMP()-INTERVAL 15 MINUTE,UTC_TIMESTAMP(),window_start)', [identity])
   const [attempts] = await db.execute('SELECT attempts FROM login_attempts WHERE identity_hash=?', [identity])
   if (attempts[0].attempts > 10) return NextResponse.json({error: 'Too many attempts. Try again in 15 minutes.'}, {status:429})
   const [rows] = await db.execute('SELECT * FROM users WHERE email=?', [email])
   // Use a valid dummy hash to keep unknown-user and wrong-password checks comparable.
   const hash = rows[0]?.password_hash || hashPassword('invalid-password')
   const valid = verifyPassword(body.password, hash)
   if (!rows[0] || !valid) return NextResponse.json({error:'Invalid email or password'}, {status:401})
   const token = randomBytes(32).toString('hex')
   const old = store.get(cookieName)?.value
   if (old) await db.execute('DELETE FROM sessions WHERE token_hash=?', [tokenHash(old)])
   await db.execute('INSERT INTO sessions(token_hash,user_id,expires_at) VALUES(?,?,DATE_ADD(UTC_TIMESTAMP(),INTERVAL 7 DAY))', [tokenHash(token),rows[0].id])
   await db.execute('DELETE FROM login_attempts WHERE identity_hash=?', [identity])
   store.set(cookieName,token,{httpOnly:true,sameSite:'lax',secure:process.env.COOKIE_SECURE === 'true',path:'/',maxAge:604800})
  } else if (action === 'logout') {
   const token = store.get(cookieName)?.value
   if (token) await getPool().execute('DELETE FROM sessions WHERE token_hash=?', [tokenHash(token)])
   store.delete(cookieName)
  } else if (action === 'password') {
   const user = await requireUser()
   const [rows] = await getPool().execute('SELECT password_hash FROM users WHERE id=?', [user.id])
   if (!verifyPassword(body.currentPassword, rows[0].password_hash)) return NextResponse.json({error:'Current password is incorrect'}, {status:400})
   await getPool().execute('UPDATE users SET password_hash=? WHERE id=?', [hashPassword(body.password),user.id])
   await getPool().execute('DELETE FROM sessions WHERE user_id=?', [user.id])
   store.delete(cookieName)
  } else return NextResponse.json({error:'Unknown action'}, {status:404})
  return NextResponse.json({error:null})
 } catch(error) {
  console.error('Authentication request failed:', error.message)
  return NextResponse.json({error: error.message === 'Not authenticated' ? error.message : 'Authentication failed. Check the database configuration or server logs.'},{status:500})
 }
}
