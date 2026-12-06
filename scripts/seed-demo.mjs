import { getPool, closePool } from '../lib/data/mysql.mjs'
import { seedDemoForUser } from '../lib/demo/older-adult.mjs'
try {
 const [users] = await getPool().execute('SELECT id,email,full_name FROM users ORDER BY created_at')
 if(!users.length) throw new Error('Create an account first with npm run seed:admin')
 for(const user of users) {
  const result=await seedDemoForUser(user)
  console.log(`Seeded account ${user.id}: ${JSON.stringify(result.counts)}`)
 }
} finally { await closePool() }
