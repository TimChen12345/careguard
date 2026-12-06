import { NextResponse } from 'next/server'
import { requireUser, checkOrigin } from '../../../lib/auth/server'
import { executeQuery } from '../../../lib/data/mysql.mjs'
export async function POST(request) {
 try {
  checkOrigin(request)
  const user = await requireUser()
  const spec = await request.json()
  if (['imu_stride_samples','imu_sway_samples','imu_turning_samples'].includes(spec.table)) return NextResponse.json({error:'Raw analysis samples are server-only'},{status:403})
  const result = await executeQuery(spec, user)
  if (result.error) { console.error('Data query:', result.error); return NextResponse.json({error:'Unable to query MySQL data'},{status:400}) }
  return NextResponse.json(result)
 } catch(e) { return NextResponse.json({error: e.message === 'Not authenticated' ? 'Not authenticated' : 'Data service unavailable'}, {status:e.message === 'Not authenticated' ? 401 : 503}) }
}
