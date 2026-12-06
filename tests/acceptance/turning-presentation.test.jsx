import { render, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => ({ loadMotionOverviewEnrichment: vi.fn() }))

vi.mock('../../src/data/motionOverviewMetrics', async (importOriginal) => {
  const actual = await importOriginal()
  return { ...actual, loadMotionOverviewEnrichment: mocks.loadMotionOverviewEnrichment }
})

import { MotionDashboard } from '../../src/components/MotionDashboard'
import { turningStabilityCardForDay } from '../../src/data/motionOverviewMetrics'

function dashboardReport() {
  return {
    summary: { profile: { userId: 'SYN-001' } },
    baseline: { status: 'missing_previous_month', month: '2019-12', validDays: 0, minimumDays: 7 },
    rows: [{
      date: '2020-01-01',
      steps: 1000,
      walkingTimeMin: 30,
      activeTimeMin: 90,
      sedentaryTimeMin: 300,
      avgCadence: 104,
      sitToStand: 4,
      completenessPercent: 100,
      prolongedInactivePeriods: 1,
      walkingEpisodes: 3,
      timeline: [{ activity: 'sitting', startMinute: 0, endMinute: 1440, durationMin: 1440 }],
      sleepTimeMin: 480,
      sittingTimeMin: 300,
      lyingTimeMin: 120,
      standingTimeMin: 120,
      householdTimeMin: 60,
      outdoorWalkingTimeMin: 10,
      otherTimeMin: 230,
    }],
  }
}

describe('TC49 - turning score-change presentation', () => {
  it('formats the authorised monitoring result without diagnostic language', () => {
    const card = turningStabilityCardForDay({
      turning: {
        overall_score: 89.154,
        scoring_coverage_percent: 100,
        scored_turn_count: 5,
        baseline_month: '2026-09-01',
        score_change: {
          baseline_score: 100,
          current_score: 89.154,
          difference_points: -10.846,
          change_percent: -10.846,
          status: 'declined',
        },
      },
      turningDaily: [],
    }, { date: '2026-10-24' })

    expect(card.value).toBe(89)
    expect(card.unit).toBe('/100')
    expect(card.detail).toContain('-10.8 vs baseline')
    expect(card.detail).toContain('5 scored turns')
    expect(card.detail).toContain('100% coverage')
    expect(card.detail).toContain('Simulation')
    expect(card.detail).not.toMatch(/diagnos/i)
  })
})

describe('TC51 - unavailable, accessible and privacy-safe turning state', () => {
  beforeEach(() => vi.clearAllMocks())

  it('renders a textual unavailable state and never logs the sensitive retrieval error', async () => {
    const sensitiveError = new Error('service_role=secret raw_acc_x=9.81 resident=Gary')
    mocks.loadMotionOverviewEnrichment.mockRejectedValue(sensitiveError)
    const consoleError = vi.spyOn(console, 'error').mockImplementation(() => {})

    const { container } = render(<MotionDashboard report={dashboardReport()} language="en" />)

    await waitFor(() => expect(consoleError).toHaveBeenCalledWith('Failed to load motion overview enrichment'))
    const label = screen.getByText('Turning stability')
    const card = label.closest('article')
    expect(card).not.toBeNull()
    expect(card.tagName).toBe('ARTICLE')
    expect(within(card).getByText('—')).toBeVisible()
    expect(within(card).getByText('No stability result · Simulation')).toBeVisible()
    expect(card.textContent).not.toMatch(/\b0\s*\/100\b/)
    expect(container.textContent).not.toContain('service_role')
    expect(container.textContent).not.toContain('raw_acc_x')
    expect(container.textContent).not.toContain('Gary')
    expect(consoleError.mock.calls.flat().join(' ')).not.toContain('secret')
    expect(consoleError.mock.calls.flat().join(' ')).not.toContain('raw_acc_x')
  })
})
