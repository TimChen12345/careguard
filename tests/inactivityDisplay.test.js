import assert from 'node:assert/strict'
import test from 'node:test'

import { inactivityCardForDay } from '../src/data/inactivityDisplay.js'

test('TC59 - loading hides stale inactivity before displaying the ready result', () => {
  const dayDate = '2026-10-20'
  const staleEnrichment = {
    inactivity: {
      daily: [{
        date: dayDate,
        longestInactivityMinutes: 99,
        inactivityPercentage: 90,
        monitoredMinutes: 110,
      }],
    },
  }

  const loading = inactivityCardForDay(staleEnrichment, dayDate, { status: 'loading' })
  assert.equal(loading.value, '—')
  assert.equal(loading.unit, '')
  assert.match(loading.detail, /loading/i)
  assert.doesNotMatch(JSON.stringify(loading), /99|90|110/)

  const ready = inactivityCardForDay({
    inactivity: {
      daily: [{
        date: dayDate,
        longestInactivityMinutes: 12,
        inactivityPercentage: 25,
        monitoredMinutes: 48,
      }],
    },
  }, dayDate, { status: 'ready' })

  assert.deepEqual(ready, {
    value: 12,
    unit: 'min',
    detail: 'Single continuous period · includes sleep',
    simulation: false,
  })
})

test('TC60 - no valid monitoring records display no-data rather than zero inactivity', () => {
  const card = inactivityCardForDay({
    inactivity: {
      daily: [],
      monthly: {
        recordedDays: 0,
        totalMonitoredMinutes: 0,
        totalInactivityMinutes: 0,
        longestInactivityMinutes: 0,
        inactivityPercentage: 0,
      },
    },
  }, '2026-10-20', { status: 'ready' })

  assert.equal(card.value, '—')
  assert.equal(card.unit, '')
  assert.match(card.detail, /no monitored motion/i)
  assert.notEqual(`${card.value}${card.unit}`, '0 min')
})

test('TC61 - retrieval errors hide stale data and sensitive error details', () => {
  const dayDate = '2026-10-20'
  const sensitiveError = 'MySQL failed: service_role_key=deliberately-sensitive-secret'
  const failedEnrichment = {
    inactivity: {
      daily: [{
        date: dayDate,
        longestInactivityMinutes: 88,
        inactivityPercentage: 75,
        monitoredMinutes: 120,
      }],
    },
    errors: { inactivity: sensitiveError },
  }

  const card = inactivityCardForDay(failedEnrichment, dayDate, { status: 'ready' })
  assert.deepEqual(card, {
    value: '—',
    unit: '',
    detail: 'Inactivity data unavailable. Please retry.',
    simulation: false,
  })
  assert.doesNotMatch(JSON.stringify(card), /88|75|120|service_role|sensitive-secret/i)

  const chineseCard = inactivityCardForDay(failedEnrichment, dayDate, {
    status: 'error',
    zh: true,
  })
  assert.equal(chineseCard.value, '—')
  assert.equal(chineseCard.unit, '')
  assert.equal(chineseCard.detail, '不活动数据暂时不可用，请重试。')
  assert.doesNotMatch(JSON.stringify(chineseCard), /service_role|sensitive-secret/i)
})
