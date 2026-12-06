import mysql from 'mysql2/promise'
import { createHash } from 'node:crypto'
import { Query } from './query.mjs'
export const collections = new Set([
 'imu_motion_records', 'daily_motion_summary', 'fall_events', 'imu_month_closures',
 'daily_sleep_summary', 'sleep_vitals_live', 'imu_vitals_live',
 'turning_stability_monthly', 'turning_stability_daily', 'postural_sway_daily',
 'stride_variability_daily', 'stride_step_events', 'imu_stride_samples', 'imu_sway_samples', 'imu_turning_samples',
])
const poolState = globalThis[Symbol.for('careguard.mysql.pool')] ||= { pool: null }
export function getPool() {
 if (!poolState.pool) {
  if (!process.env.MYSQL_DATABASE || !process.env.MYSQL_USER) throw new Error('Configure MYSQL_DATABASE and MYSQL_USER in .env first')
  poolState.pool = mysql.createPool({host: process.env.MYSQL_HOST || '127.0.0.1', port: Number(process.env.MYSQL_PORT || 3306), user: process.env.MYSQL_USER, password: process.env.MYSQL_PASSWORD || '', database: process.env.MYSQL_DATABASE, connectionLimit: 5, timezone: 'Z', dateStrings: true, multipleStatements: false})
 }
 return poolState.pool
}
export async function closePool() { if (poolState.pool) { await poolState.pool.end(); poolState.pool = null } }
function fieldSql(field, unquote = true) {
 if (typeof field !== 'string' || !/^[a-z][a-z0-9_]{0,63}$/.test(field)) throw new Error('Invalid field')
 const expression = `JSON_EXTRACT(document, '$.${field}')`
 return unquote ? `JSON_UNQUOTE(${expression})` : expression
}
export async function executeQuery(spec, user) {
 try {
  if (!user?.id) throw new Error('Authenticated data owner required')
  if (!collections.has(spec.table)) throw new Error('Unknown data collection')
  if (!Array.isArray(spec.filters) || spec.filters.length > 20 || !Array.isArray(spec.orders) || spec.orders.length > 5) throw new Error('Invalid query')
  const params = [user.id, spec.table]
  const where = spec.filters.map(([field, op, value]) => {
   if (!['=', '>=', '<'].includes(op) || !['string','number','boolean'].includes(typeof value)) throw new Error('Invalid filter')
   params.push(value)
   return `${typeof value === 'number' ? `CAST(${fieldSql(field)} AS DECIMAL(30,10))` : fieldSql(field)} ${op} ?`
  })
  const orders = spec.orders.map(([field, ascending]) => `${fieldSql(field, false)} ${ascending === false ? 'DESC' : 'ASC'}`)
  const limit = spec.limit ?? 1000, offset = spec.offset ?? 0
  if (!Number.isInteger(limit) || limit < 1 || limit > 10000 || !Number.isInteger(offset) || offset < 0) throw new Error('Invalid pagination')
  const [rows] = await getPool().execute(`SELECT document FROM records WHERE owner_user_id = ? AND collection = ?${where.length ? ' AND '+where.join(' AND ') : ''}${orders.length ? ' ORDER BY '+orders.join(',')+', record_key' : ' ORDER BY record_key'} LIMIT ${limit} OFFSET ${offset}`, params)
  let data = rows.map(row => typeof row.document === 'string' ? JSON.parse(row.document) : row.document)
  if (spec.columns && spec.columns !== '*') {
   const fields = spec.columns.split(',').map(f => f.trim()); fields.forEach(fieldSql)
   data = data.map(row => Object.fromEntries(fields.map(f => [f, row[f] ?? null])))
  }
  if (spec.single && data.length > 1) throw new Error('Expected at most one result')
  return {data: spec.single ? data[0] ?? null : data, error: null}
 } catch (error) { return { data: null, error: {message: error.message, code: error.code} } }
}
export function createClient(user) { return { from: table => new Query(table, spec => executeQuery(spec, user)) } }
const keys = {
 imu_motion_records: ['subject_id','recorded_at'], daily_motion_summary: ['subject_id','date'],
 daily_sleep_summary: ['device_id','date'], imu_vitals_live: ['subject_id','recorded_at'], sleep_vitals_live: ['device_id','recorded_at'],
 fall_events: ['event_key'], imu_month_closures: ['subject_id','month_start'],
 turning_stability_monthly: ['subject_id','report_month'], turning_stability_daily: ['subject_id','report_date'],
 postural_sway_daily: ['dataset_id','subject_id','protocol_id','report_date'], stride_variability_daily: ['dataset_id','subject_id','protocol_id','report_date'],
 stride_step_events: ['dataset_id','subject_id','protocol_id','recording_date','recording_id','step_index'],
}
export async function importRows(collection, rows, ownerUserId, options = {}) {
 if (!collections.has(collection) || !Array.isArray(rows)) throw new Error('Invalid collection or rows')
 if (!ownerUserId) throw new Error('An explicit data owner is required')
 const connection = options.connection || await getPool().getConnection()
 try {
  if (!options.connection) await connection.beginTransaction()
  const values = rows.map(row => {
   const fields = keys[collection] || ['dataset_id','subject_id','protocol_id','recording_id','sample_index']
   if (fields.some(f => row[f] === undefined || row[f] === null)) throw new Error(`Missing key: ${fields.join(', ')}`)
   const key = createHash('sha256').update(JSON.stringify(fields.map(f => String(row[f])))).digest('hex')
   return [ownerUserId,collection,key,JSON.stringify(row)]
  })
  for (let offset=0;offset<values.length;offset+=250) {
   const update = options.preserveReal
    ? "IF(JSON_UNQUOTE(JSON_EXTRACT(document,'$.generation_model')) IN ('older_adult_routine_v1','older_adult_routine_v2'),VALUES(document),document)"
    : 'VALUES(document)'
   await connection.query(`INSERT INTO records(owner_user_id,collection,record_key,document) VALUES ? ON DUPLICATE KEY UPDATE document=${update}`, [values.slice(offset,offset+250)])
  }
  if (!options.connection) await connection.commit()
 } catch (e) { if (!options.connection) await connection.rollback(); throw e } finally { if (!options.connection) connection.release() }
}
