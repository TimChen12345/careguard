import { NextResponse } from 'next/server'
import { requireUser } from '../../../lib/auth/server'
import { monitoringIdentity } from '../../../lib/auth/identity.mjs'
import { createClient } from '../../../lib/data/mysql.mjs'
import { calculateImuScore, METRICS } from '../../../lib/data/imu-score.mjs'
import { reportDateKey } from '../../../src/utils/reportTime.mjs'
export async function GET(request) {
 try {
  const user=await requireUser()
  const date=new URL(request.url).searchParams.get('date')||reportDateKey(new Date(Date.now()-86400000))
  if(!/^\d{4}-\d{2}-\d{2}$/.test(date)||date>=reportDateKey()) return NextResponse.json({error:'Choose a completed reporting day (YYYY-MM-DD)'},{status:400})
  const end=new Date(`${date}T00:00:00+08:00`)
  if(Number.isNaN(end.getTime())||reportDateKey(end)!==date) return NextResponse.json({error:'Invalid date'},{status:400})
  const start=reportDateKey(new Date(end.getTime()-30*86400000))
  const subjectId=monitoringIdentity(user).subjectId
  const client=createClient(user)
  const rows={}
  await Promise.all([...new Set(METRICS.map(metric=>metric.collection))].map(async table=>{
   const field=table==='daily_motion_summary'?'date':'report_date'
   const {data,error}=await client.from(table).select('*').eq('subject_id',subjectId).gte(field,start).lt(field,reportDateKey(new Date(end.getTime()+86400000))).order(field).limit(1000)
   if(error) throw error
   rows[table]=data
  }))
  const {data:events,error}=await client.from('fall_events').select('*').eq('subject_id',subjectId).gte('occurred_at',end.toISOString()).lt('occurred_at',new Date(end.getTime()+86400000).toISOString()).limit(1000)
  if(error) throw error
  return NextResponse.json(calculateImuScore({date,subjectId,rows,events}),{headers:{'Cache-Control':'private, no-store'}})
 } catch(error) {
  console.error('IMU score:',error.message)
  return NextResponse.json({error:error.message==='Not authenticated'?error.message:'Unable to calculate IMU score'},{status:error.message==='Not authenticated'?401:503})
 }
}
