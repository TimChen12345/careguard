import {createLiveDemoWindow,canSimulateLatest} from '../../../lib/demo/live-stream.mjs'
import { monitoringIdentity } from '../../../lib/auth/identity.mjs'
import { NextResponse } from 'next/server'
import { requireUser } from '../../../lib/auth/server'
import { createClient } from '../../../lib/data/mysql.mjs'
export async function GET(request) {
 try {
  const user = await requireUser()
  const identity = monitoringIdentity(user)
  const params = new URL(request.url).searchParams
  const limit = Math.min(Math.max(Number(params.get('limit') || 60),1),200)
  const {data,error} = await createClient(user).from('sleep_vitals_live').select('*').eq('device_id',params.get('deviceId') || identity.deviceId).order('recorded_at',{ascending:false}).limit(limit)
  if(error) throw error
  const result=canSimulateLatest(data)&&params.get('mode')!=='history' ? createLiveDemoWindow(user,'sleep',{limit}).reverse() : data
  return NextResponse.json(result,{headers:{'Cache-Control':'private, no-store'}})
 } catch(e) { return NextResponse.json({error:e.message === 'Not authenticated' ? e.message : 'Unable to load live samples'},{status:e.message === 'Not authenticated' ? 401 : 503}) }
}
