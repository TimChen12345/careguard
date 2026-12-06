import { describe, expect, it } from 'vitest'

import { buildMotionBaseline, compareMotionDay } from '../../src/data/motionData'

function priorDay(index) {
  return {
    date: `2026-09-${String(index + 1).padStart(2, '0')}`,
    records: 1440,
    steps: 900 + index * 10,
    walkingTimeMin: 25,
    activeTimeMin: 80,
    sedentaryTimeMin: 320,
    avgCadence: 100,
    sitToStand: 3,
    turns: 5,
    movementIntensityScore: 0.2,
  }
}

describe('TC21 - previous-month motion baseline', () => {
  it('compares current values with seven valid preceding-month records', () => {
    const baseline = buildMotionBaseline(
      '2026-10',
      Array.from({ length: 7 }, (_, index) => priorDay(index)),
      'SYN-001',
    )
    const comparison = compareMotionDay({
      ...priorDay(7),
      date: '2026-10-01',
      steps: 1000,
    }, baseline)

    expect(baseline).toMatchObject({ status: 'ready', month: '2026-09', validDays: 7 })
    expect(comparison.steps).toMatchObject({
      status: 'ready',
      current: 1000,
      baseline: 930,
      change: 70,
      percent: 7.53,
    })
  })

  it('reports insufficient history without manufacturing comparison values', () => {
    const baseline = buildMotionBaseline(
      '2026-10',
      Array.from({ length: 6 }, (_, index) => priorDay(index)),
      'SYN-001',
    )

    expect(baseline).toMatchObject({ status: 'insufficient_data', validDays: 6, minimumDays: 7 })
    expect(compareMotionDay({ ...priorDay(7), date: '2026-10-01' }, baseline)).toBeNull()
  })

  it('reports a missing previous month separately from an all-zero month', () => {
    const missing = buildMotionBaseline('2026-10', [], 'SYN-001')
    const zeroRows = Array.from({ length: 7 }, (_, index) => ({
      ...priorDay(index),
      steps: 0,
      walkingTimeMin: 0,
      activeTimeMin: 0,
    }))
    const zeroBaseline = buildMotionBaseline('2026-10', zeroRows, 'SYN-001')

    expect(missing).toMatchObject({ status: 'missing_previous_month', validDays: 0 })
    expect(zeroBaseline).toMatchObject({ status: 'ready', validDays: 7 })
    expect(zeroBaseline.metrics.steps).toMatchObject({ status: 'ready', mean: 0 })
  })

  it('marks a missing current value and avoids division by a zero baseline', () => {
    const zeroRows = Array.from({ length: 7 }, (_, index) => ({ ...priorDay(index), steps: 0 }))
    const baseline = buildMotionBaseline('2026-10', zeroRows, 'SYN-001')

    const missing = compareMotionDay({ ...priorDay(7), date: '2026-10-01', steps: null }, baseline)
    const nonzero = compareMotionDay({ ...priorDay(7), date: '2026-10-01', steps: 10 }, baseline)

    expect(missing.steps).toMatchObject({ status: 'missing_current', current: null, change: null, percent: null })
    expect(nonzero.steps).toMatchObject({ status: 'ready', baseline: 0, change: 10, percent: null })
  })
})
