'use client'


import { useTranslation } from './LocaleContext'
import { useEffect, useState, useTransition } from 'react'
import { createMember, listMembers, removeMember } from '@/actions/members'

export function MembersManager() {
  const localize = useTranslation()

  const [members, setMembers] = useState([])
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [fullName, setFullName] = useState('')
  const [error, setError] = useState('')
  const [createdCred, setCreatedCred] = useState(null)
  const [pending, startTransition] = useTransition()

  async function refresh() {
    try {
      const rows = await listMembers()
      setMembers(rows)
      setError('')
    } catch (err) {
      setError(err.message)
    }
  }

  useEffect(() => {
    refresh()
  }, [])

  function onCreate(event) {
    event.preventDefault()
    setError('')
    setCreatedCred(null)

    startTransition(async () => {
      const result = await createMember({ email, password, fullName })
      if (result.error) {
        setError(result.error)
        return
      }
      setCreatedCred(result.member)
      setEmail('')
      setPassword('')
      setFullName('')
      await refresh()
    })
  }

  function onRemove(userId, memberEmail) {
    if (!window.confirm(localize(`Remove member ${memberEmail}? This cannot be undone.`))) {
      return
    }

    startTransition(async () => {
      const result = await removeMember(userId)
      if (result.error) {
        setError(result.error)
        return
      }
      await refresh()
    })
  }

  return (
    <section className="members-page">
      <div className="topbar">
        <div>
          <span className="eyebrow">{localize("Administration")}</span>
          <h2>{localize("Accounts")}</h2>
          <p className="desc">{localize("Create accounts with a temporary password. Ask members to sign in and change their own password.")}</p>
        </div>
      </div>

      <form className="members-form" onSubmit={onCreate}>
        <h3>{localize("Add member")}</h3>
        <div className="members-form-grid">
          <label>
            <span>{localize("Full name")}</span>
            <input value={fullName} onChange={(e) => setFullName(e.target.value)} placeholder={localize("Optional")} />
          </label>
          <label>
            <span>{localize("Email")}</span>
            <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
          </label>
          <label>
            <span>{localize("Temporary password")}</span>
            <input
              type="text"
              required
              minLength={8}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </label>
        </div>
        <button type="submit" className="btn primary" disabled={pending}>
          {localize(pending ? 'Working…' : 'Create member')}
        </button>
      </form>

      {localize(createdCred ? (
        <div className="members-banner">
          <strong>{localize("Member created.")}</strong>{localize(" Share these credentials out of band, then ask them to change their password after signing in.")}<div className="members-cred">
            <span>{localize("Email: ")}{createdCred.email}</span>
            <span>{localize("Temporary password: ")}{createdCred.temporaryPassword}</span>
          </div>
        </div>
      ) : null)}

      {localize(error ? <p className="auth-error">{localize(error)}</p> : null)}

      <div className="report-table-wrap">
        <div className="table-scroll">
          <table className="report-table">
            <thead>
              <tr>
                <th>{localize("Name")}</th>
                <th>{localize("Email")}</th>
                <th>{localize("Created")}</th>
                <th aria-label={localize("Actions")} />
              </tr>
            </thead>
            <tbody>
              {localize(members.length === 0 ? (
                <tr>
                  <td colSpan={4}>{localize("No team members yet.")}</td>
                </tr>
              ) : (
                members.map((member) => (
                  <tr key={member.id}>
                    <td>{member.full_name || '—'}</td>
                    <td>{member.email}</td>
                    <td>{localize(member.created_at ? new Date(member.created_at).toLocaleString() : '—')}</td>
                    <td>
                      <button
                        type="button"
                        className="btn"
                        disabled={pending}
                        onClick={() => onRemove(member.id, member.email)}
                      >{localize("Remove")}</button>
                    </td>
                  </tr>
                ))
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  )
}
