import { beforeEach, describe, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => ({
  select: vi.fn(),
  eq: vi.fn(),
  maybeSingle: vi.fn(),
}))

vi.mock('../../lib/data/client', () => ({
  createClient: () => ({
    from: (table) => {
      expect(table).toBe('turning_stability_monthly')
      return {
        select: (columns) => {
          mocks.select(columns)
          return {
            eq(field, value) {
              mocks.eq(field, value)
              return this
            },
            maybeSingle: mocks.maybeSingle,
          }
        },
      }
    },
  }),
}))

import { fetchTurningStability } from '../../src/data/turningStabilityData'

const storedResult = {
  subject_id: 'SYN-TURN-001',
  report_month: '2026-10-01',
  baseline_month: '2026-09-01',
  overall_score: 100,
  score_change: { baseline_score: 100, current_score: 100, difference_points: 0, change_percent: 0, status: 'unchanged' },
  scored_turn_count: 5,
  unscored_turn_count: 0,
  scoring_coverage_percent: 100,
  detected_turn_counts: { current: 5, baseline: 10 },
  groups: [{ turn_direction: 'left', angle_bucket: '50_100', baseline_count: 10, current_count: 5 }],
  feature_medians: { turn_duration_s: 1.0 },
  quality: { protocol_id: 'turning_baseline_v1', deterministic: true },
  result: { calculation_version: 'turning_stability_v1' },
  calculated_at: '2026-10-24T00:00:00Z',
}

describe('TC46 - turning result identity, persistence and provenance', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mocks.maybeSingle.mockResolvedValue({ data: structuredClone(storedResult), error: null })
  })

  it('loads the same resident/month result with score, coverage and provenance on repeat', async () => {
    const first = await fetchTurningStability('SYN-TURN-001', '2026-10')
    const reopened = await fetchTurningStability('SYN-TURN-001', '2026-10')

    expect(first).toEqual(reopened)
    expect(first).toMatchObject({
      subject_id: 'SYN-TURN-001',
      report_month: '2026-10-01',
      baseline_month: '2026-09-01',
      overall_score: 100,
      scored_turn_count: 5,
      unscored_turn_count: 0,
      scoring_coverage_percent: 100,
      quality: { protocol_id: 'turning_baseline_v1', deterministic: true },
      result: { calculation_version: 'turning_stability_v1' },
    })
    expect(first.detected_turn_counts).toEqual({ current: 5, baseline: 10 })
    expect(mocks.eq).toHaveBeenCalledWith('subject_id', 'SYN-TURN-001')
    expect(mocks.eq).toHaveBeenCalledWith('report_month', '2026-10-01')
    expect(mocks.maybeSingle).toHaveBeenCalledTimes(2)
  })
})
