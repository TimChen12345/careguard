import { Query } from './query.mjs'
async function request(url, body) {
  try {
    const response = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
    const result = await response.json()
    if (!response.ok) return { error: { message: result.error || 'Request failed' } }
    return result
  } catch { return { error: { message: 'Cannot reach the local server. Check that it is running.' } } }
}
export function createClient() {
  return {
    from: table => new Query(table, spec => request('/api/data', spec)),
    auth: {
      signInWithPassword: credentials => request('/api/auth/login', credentials),
      signOut: () => request('/api/auth/logout', {}),
      updateUser: payload => request('/api/auth/password', payload),
    },
  }
}
