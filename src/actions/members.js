'use server'
import { seedDemoForUser } from '../../lib/demo/older-adult.mjs'
import { randomUUID } from 'node:crypto'
import { revalidatePath } from 'next/cache'
import { requireUser } from '../../lib/auth/server'
import { getPool } from '../../lib/data/mysql.mjs'
import { hashPassword } from '../../lib/auth/password.mjs'
export async function listMembers() {
 await requireUser(true)
 const [rows] = await getPool().execute("SELECT id,email,full_name,role,created_at FROM users WHERE role='member' ORDER BY created_at DESC")
 return rows
}
export async function createMember({email,password,fullName}) {
 await requireUser(true)
 try {
  const normalized = String(email || '').trim().toLowerCase()
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(normalized)) return {error:'A valid email is required.'}
  const id = randomUUID()
  await getPool().execute("INSERT INTO users(id,email,password_hash,full_name,role) VALUES(?,?,?,?,'member')",[id,normalized,hashPassword(password),fullName || null])
  try { await seedDemoForUser({id,email:normalized,full_name:fullName}) }
  catch(error) { await getPool().execute('DELETE FROM users WHERE id=?',[id]); throw error }
  revalidatePath('/admin/members')
  return {success:true,member:{id,email:normalized,full_name:fullName || null,temporaryPassword:password}}
 } catch(e) { return {error:e.code === 'ER_DUP_ENTRY' ? 'Email already exists.' : 'Unable to create member. Check password length (8–1024 characters) and database availability.'} }
}
export async function removeMember(userId) {
 const user = await requireUser(true)
 if (!userId || userId === user.id) return {error:'Cannot remove this account.'}
 const [result] = await getPool().execute("DELETE FROM users WHERE id=? AND role='member'",[userId])
 if (!result.affectedRows) return {error:'Member not found or account is an administrator.'}
 revalidatePath('/admin/members')
 return {success:true}
}
