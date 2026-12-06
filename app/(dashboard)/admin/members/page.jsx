import { MembersManager } from '@/components/MembersManager'
import { getUser } from '../../../../lib/auth/server'
import { redirect } from 'next/navigation'
export default async function AdminMembersPage() {
 const user = await getUser()
 if (!user || user.role !== 'admin') redirect('/')
 return <MembersManager />
}
