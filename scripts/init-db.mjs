import mysql from 'mysql2/promise'
import { readFile } from 'node:fs/promises'
const database = process.env.MYSQL_DATABASE
if (!database || !/^[a-zA-Z0-9_]+$/.test(database)) throw new Error('Set a valid MYSQL_DATABASE in .env')
const connection = await mysql.createConnection({host:process.env.MYSQL_HOST || '127.0.0.1',port:Number(process.env.MYSQL_PORT || 3306),user:process.env.MYSQL_USER,password:process.env.MYSQL_PASSWORD || ''})
try {
 await connection.query(`CREATE DATABASE IF NOT EXISTS \`${database}\` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci`)
 await connection.changeUser({database})
 // Preserve unowned legacy data privately; never guess its account ownership.
 const [tables] = await connection.execute("SELECT TABLE_NAME FROM information_schema.TABLES WHERE TABLE_SCHEMA=? AND TABLE_NAME='records'",[database])
 if (tables.length) {
  const [columns] = await connection.execute("SELECT COLUMN_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=? AND TABLE_NAME='records' AND COLUMN_NAME='owner_user_id'",[database])
  if (!columns.length) {
   await connection.query('RENAME TABLE records TO records_unassigned')
   console.log('Legacy unassigned records preserved privately; explicit owner import is required.')
  }
 }
 const sql = (await readFile(new URL('../database/schema.sql',import.meta.url),'utf8')).replace(/^--.*$/gm,'')
 for (const statement of sql.split(';').filter(s=>s.trim())) await connection.query(statement)
 console.log('MySQL schema ready.')
} finally { await connection.end() }
