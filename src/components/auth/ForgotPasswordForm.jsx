import Link from 'next/link'
export function ForgotPasswordForm() {
 return <div className="auth-card"><div className="auth-brand"><span className="eyebrow">CareGuard</span><h1>Forgot password</h1><p>Contact your administrator to reset your password. If you know your current password, sign in and change it below.</p></div><p><Link href="/reset-password">Change password</Link></p><p className="auth-footer"><Link href="/login">Back to sign in</Link></p></div>
}
