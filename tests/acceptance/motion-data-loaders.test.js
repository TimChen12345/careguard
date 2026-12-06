import { describe, expect, it } from 'vitest'

import {
  loadDailyMotionSummary,
  loadFallEventsForMonth,
  loadMonthClosure,
} from '../../src/data/motionData'

function queryClient(result, calls) {
  const query = {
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
      return Promise.resolve(result)
    },
    maybeSingle() {
      calls.push(['maybeSingle'])
      return Promise.resolve(result)
    },
  }

  return {
    from(table) {
      calls.push(['from', table])
      return query
    },
  }
}

describe('motion database loaders', () => {
  it('loads and maps a daily summary for the selected resident and month', async () => {
    const calls = []
    const row = {
      subject_id: 'resident-1',
      date: '2026-12-15',
      steps: 1250,
      active_time_min: 60,
      walking_time_min: 30,
      sedentary_time_min: 300,
      time_in_bed_min: 480,
      transition_events: 8,
      records: 1440,
      source: 'live_dual_write',
    }

    const result = await loadDailyMotionSummary({
      monthKey: '2026-12',
      subjectId: 'resident-1',
      dataClient: queryClient({ data: [row], error: null }, calls),
    })

    expect(result).toHaveLength(1)
    expect(result[0]).toMatchObject({
      date: '2026-12-15',
      steps: 1250,
      activeTimeMin: 60,
      walkingTimeMin: 30,
      dataSource: 'Live dual-write',
    })
    expect(calls).toContainEqual(['from', 'daily_motion_summary'])
    expect(calls).toContainEqual(['eq', 'subject_id', 'resident-1'])
    expect(calls).toContainEqual(['gte', 'date', '2026-12-01'])
    expect(calls).toContainEqual(['lt', 'date', '2027-01-01'])
  })

  it('loads fall events without relying on an undefined global client', async () => {
    const calls = []
    const event = {
      event_key: 'fall-1',
      subject_id: 'resident-2',
      occurred_at: '2026-12-20T10:30:00.000Z',
      location: 'Bedroom',
      risk_score: 72,
      severity: 'high',
      description: 'Possible fall',
      is_sample: false,
    }

    const result = await loadFallEventsForMonth({
      monthKey: '2026-12',
      subjectId: 'resident-2',
      dataClient: queryClient({ data: [event], error: null }, calls),
    })

    expect(result).toEqual([expect.objectContaining({
      id: 'fall-1',
      timestamp: event.occurred_at,
      location: 'Bedroom',
      riskScore: 72,
    })])
    expect(calls).toContainEqual(['from', 'fall_events'])
    expect(calls).toContainEqual(['gte', 'occurred_at', '2026-11-30T16:00:00.000Z'])
    expect(calls).toContainEqual(['lt', 'occurred_at', '2026-12-31T16:00:00.000Z'])
  })

  it('loads the month-closure record through the injected client', async () => {
    const calls = []
    const closure = {
      subject_id: 'resident-3',
      month_start: '2026-12-01',
      closed_at: '2027-01-01T00:05:00.000Z',
      fine_rows_closed: 100,
      daily_rows_written: 31,
      source: 'live_dual_write',
    }

    const result = await loadMonthClosure({
      monthKey: '2026-12',
      subjectId: 'resident-3',
      dataClient: queryClient({ data: closure, error: null }, calls),
    })

    expect(result).toEqual(closure)
    expect(calls).toContainEqual(['from', 'imu_month_closures'])
    expect(calls).toContainEqual(['eq', 'subject_id', 'resident-3'])
    expect(calls).toContainEqual(['eq', 'month_start', '2026-12-01'])
    expect(calls).toContainEqual(['maybeSingle'])
  })

  it('propagates an unexpected daily-summary database failure', async () => {
    const databaseError = { code: '42501', message: 'permission denied' }

    await expect(loadDailyMotionSummary({
      monthKey: '2026-12',
      subjectId: 'resident-1',
      dataClient: queryClient({ data: null, error: databaseError }, []),
    })).rejects.toEqual(databaseError)
  })

  it('propagates a fall-event retrieval failure instead of returning stale events', async () => {
    const databaseError = { code: '08006', message: 'connection failure' }

    await expect(loadFallEventsForMonth({
      monthKey: '2026-12',
      subjectId: 'resident-2',
      dataClient: queryClient({ data: null, error: databaseError }, []),
    })).rejects.toEqual(databaseError)
  })

  it('returns null when no month closure has been imported', async () => {
    const result = await loadMonthClosure({
      monthKey: '2026-12',
      subjectId: 'resident-3',
      dataClient: queryClient({ data: null, error: null }, []),
    })

    expect(result).toBeNull()
  })
})
