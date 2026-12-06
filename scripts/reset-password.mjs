import { getPool, closePool } from '../lib/data/mysql.mjs'
import { hashPassword } from '../lib/auth/password.mjs'
// Supply RESET_EMAIL and RESET_PASSWORD in the process environment, never command arguments.
try {
 const [result] = await getPool().execute('UPDATE users SET password_hash=? WHERE email=?',[hashPassword(process.env.RESET_PASSWORD),process.env.RESET_EMAIL?.trim().toLowerCase() || ''])
 if (!result.affectedRows) throw new Error('User not found; set RESET_EMAIL and RESET_PASSWORD')
 await getPool().execute('DELETE s FROM sessions s JOIN users u ON u.id=s.user_id WHERE u.email=?',[process.env.RESET_EMAIL.trim().toLowerCase()])
 console.log('Password reset; previous sessions revoked.')
} finally { await closePool() }
