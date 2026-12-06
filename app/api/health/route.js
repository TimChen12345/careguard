import { NextResponse } from 'next/server'
import { requireUser } from '../../../lib/auth/server'
import { getPool } from '../../../lib/data/mysql.mjs'
export async function GET() {
 try { await requireUser(); await getPool().execute('SELECT 1'); return NextResponse.json({ok:true}) }
 catch { return NextResponse.json({error:'Database unavailable or not authenticated'},{status:503}) }
}
