import assert from 'node:assert/strict'
import test from 'node:test'

import { loadMonthlyInactivity } from '../src/data/inactivityDataAdapter.js'
import { loadImuMotionRecords } from '../src/data/motionData.js'

test('TC57 - loads inactivity for exactly the selected resident and month', async () => {
  const calls = []
  const loadRecords = async (query) => {
    calls.push(query)
    return [{
      subject_id: 'resident-36',
      recorded_at: '2026-10-15T10:00:00Z',
      activity: 'sitting',
      window_minutes: 1,
      wear_status: 'WORN',
      signal_quality: 0.95,
    }]
  }

  const result = await loadMonthlyInactivity({
    subjectId: 'resident-36',
    monthKey: '2026-10',
    loadRecords,
  })

  assert.deepEqual(calls, [{ subjectId: 'resident-36', monthKey: '2026-10' }])
  assert.equal(result.monthly.subjectId, 'resident-36')
  assert.equal(result.monthly.recordedDays, 1)
})

test('TC58 - December query uses inclusive start and exclusive next-year end', async () => {
  const calls = []
  const dataClient = {
    from(table) {
      calls.push(['from', table])
      return this
    },
    select(columns) {
      calls.push(['select', columns])
      return this
    },
    eq(column, value) {
      calls.push(['eq', column, value])
      return this
    },
    gte(column, value) {
      calls.push(['gte', column, value])
      return this
    },
    lt(column, value) {
      calls.push(['lt', column, value])
      return this
    },
    order(column, options) {
      calls.push(['order', column, options])
      return this
    },
    async range(from, to) {
      calls.push(['range', from, to])
      return { data: [], error: null }
    },
  }

  await loadImuMotionRecords({
    subjectId: 'resident-37',
    monthKey: '2026-12',
    dataClient,
  })

  assert.deepEqual(
    calls.filter(([method]) => method === 'gte' || method === 'lt'),
    [
      ['gte', 'recorded_at', '2026-11-30T16:00:00.000Z'],
      ['lt', 'recorded_at', '2026-12-31T16:00:00.000Z'],
    ],
  )
})
