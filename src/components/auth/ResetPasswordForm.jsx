'use client'

import { useState } from 'react'
import { useRouter } from 'next/navigation'
import Link from 'next/link'
import { createClient } from '../../../lib/data/client'

export function ResetPasswordForm() {
  const router = useRouter()
  const [currentPassword, setCurrentPassword] = useState('')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  async function onSubmit(event) {
    event.preventDefault()
    setError('')

    if (password.length < 8) {
      setError('Password must be at least 8 characters.')
      return
    }

    if (password !== confirm) {
      setError('Passwords do not match.')
      return
    }

    setLoading(true)
    const database = createClient()
    const { error: updateError } = await database.auth.updateUser({ password, currentPassword })
    setLoading(false)

    if (updateError) {
      setError(updateError.message)
      return
    }

    router.push('/login')
    router.refresh()
  }

  return (
    <form className="auth-card" onSubmit={onSubmit}>
      <div className="auth-brand">
        <span className="eyebrow">CareGuard</span>
        <h1>Set new password</h1>
        <p>Choose a new password for your account.</p>
      </div>

      <label className="auth-field"><span>Current password</span><input type="password" autoComplete="current-password" required value={currentPassword} onChange={e => setCurrentPassword(e.target.value)} /></label>

      <label className="auth-field">
        <span>New password</span>
        <input
          type="password"
          autoComplete="new-password"
          required
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
      </label>

      <label className="auth-field">
        <span>Confirm password</span>
        <input
          type="password"
          autoComplete="new-password"
          required
          value={confirm}
          onChange={(e) => setConfirm(e.target.value)}
        />
      </label>

      {error ? <p className="auth-error">{error}</p> : null}

      <button type="submit" className="btn primary auth-submit" disabled={loading}>
        {loading ? 'Saving…' : 'Update password'}
      </button>

      <p className="auth-footer">
        <Link href="/login">Back to sign in</Link>
      </p>
    </form>
  )
}
