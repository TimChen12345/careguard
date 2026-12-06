import { randomBytes, scryptSync, timingSafeEqual } from 'node:crypto'
export function hashPassword(password) {
 if (typeof password !== 'string' || password.length < 8 || password.length > 1024) throw new Error('Password must contain 8–1024 characters')
 const salt = randomBytes(16).toString('hex')
 return `${salt}:${scryptSync(password, salt, 64).toString('hex')}`
}
export function verifyPassword(password, encoded) {
 if (typeof password !== 'string' || password.length > 1024) return false
 const [salt, hash] = encoded.split(':')
 const actual = scryptSync(password, salt, 64), expected = Buffer.from(hash, 'hex')
 return actual.length === expected.length && timingSafeEqual(actual, expected)
}
