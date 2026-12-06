#!/usr/bin/env node
/**
 * Seed the November 2026 main motion report required before overview
 * enrichment cards (including Stride Variability) can render.
 *
 * Writes are insert-only: matching rows are retained and conflicts fail.
 *
 *   node scripts/seed-november-motion-summary.mjs check
 *   node scripts/seed-november-motion-summary.mjs upload
 *   node scripts/seed-november-motion-summary.mjs verify
 */
import { createClient, importRows, closePool, getPool } from '../lib/data/mysql.mjs'
import { resolve, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createInterface } from 'node:readline/promises'

const scriptPath = fileURLToPath(import.meta.url)
const root = resolve(dirname(scriptPath), '..')
export const SUBJECT = 'SYN-OPENSIM-001'
export const SOURCE_MONTH = '2026-09'
export const TARGET_MONTH = '2026-11'
export const SEED = 2026113888
export const CONFIRMATION = 'UPLOAD november-motion-summary'

const ROW_FIELDS = [
  'subject_id', 'date', 'steps', 'exercise_duration_min', 'time_in_bed_min',
  'resting_time_min', 'working_time_min', 'active_time_min', 'walking_time_min',
  'transition_events', 'fall_event_count', 'records', 'sedentary_time_min',
  'avg_cadence', 'sit_to_stand', 'turns', 'movement_intensity_score', 'source',
]

function mulberry32(seed) {
  let value = seed >>> 0
  return () => {
    value += 0x6d2b79f5
    let result = Math.imul(value ^ (value >>> 15), 1 | value)
    result ^= result + Math.imul(result ^ (result >>> 7), 61 | result)
    return ((result ^ (result >>> 14)) >>> 0) / 4294967296
  }
}

function jitter(rng, value, fraction) {
  const number = Number(value) || 0
  return Math.max(0, number * (1 + (rng() * 2 - 1) * fraction))
}

function round(value, places = 2) {
  const scale = 10 ** places
  return Math.round(value * scale) / scale
}

export function buildNovemberRows(sourceRows, seed = SEED) {
  const ordered = [...sourceRows].sort((left, right) => String(left.date).localeCompare(String(right.date)))
  const expectedDates = Array.from(
    { length: 30 },
    (_, index) => `${SOURCE_MONTH}-${String(index + 1).padStart(2, '0')}`,
  )
  const dates = ordered.map((row) => String(row.date).slice(0, 10))
  if (dates.length !== 30 || dates.some((value, index) => value !== expectedDates[index])) {
    throw new Error(`Expected one ${SOURCE_MONTH} source row for each day 01–30`)
  }
  if (ordered.some((row) => row.subject_id !== SUBJECT)) {
    throw new Error(`Source rows must belong to ${SUBJECT}`)
  }

  const rng = mulberry32(seed)
  return ordered.map((row, index) => {
    const walking = jitter(rng, row.walking_time_min, 0.10)
    const active = Math.max(walking, jitter(rng, row.active_time_min, 0.07))
    const sitToStand = Math.round(jitter(rng, row.sit_to_stand || row.transition_events, 0.12))
    return {
      subject_id: SUBJECT,
      date: `${TARGET_MONTH}-${String(index + 1).padStart(2, '0')}`,
      steps: Math.round(jitter(rng, row.steps, 0.10)),
      exercise_duration_min: round(walking),
      time_in_bed_min: round(jitter(rng, row.time_in_bed_min, 0.05)),
      resting_time_min: round(jitter(rng, row.resting_time_min, 0.05)),
      working_time_min: round(jitter(rng, row.working_time_min, 0.05)),
      active_time_min: round(active),
      walking_time_min: round(walking),
      transition_events: sitToStand,
      fall_event_count: Math.round(Number(row.fall_event_count) || 0),
      records: Math.round(Number(row.records) || 1440),
      sedentary_time_min: round(jitter(rng, row.sedentary_time_min || row.resting_time_min, 0.06)),
      avg_cadence: Number(row.avg_cadence) > 0
        ? round(jitter(rng, row.avg_cadence, 0.05), 1)
        : 0,
      sit_to_stand: sitToStand,
      turns: Math.round(jitter(rng, row.turns, 0.12)),
      movement_intensity_score: round(jitter(rng, row.movement_intensity_score || 0.35, 0.10), 3),
      source: 'opensim_moco_november_2026_display',
    }
  })
}

function valuesMatch(actual, expected) {
  if (typeof expected === 'number') {
    return typeof actual === 'number' && Number.isFinite(actual)
      && Math.abs(actual - expected) <= 1e-9
  }
  return actual === expected
}

export function compareRows(expectedRows, storedRows) {
  const expectedByDate = new Map(expectedRows.map((row) => [row.date, row]))
  const seen = new Set()
  for (const stored of storedRows) {
    const expected = expectedByDate.get(stored.date)
    if (!expected) throw new Error(`Unexpected November row: ${stored.date}`)
    if (seen.has(stored.date)) throw new Error(`Duplicate November row: ${stored.date}`)
    seen.add(stored.date)
    for (const field of ROW_FIELDS) {
      if (!valuesMatch(stored[field], expected[field])) {
        throw new Error(`Stored November row differs at ${stored.date}.${field}`)
      }
    }
  }
  return expectedRows.filter((row) => !seen.has(row.date))
}

let owner
async function fetchMonth(month) {
 const {data,error} = await createClient(owner).from('daily_motion_summary').select('*').eq('subject_id',SUBJECT).gte('date',`${month}-01`).lt('date',`${month}-31`).order('date')
 if(error) throw error
 return data
}

async function confirmUpload() {
  if (!process.stdin.isTTY) return false
  const prompt = createInterface({ input: process.stdin, output: process.stdout })
  try {
    return (await prompt.question(`Type ${CONFIRMATION} to confirm: `)).trim() === CONFIRMATION
  } finally {
    prompt.close()
  }
}

async function main() {
  const command = process.argv[2] || 'check'
  const [users] = await getPool().execute('SELECT id FROM users WHERE email=?',[process.env.DATA_OWNER_EMAIL || ''])
  owner = users[0]
  if (!owner) throw new Error('Set DATA_OWNER_EMAIL to the account that owns the source rows')
  if (!['check', 'upload', 'verify'].includes(command)) {
    throw new Error('Usage: seed-november-motion-summary.mjs [check|upload|verify]')
  }
  const expected = buildNovemberRows(await fetchMonth(SOURCE_MONTH))
  let stored = await fetchMonth(TARGET_MONTH)
  let missing = compareRows(expected, stored)

  console.log('NOVEMBER MOTION SUMMARY PREFLIGHT PASSED')
  console.log(`Expected rows: ${expected.length}`)
  console.log(`Existing matching rows: ${stored.length}`)
  console.log(`Missing rows: ${missing.length}`)
  console.log('These rows unlock the November dashboard; Stride uses its separate October baseline.')

  if (command === 'check') return
  if (command === 'verify') {
    if (missing.length) throw new Error(`November motion summary is incomplete: ${missing.length} rows missing`)
    console.log('NOVEMBER MOTION SUMMARY VERIFIED')
    return
  }
  if (missing.length && !(await confirmUpload())) {
    console.log('Cancelled. No rows were written.')
    return
  }
  if (missing.length) {
    await importRows('daily_motion_summary', missing, owner.id)
  }
  stored = await fetchMonth(TARGET_MONTH)
  missing = compareRows(expected, stored)
  if (missing.length) throw new Error(`November motion summary is incomplete: ${missing.length} rows missing`)
  console.log(`NOVEMBER MOTION SUMMARY VERIFIED: ${stored.length} rows`)
}

if (process.argv[1] && resolve(process.argv[1]) === scriptPath) {
  main().finally(closePool).catch((error) => {
    console.error(error.message || error)
    process.exitCode = 1
  })
}
