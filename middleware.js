import { NextResponse } from 'next/server'

// Never serve health exports as anonymous public assets, even if an old job
// accidentally recreates a file under public/data. Account data uses API auth.
export function middleware() {
 return NextResponse.json({error:'Use authenticated data APIs'}, {status:404})
}
export const config = { matcher: ['/data/:path*'] }
