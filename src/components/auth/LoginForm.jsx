'use client'

import { useMemo, useState } from 'react'
import { createClient } from '../../../lib/data/client'
import { useRouter } from 'next/navigation'
import Link from 'next/link'

export function LoginForm() {
  const router = useRouter()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  const nextPath = useMemo(() => {
    if (typeof window === 'undefined') return '/'
    const next = new URLSearchParams(window.location.search).get('next')
    return next?.startsWith('/') && !next.startsWith('//') && !next.includes('\\') ? next : '/'
  }, [])

  async function onSubmit(event) {
    event.preventDefault()
    setLoading(true)
    setError('')

    const database = createClient()
    const { error: signInError } = await database.auth.signInWithPassword({
      email,
      password,
    })

    setLoading(false)

    if (signInError) {
      setError(signInError.message)
      return
    }

    router.push(nextPath)
    router.refresh()
  }

  return (
    <form className="auth-card" onSubmit={onSubmit}>
      <div className="auth-brand">
        <span className="eyebrow">CareGuard</span>
        <h1>Sign in</h1>
        <p>Sign in with the account created by your administrator.</p>
      </div>

      <label className="auth-field">
        <span>Email</span>
        <input
          type="email"
          autoComplete="email"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
      </label>

      <label className="auth-field">
        <span>Password</span>
        <input
          type="password"
          autoComplete="current-password"
          required
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
      </label>

      {error ? <p className="auth-error">{error}</p> : null}

      <button type="submit" className="btn primary auth-submit" disabled={loading}>
        {loading ? 'Signing in…' : 'Sign in'}
      </button>

      <p className="auth-footer">
        <Link href="/forgot-password">Forgot password?</Link>
      </p>
    </form>
  )
}
