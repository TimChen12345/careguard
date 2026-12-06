import assert from 'node:assert/strict'
import test from 'node:test'

import { SUBJECT, buildNovemberRows, compareRows } from '../scripts/seed-november-motion-summary.mjs'

function sourceRows() {
  return Array.from({ length: 30 }, (_, index) => ({
    subject_id: SUBJECT,
    date: `2026-09-${String(index + 1).padStart(2, '0')}`,
    steps: 7000 + index,
    exercise_duration_min: 45,
    time_in_bed_min: 480,
    resting_time_min: 600,
    working_time_min: 400,
    active_time_min: 90,
    walking_time_min: 45,
    transition_events: 18,
    fall_event_count: 0,
    records: 1440,
    sedentary_time_min: 800,
    avg_cadence: 104,
    sit_to_stand: 18,
    turns: 12,
    movement_intensity_score: 0.4,
    source: 'source',
  }))
}

test('builds deterministic November rows without mutating source data', () => {
  const source = sourceRows()
  const snapshot = structuredClone(source)
  const first = buildNovemberRows(source)
  assert.deepEqual(source, snapshot)
  assert.deepEqual(first, buildNovemberRows(source))
  assert.equal(first.length, 30)
  assert.equal(first[0].date, '2026-11-01')
  assert.equal(first.at(-1).date, '2026-11-30')
})

test('identifies missing rows and accepts exact stored rows', () => {
  const expected = buildNovemberRows(sourceRows())
  assert.equal(compareRows(expected, expected.slice(0, 12)).length, 18)
  assert.equal(compareRows(expected, expected).length, 0)
})

test('rejects conflicting stored rows instead of overwriting them', () => {
  const expected = buildNovemberRows(sourceRows())
  assert.throws(
    () => compareRows(expected, [{ ...expected[0], steps: expected[0].steps + 1 }]),
    /differs/,
  )
})

test('requires all 30 source days', () => {
  assert.throws(() => buildNovemberRows(sourceRows().slice(0, 29)), /each day 01–30/)
})
