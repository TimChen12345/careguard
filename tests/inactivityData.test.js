import assert from 'node:assert/strict'
import test from 'node:test'

import {
  analyzeInactivity,
  calculateInactivityMotion,
  normalizeInactivityActivity,
} from '../src/data/inactivityData.js'

function row(recordedAt, activity, overrides = {}) {
  return {
    subject_id: 'patient-1',
    recorded_at: recordedAt,
    activity,
    acc_x: 0,
    acc_y: 0,
    acc_z: 9.81,
    gyro_x: 0,
    gyro_y: 0,
    gyro_z: 0,
    window_minutes: 1,
    wear_status: 'WORN',
    signal_quality: 0.95,
    ...overrides,
  }
}

test('normalizes database activity names', () => {
  assert.equal(normalizeInactivityActivity({ activity: 'Sit To Stand' }), 'sit_to_stand')
  assert.equal(normalizeInactivityActivity({ label: 'FAST-WALKING' }), 'fast_walking')
})

test('derives motion magnitudes from database axes', () => {
  const motion = calculateInactivityMotion({
    acc_x: 0,
    acc_y: 0,
    acc_z: 9.81,
    gyro_x: 3,
    gyro_y: 4,
    gyro_z: 0,
  })
  assert.equal(motion.accelerationMagnitudeG, 1)
  assert.equal(motion.gyroscopeMagnitude, 5)
})

test('includes inactive, sleep, lying, sitting, and standing', () => {
  const activities = ['inactive', 'sleep', 'lying', 'sitting', 'standing']
  const rows = activities.map((activity, index) => row(`2026-10-01T00:0${index}:00Z`, activity))
  const result = analyzeInactivity(rows)
  assert.equal(result.periods.length, 1)
  assert.equal(result.periods[0].durationMinutes, 5)
  assert.deepEqual(result.periods[0].activities, activities.sort())
  assert.equal(result.monthly.totalInactivityMinutes, 5)
})

test('active records split inactivity periods', () => {
  const rows = [
    row('2026-10-01T10:00:00Z', 'sitting'),
    row('2026-10-01T10:01:00Z', 'standing'),
    row('2026-10-01T10:02:00Z', 'walking'),
    row('2026-10-01T10:03:00Z', 'sleep'),
  ]
  const result = analyzeInactivity(rows)
  assert.equal(result.periods.length, 2)
  assert.deepEqual(result.periods.map((period) => period.durationMinutes), [2, 1])
  assert.equal(result.monthly.totalInactivityMinutes, 3)
  assert.equal(result.monthly.totalMonitoredMinutes, 4)
})

test('timestamp gaps split periods without counting missing time', () => {
  const rows = [
    row('2026-10-01T10:00:00Z', 'sitting'),
    row('2026-10-01T10:01:00Z', 'sitting'),
    row('2026-10-01T10:10:00Z', 'sitting'),
  ]
  const result = analyzeInactivity(rows)
  assert.equal(result.periods.length, 2)
  assert.deepEqual(result.periods.map((period) => period.durationMinutes), [2, 1])
  assert.equal(result.monthly.totalInactivityMinutes, 3)
})

test('overlapping windows are not double-counted', () => {
  const rows = [
    row('2026-10-01T10:00:00Z', 'sitting', { window_minutes: 2 }),
    row('2026-10-01T10:01:00Z', 'sitting', { window_minutes: 2 }),
  ]
  const result = analyzeInactivity(rows)
  assert.equal(result.monthly.totalInactivityMinutes, 3)
  assert.equal(result.monthly.totalMonitoredMinutes, 3)
  assert.equal(result.monthly.inactivityPercentage, 100)
})

test('unworn and low-quality rows are excluded and break periods', () => {
  const rows = [
    row('2026-10-01T10:00:00Z', 'sitting'),
    row('2026-10-01T10:01:00Z', 'sitting', { wear_status: 'NOT_WORN' }),
    row('2026-10-01T10:02:00Z', 'sitting', { signal_quality: 0.4 }),
    row('2026-10-01T10:03:00Z', 'sitting'),
  ]
  const result = analyzeInactivity(rows, { minimumSignalQuality: 0.8 })
  assert.equal(result.periods.length, 2)
  assert.equal(result.monthly.totalInactivityMinutes, 2)
  assert.equal(result.monthly.totalMonitoredMinutes, 2)
})

test('splits daily totals at UTC midnight', () => {
  const result = analyzeInactivity([
    row('2026-10-01T23:59:00Z', 'sleep', { window_minutes: 2 }),
  ])
  assert.deepEqual(result.daily, [
    {
      date: '2026-10-01',
      totalInactivityMinutes: 1,
      longestInactivityMinutes: 1,
      inactivityPeriodCount: 1,
      monitoredMinutes: 1,
      inactivityPercentage: 100,
    },
    {
      date: '2026-10-02',
      totalInactivityMinutes: 1,
      longestInactivityMinutes: 1,
      inactivityPeriodCount: 1,
      monitoredMinutes: 1,
      inactivityPercentage: 100,
    },
  ])
})

test('rejects mixed subjects unless a subject is selected', () => {
  const rows = [
    row('2026-10-01T10:00:00Z', 'sitting'),
    row('2026-10-01T10:00:00Z', 'sleep', { subject_id: 'patient-2' }),
  ]
  assert.throws(() => analyzeInactivity(rows), /one subject/)
  assert.equal(analyzeInactivity(rows, { subjectId: 'patient-2' }).monthly.totalInactivityMinutes, 1)
})

test('TC52 - valid all-active data reports zero inactivity rather than no data', () => {
  const result = analyzeInactivity([
    row('2026-10-01T10:00:00Z', 'walking'),
    row('2026-10-01T10:01:00Z', 'fast_walking'),
    row('2026-10-01T10:02:00Z', 'walking'),
  ], { minimumSignalQuality: 0.8 })

  assert.ok(result.monthly.totalMonitoredMinutes > 0)
  assert.equal(result.monthly.totalInactivityMinutes, 0)
  assert.equal(result.monthly.inactivityPercentage, 0)
  assert.equal(result.monthly.recordedDays, 1)
  assert.equal(result.daily.length, 1)
  assert.ok(result.daily[0].monitoredMinutes > 0)
  assert.equal(result.daily[0].totalInactivityMinutes, 0)
  assert.equal(result.daily[0].inactivityPercentage, 0)
  assert.deepEqual(result.periods, [])
})

test('TC53 - multi-day inactivity trend is chronological and totals each day', () => {
  const result = analyzeInactivity([
    row('2026-10-02T09:02:00Z', 'walking'),
    row('2026-10-01T10:03:00Z', 'sleep'),
    row('2026-10-01T10:00:00Z', 'sitting'),
    row('2026-10-02T09:00:00Z', 'standing', { window_minutes: 2 }),
    row('2026-10-01T10:02:00Z', 'walking'),
    row('2026-10-01T10:01:00Z', 'standing'),
  ])

  assert.deepEqual(result.daily, [
    {
      date: '2026-10-01',
      totalInactivityMinutes: 3,
      longestInactivityMinutes: 2,
      inactivityPeriodCount: 2,
      monitoredMinutes: 4,
      inactivityPercentage: 75,
    },
    {
      date: '2026-10-02',
      totalInactivityMinutes: 2,
      longestInactivityMinutes: 2,
      inactivityPeriodCount: 1,
      monitoredMinutes: 3,
      inactivityPercentage: 66.666667,
    },
  ])

  assert.equal(
    result.monthly.totalInactivityMinutes,
    result.daily.reduce((total, day) => total + day.totalInactivityMinutes, 0),
  )
  assert.equal(
    result.monthly.totalMonitoredMinutes,
    result.daily.reduce((total, day) => total + day.monitoredMinutes, 0),
  )
  assert.equal(result.monthly.totalInactivityMinutes, 5)
  assert.equal(result.monthly.totalMonitoredMinutes, 7)
  assert.equal(result.monthly.inactivityPercentage, 71.428571)
  assert.equal(result.monthly.longestInactivityMinutes, 2)
  assert.equal(result.monthly.recordedDays, 2)
})

test('TC54 - a date containing only invalid monitoring data is omitted', () => {
  const result = analyzeInactivity([
    row('2026-10-01T10:00:00Z', 'sitting', { window_minutes: 2 }),
    row('2026-10-01T10:02:00Z', 'walking'),
    row('2026-10-02T10:00:00Z', 'sitting', { wear_status: 'NOT_WORN' }),
    row('2026-10-02T10:01:00Z', 'sleep', { signal_quality: 0.799999 }),
  ], { minimumSignalQuality: 0.8 })

  assert.deepEqual(result.daily, [
    {
      date: '2026-10-01',
      totalInactivityMinutes: 2,
      longestInactivityMinutes: 2,
      inactivityPeriodCount: 1,
      monitoredMinutes: 3,
      inactivityPercentage: 66.666667,
    },
  ])
  assert.equal(result.daily.some((day) => day.date === '2026-10-02'), false)
  assert.equal(result.monthly.totalInactivityMinutes, 2)
  assert.equal(result.monthly.totalMonitoredMinutes, 3)
  assert.equal(result.monthly.inactivityPercentage, 66.666667)
  assert.equal(result.monthly.recordedDays, 1)
})

test('TC55 - one inactive window produces exactly one inactivity period', () => {
  const result = analyzeInactivity([
    row('2026-10-01T10:00:00Z', 'sitting', { window_minutes: 2.5 }),
  ])

  assert.equal(result.periods.length, 1)
  assert.deepEqual(result.periods[0], {
    subjectId: 'patient-1',
    start: '2026-10-01T10:00:00.000Z',
    end: '2026-10-01T10:02:30.000Z',
    durationMinutes: 2.5,
    recordCount: 1,
    activities: ['sitting'],
    meanAccelerationMagnitudeG: 1,
    meanGyroscopeMagnitude: 0,
    maxGyroscopeMagnitude: 0,
  })
  assert.equal(result.monthly.totalInactivityMinutes, 2.5)
  assert.equal(result.monthly.longestInactivityMinutes, 2.5)
  assert.equal(result.monthly.inactivityPeriodCount, 1)
})

test('TC56 - signal quality at the minimum is included and just below is excluded', () => {
  const result = analyzeInactivity([
    row('2026-10-01T10:00:00Z', 'sitting', { signal_quality: 0.8 }),
    row('2026-10-01T10:01:00Z', 'sleep', { signal_quality: 0.799999 }),
  ], { minimumSignalQuality: 0.8 })

  assert.equal(result.periods.length, 1)
  assert.equal(result.periods[0].start, '2026-10-01T10:00:00.000Z')
  assert.equal(result.periods[0].end, '2026-10-01T10:01:00.000Z')
  assert.equal(result.periods[0].durationMinutes, 1)
  assert.equal(result.periods[0].recordCount, 1)
  assert.deepEqual(result.periods[0].activities, ['sitting'])
  assert.equal(result.monthly.totalMonitoredMinutes, 1)
  assert.equal(result.monthly.totalInactivityMinutes, 1)
  assert.equal(result.monthly.inactivityPercentage, 100)
})
