import { describe, expect, it } from 'vitest'

import {
  buildBlanketReport,
  buildSleepBaseline,
  compareSleepDay,
} from '../../src/data/reportData'
import {
  STANDARD_GRAVITY,
  analyzeMotionData,
  buildMotionLiveSnapshotFromRows,
  extractFallEvents,
  fallRiskScore,
} from '../../src/data/motionData'

function sleepRow(date, overrides = {}) {
  return {
    device_id: 'BLANKET-01',
    date,
    session_start: `${date}T22:00:00Z`,
    session_end: `${date}T06:00:00Z`,
    sleep_duration_min: 420,
    sleep_efficiency: 87.5,
    sleep_score: 84,
    avg_heart_rate: 62,
    avg_respiratory_rate: 15,
    bed_exit_count: 1,
    apnea_count: 2,
    ...overrides,
  }
}

function imuRow(overrides = {}) {
  return {
    subject_id: 'resident-1',
    timestamp: '2026-10-01T08:00:00.000Z',
    acc_x: 0,
    acc_y: 0,
    acc_z: STANDARD_GRAVITY,
    gyro_x: 0,
    gyro_y: 0,
    gyro_z: 0,
    signal_quality: 1,
    battery_level: 100,
    wear_status: 'WORN',
    label: 'SITTING',
    window_minutes: 1,
    ...overrides,
  }
}

describe('US07-US08 - sleep report boundaries and invalid inputs', () => {
  it('US07 summarises a month containing exactly one recorded night', () => {
    const report = buildBlanketReport('2026-06', [sleepRow('2026-06-01')])

    expect(report.rows).toHaveLength(1)
    expect(report.summary).toMatchObject({ recordedNights: 1, nightsInPeriod: 30 })
  })

  it('US07 represents an empty month as unavailable rather than zero-valued sleep', () => {
    const report = buildBlanketReport('2026-06', [])

    expect(report.rows).toEqual([])
    expect(report.summary).toMatchObject({
      recordedNights: 0,
      avgDuration: '—',
      avgScore: '—',
      avgEfficiency: '—',
    })
  })

  it('US08 accepts exactly seven unique valid nights for a personal baseline', () => {
    const rows = Array.from({ length: 7 }, (_, index) =>
      sleepRow(`2026-05-${String(index + 1).padStart(2, '0')}`),
    )
    const baseline = buildSleepBaseline('2026-06', rows, 'BLANKET-01')

    expect(baseline).toMatchObject({ status: 'ready', validDays: 7, minimumDays: 7 })
  })

  it('US08 rejects six nights and does not manufacture a comparison', () => {
    const rows = Array.from({ length: 6 }, (_, index) =>
      sleepRow(`2026-05-${String(index + 1).padStart(2, '0')}`),
    )
    const baseline = buildSleepBaseline('2026-06', rows, 'BLANKET-01')

    expect(baseline).toMatchObject({ status: 'insufficient_data', validDays: 6 })
    expect(compareSleepDay(sleepRow('2026-06-01'), baseline)).toBeNull()
  })

  it('US08 rejects a comparison for the wrong device or reporting month', () => {
    const rows = Array.from({ length: 7 }, (_, index) =>
      sleepRow(`2026-05-${String(index + 1).padStart(2, '0')}`),
    )
    const baseline = buildSleepBaseline('2026-06', rows, 'BLANKET-01')

    expect(compareSleepDay(sleepRow('2026-06-01', { device_id: 'BLANKET-02' }), baseline)).toBeNull()
    expect(compareSleepDay(sleepRow('2026-07-01'), baseline)).toBeNull()
  })
})

describe('US09-US10 - live IMU and fall-risk boundaries', () => {
  it('US09 builds a finite live snapshot from exactly one valid sample', () => {
    const snapshot = buildMotionLiveSnapshotFromRows([imuRow()])

    expect(snapshot).toMatchObject({
      motionState: 'SITTING',
      fallRisk: 0,
      impactEvents: 0,
      battery: 100,
      signalQuality: 1,
    })
    expect(snapshot.recentRows).toHaveLength(1)
  })

  it('US09 returns unavailable when no live samples exist', () => {
    expect(buildMotionLiveSnapshotFromRows([])).toBeNull()
  })

  it('US09 safely normalises missing and non-finite sensor values', () => {
    const snapshot = buildMotionLiveSnapshotFromRows([
      imuRow({ acc_x: 'not-a-number', acc_y: null, acc_z: undefined, signal_quality: 9, battery_level: -5 }),
    ])

    expect(snapshot.accelerationX).toBe(0)
    expect(snapshot.accelerationY).toBe(0)
    expect(snapshot.accelerationZ).toBe(0)
    expect(snapshot.signalQuality).toBe(1)
    expect(snapshot.battery).toBe(0)
    expect(Number.isFinite(snapshot.fallRisk)).toBe(true)
  })

  it('US10 keeps fall-risk scores at the inclusive 0 and 100 boundaries', () => {
    expect(fallRiskScore(imuRow())).toBe(0)
    expect(fallRiskScore(imuRow({ acc_z: STANDARD_GRAVITY * 10, label: 'FALL' }))).toBe(100)
  })

  it('US10 produces no false event when the input collection is empty', () => {
    expect(extractFallEvents([])).toEqual([])
  })
})

describe('US11-US13 - monthly motion summaries and trends', () => {
  it('US11 preserves valid zero activity for a worn inactive sample', () => {
    const report = analyzeMotionData([imuRow()])

    expect(report.rows).toHaveLength(1)
    expect(report.rows[0]).toMatchObject({ steps: 0, walkingTimeMin: 0, activeTimeMin: 0, records: 1 })
    expect(report.summary).toMatchObject({ totalSteps: 0, recordedDays: 1, generatedRecords: 1 })
  })

  it('US11-US13 return an empty, finite summary when no monthly records exist', () => {
    const report = analyzeMotionData([])

    expect(report.rows).toEqual([])
    expect(report.summary).toMatchObject({
      totalSteps: 0,
      recordedDays: 0,
      generatedRecords: 0,
      avgCadence: 0,
      avgMovementIntensity: 0,
    })
  })

  it('US13 retains a one-day series and tolerates missing optional measurements', () => {
    const report = analyzeMotionData([
      imuRow({ label: 'WALKING', cadence_spm: '', step_count: '', movement_intensity: null }),
    ])

    expect(report.rows).toHaveLength(1)
    expect(report.rows[0].date).toBe('2026-10-01')
    expect(Number.isFinite(report.rows[0].steps)).toBe(true)
    expect(Number.isFinite(report.rows[0].movementIntensityScore)).toBe(true)
  })
})
