import { monitoringIdentity } from '../../lib/auth/identity.mjs'
import { DashboardShell } from '@/components/DashboardShell'
import { getUser } from '../../lib/auth/server'
import { redirect } from 'next/navigation'
export default async function DashboardLayout({ children }) {
 const user = await getUser()
 if (!user) redirect('/login')
 return <DashboardShell key={user.id} identity={monitoringIdentity(user)} userEmail={user.email} userRole={user.role} showAdminNav={user.role === 'admin'}>{children}</DashboardShell>
}
