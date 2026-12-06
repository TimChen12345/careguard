import assert from 'node:assert/strict'
import test from 'node:test'

import { formatStrideVariabilityCard } from '../src/data/strideVariabilityDisplay.js'

test('normal: displays daily CV when a personal baseline is unavailable', () => {
  const card = formatStrideVariabilityCard({
    status: 'ready',
    stride_time_cv_percent: 2.436,
    valid_stride_count: 21,
  })

  assert.equal(card.value, '2.4')
  assert.equal(card.unit, '%')
  assert.equal(card.detail, 'Personal baseline unavailable · n=21 · Simulation')
  assert.doesNotMatch(card.detail, /cadence|spm/i)
})

test('boundary: accepts exactly five valid strides', () => {
  const card = formatStrideVariabilityCard({
    status: 'ready',
    stride_time_cv_percent: 1.95,
    valid_stride_count: 5,
  })

  assert.equal(card.value, '1.9')
  assert.equal(card.unit, '%')
  assert.match(card.detail, /n=5/)
})

test('abnormal: does not display non-finite CV values', () => {
  for (const invalidCv of [Number.NaN, Number.POSITIVE_INFINITY, 'not-a-number']) {
    const card = formatStrideVariabilityCard({
      status: 'ready',
      stride_time_cv_percent: invalidCv,
      valid_stride_count: 21,
    })

    assert.equal(card.value, '—')
    assert.equal(card.detail, 'Stride CV unavailable · Simulation')
  }
})

test('normal: shows the previous-month CV difference in percentage points', () => {
  const card = formatStrideVariabilityCard({
    status: 'baseline_only',
    stride_time_cv_percent: 2.4,
    valid_stride_count: 21,
    baseline_month: '2026-09',
    baseline_valid_days: 30,
    baseline_comparison: {
      metrics: {
        stride_time_cv_percent: {
          status: 'ready',
          baseline_value: 3.0,
          baseline_median: 3.0,
        },
      },
    },
  })

  assert.equal(
    card.detail,
    '-0.6 pp vs 2026-09 baseline 3.0% · 30 baseline days · n=21 · Simulation',
  )
})

test('boundary: accepts exactly seven valid baseline days', () => {
  const card = formatStrideVariabilityCard({
    status: 'baseline_only',
    stride_time_cv_percent: 2.4,
    valid_stride_count: 5,
    baseline_month: '2026-09',
    baseline_valid_days: 7,
    baseline_comparison: {
      metrics: {
        stride_time_cv_percent: {
          status: 'ready',
          baseline_value: 3.0,
        },
      },
    },
  })

  assert.equal(
    card.detail,
    '-0.6 pp vs 2026-09 baseline 3.0% · 7 baseline days · n=5 · Simulation',
  )
})

test('abnormal: does not compare against an insufficient baseline', () => {
  const card = formatStrideVariabilityCard({
    status: 'ready',
    stride_time_cv_percent: 2.4,
    valid_stride_count: 21,
    baseline_comparison: {
      minimum_baseline_days: 7,
      metrics: {
        stride_time_cv_percent: {
          status: 'insufficient_baseline',
          baseline_valid_days: 6,
        },
      },
    },
  })

  assert.equal(
    card.detail,
    'Building personal baseline · 6/7 valid days · n=21 · Simulation',
  )
})

test('normal: displays valid-stride and baseline-day support counts', () => {
  const card = formatStrideVariabilityCard({
    status: 'baseline_only',
    stride_time_cv_percent: 2.4,
    valid_stride_count: 21,
    baseline_month: '2026-09',
    baseline_valid_days: 30,
    baseline_comparison: {
      metrics: {
        stride_time_cv_percent: {
          status: 'ready',
          baseline_value: 3.0,
        },
      },
    },
  })

  assert.match(card.detail, /2026-09 baseline/)
  assert.match(card.detail, /30 baseline days/)
  assert.match(card.detail, /n=21/)
})

test('boundary: displays the minimum accepted support counts', () => {
  const card = formatStrideVariabilityCard({
    status: 'baseline_only',
    stride_time_cv_percent: 2.0,
    valid_stride_count: 5,
    baseline_month: '2026-09',
    baseline_valid_days: 7,
    baseline_comparison: {
      metrics: {
        stride_time_cv_percent: {
          status: 'ready',
          baseline_value: 2.0,
        },
      },
    },
  })

  assert.match(card.detail, /7 baseline days/)
  assert.match(card.detail, /n=5/)
})

test('abnormal: marks invalid support counts as unknown', () => {
  const card = formatStrideVariabilityCard({
    status: 'baseline_only',
    stride_time_cv_percent: 2.4,
    valid_stride_count: -4,
    baseline_month: '2026-09',
    baseline_valid_days: 'invalid',
    baseline_comparison: {
      metrics: {
        stride_time_cv_percent: {
          status: 'ready',
          baseline_value: 3.0,
        },
      },
    },
  })

  assert.match(card.detail, /unknown baseline days/)
  assert.match(card.detail, /n=unknown/)
  assert.doesNotMatch(card.detail, /n=-4/)
})

test('normal: keeps insufficient stride handling explicit', () => {
  const card = formatStrideVariabilityCard({
    status: 'insufficient_strides',
    valid_stride_count: 3,
  })

  assert.equal(card.value, '—')
  assert.equal(card.detail, 'Not enough strides (n=3) · Simulation')
})

test('boundary: distinguishes four from five valid strides', () => {
  const belowMinimum = formatStrideVariabilityCard({
    status: 'insufficient_strides',
    valid_stride_count: 4,
  })
  const atMinimum = formatStrideVariabilityCard({
    status: 'ready',
    stride_time_cv_percent: 2.0,
    valid_stride_count: 5,
  })

  assert.equal(belowMinimum.value, '—')
  assert.equal(belowMinimum.detail, 'Not enough strides (n=4) · Simulation')
  assert.equal(atMinimum.value, '2.0')
  assert.match(atMinimum.detail, /n=5/)
})

test('abnormal: reports a missing stride result without fabricating a value', () => {
  const card = formatStrideVariabilityCard(null, 'invalid sensor input')

  assert.equal(card.value, '—')
  assert.equal(card.unit, '%')
  assert.equal(card.detail, 'Stride demo unavailable · invalid sensor input')
})
