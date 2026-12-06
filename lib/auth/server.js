import { cookies } from 'next/headers'
import { createHash } from 'node:crypto'
import { getPool } from '../data/mysql.mjs'
export const cookieName = 'careguard_session'
export function tokenHash(token) { return createHash('sha256').update(token).digest('hex') }
export async function getUser() {
 const token = (await cookies()).get(cookieName)?.value
 if (!token) return null
 const [rows] = await getPool().execute('SELECT u.id,u.email,u.full_name,u.role,u.created_at FROM users u JOIN sessions s ON s.user_id=u.id WHERE s.token_hash=? AND s.expires_at>UTC_TIMESTAMP()', [tokenHash(token)])
 return rows[0] ? {...rows[0], app_metadata: {role: rows[0].role}} : null
}
export async function requireUser(admin = false) {
 const user = await getUser()
 if (!user) throw new Error('Not authenticated')
 if (admin && user.role !== 'admin') throw new Error('Admin access required')
 return user
}
export function checkOrigin(request) {
 const origin = request.headers.get('origin')
 if (origin && origin !== new URL(request.url).origin) throw new Error('Invalid request origin')
}
