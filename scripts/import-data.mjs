import { readFile } from 'node:fs/promises'
import { importRows, closePool } from '../lib/data/mysql.mjs'
export function parseCsv(text) {
 const rows = []; let row = [], value = '', quoted = false
 for (let i=0;i<text.length;i++) {
  const c=text[i]
  if (c === '"') { if(quoted && text[i+1] === '"') {value+='"';i++} else quoted=!quoted }
  else if (!quoted && (c === ',' || c === '\n')) {row.push(value.replace(/\r$/,''));value='';if(c==='\n'){rows.push(row);row=[]}}
  else value+=c
 }
 if(quoted) throw new Error('Unclosed CSV quote')
 if(value || row.length) {row.push(value.replace(/\r$/,''));rows.push(row)}
 const headers=rows.shift()?.map(s=>s.replace(/^\uFEFF/,'')) || []
 return rows.filter(r=>r.some(Boolean)).map(r=>Object.fromEntries(headers.map((h,i)=> {
  const raw=r[i] ?? ''
  const converted=raw===''?null: /^-?\d+(\.\d+)?([eE][+-]?\d+)?$/.test(raw) && Number.isSafeInteger(Number(raw)) ? Number(raw) : /^-?\d+\.\d+([eE][+-]?\d+)?$/.test(raw) ? Number(raw) : raw
  return [h,converted]
 })))
}
if (process.argv[1] && import.meta.url === new URL(`file://${process.argv[1]}`).href) {
 try {
  const [collection,file,ownerEmail]=process.argv.slice(2)
  if(!file || !ownerEmail) throw new Error('Usage: npm run db:import -- collection path/to/file.csv (or .json) owner@example.com')
  const text=await readFile(file,'utf8')
  const rows=file.endsWith('.json')?JSON.parse(text):parseCsv(text)
  const { getPool } = await import('../lib/data/mysql.mjs')
  const [users] = await getPool().execute('SELECT id FROM users WHERE email=?',[ownerEmail.trim().toLowerCase()])
  if (!users[0]) throw new Error('Owner account not found')
  await importRows(collection,rows,users[0].id)
  console.log(`Imported ${rows.length} rows into ${collection}.`)
 } finally {await closePool()}
}
