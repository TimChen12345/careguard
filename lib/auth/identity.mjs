import { createHash } from 'node:crypto'
// Stable per-account device identity; never taken from browser query parameters.
export function monitoringIdentity(user) {
 const digest = createHash('sha256').update(user.id).digest('hex')
 return { subjectId: `RES-${user.id}`, deviceId: String(800000000000000 + parseInt(digest.slice(0,10),16)), displayName: user.full_name || user.email, demoAge: 70 + parseInt(digest.slice(10,12),16) % 16 }
}
