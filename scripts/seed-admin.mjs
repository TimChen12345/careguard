import { randomUUID } from 'node:crypto'
import { getPool, closePool } from '../lib/data/mysql.mjs'
import { hashPassword } from '../lib/auth/password.mjs'
try {
 const email = process.env.SEED_ADMIN_EMAIL?.trim().toLowerCase()
 if (!email) throw new Error('Set SEED_ADMIN_EMAIL and SEED_ADMIN_PASSWORD in .env')
 await getPool().execute("INSERT INTO users(id,email,password_hash,full_name,role) VALUES(?,?,?,?,'admin')",[randomUUID(),email,hashPassword(process.env.SEED_ADMIN_PASSWORD),process.env.SEED_ADMIN_NAME || 'Admin'])
 console.log('Admin created. Sign in at /login.')
} finally { await closePool() }
