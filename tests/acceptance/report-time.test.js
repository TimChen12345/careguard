import { describe, it, expect } from 'vitest'
import { buildBlanketReport } from '../../src/data/reportData'
describe('sleep report uses Beijing clock times', () => {
 it('converts stored UTC sleep instants to the same night schedule as the timeline', () => {
  const report=buildBlanketReport('2026-12',[{date:'2026-12-05',session_start:'2026-12-04T13:45:00.000Z',session_end:'2026-12-04T22:30:00.000Z',sleep_duration_min:503,sleep_efficiency:95.8,sleep_score:85,avg_heart_rate:64,avg_respiratory_rate:14}])
  expect(report.rows[0].bedtime).toBe('21:45')
  expect(report.rows[0].wakeup).toBe('06:30')
 })
})
