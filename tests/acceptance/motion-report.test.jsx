import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => ({
  loadMonthlyMotionData: vi.fn(),
  loadMotionOverviewEnrichment: vi.fn(),
}))

vi.mock('../../src/data/motionData', async (importOriginal) => {
  const actual = await importOriginal()
  return {
    ...actual,
    getCurrentMotionMonthKey: () => '2026-10',
    loadMonthlyMotionData: mocks.loadMonthlyMotionData,
  }
})

vi.mock('../../src/data/motionOverviewMetrics', async (importOriginal) => {
  const actual = await importOriginal()
  return { ...actual, loadMotionOverviewEnrichment: mocks.loadMotionOverviewEnrichment }
})

vi.mock('../../src/components/MotionDashboard', async (importOriginal) => {
  const actual = await importOriginal()
  return { ...actual, MotionDashboard: () => <div>Motion overview loaded</div> }
})

import { MotionReport } from '../../src/components/MotionReport'

function metric(mean) {
  return { status: 'ready', validDays: 7, mean, min: mean, max: mean, std: 0 }
}

function motionRow(date, steps) {
  return {
    date,
    steps,
    walkingTimeMin: 30,
    activeTimeMin: 90,
    sedentaryTimeMin: 300,
    avgCadence: 104,
    sitToStand: 4,
    turns: 6,
    movementIntensity: 'Low',
    movementIntensityScore: 0.2,
    turningStabilityScore: 89,
    turningStabilityBaselineScore: 100,
    turningStabilityGrain: 'month',
    completenessPercent: 100,
  }
}

const baseline = {
  status: 'ready',
  month: '2026-09',
  validDays: 7,
  minimumDays: 7,
  metrics: {
    steps: metric(900),
    walkingTimeMin: metric(25),
    activeTimeMin: metric(80),
    sedentaryTimeMin: metric(320),
    avgCadence: metric(100),
    sitToStand: metric(3),
    turns: metric(5),
    movementIntensityScore: metric(0.2),
  },
}

const report = {
  summary: {
    profile: { userId: 'SYN-001' },
    recordedDays: 2,
    generatedRecords: 2880,
    baselineStatus: 'ready',
    baselineMonth: '2026-09',
    baselineValidDays: 7,
  },
  rows: [motionRow('2026-10-23', 1000), motionRow('2026-10-24', 1100)],
  baseline,
  fallEvents: [
    { id: 'e1', timestamp: '2026-10-24T08:00:00Z', location: 'Bedroom', severity: 'High', riskScore: 90, eventType: 'impact' },
    { id: 'e2', timestamp: '2026-10-23T09:00:00Z', location: 'Bedroom', severity: 'Moderate', riskScore: 70, eventType: 'elevated_motion' },
  ],
}

describe('TC15-TC19 - motion report interaction', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mocks.loadMonthlyMotionData.mockResolvedValue(report)
    mocks.loadMotionOverviewEnrichment.mockResolvedValue({
      turning: { score_change: { baseline_score: 100 } },
      turningDaily: [],
    })
    window.print = vi.fn()
    URL.createObjectURL = vi.fn(() => 'blob:test-report')
    URL.revokeObjectURL = vi.fn()
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
  })

  it('TC15 expands a daily row and displays detailed movement information', async () => {
    render(<MotionReport activePage="daily" language="en" onLanguageChange={() => {}} />)

    const dateCell = await screen.findByText('24 Oct')
    fireEvent.click(dateCell.closest('tr'))


    const heading = await screen.findByRole('heading', {
    name: 'Personal baseline',
    level: 4,
  })
    expect(heading).toBeVisible()


    const panel = heading.closest('section')
    const stepsCard = within(panel).getByText('Daily steps').closest('article')

    expect(within(stepsCard).getByText('1,100')).toBeVisible()
    expect(within(stepsCard).getByText('900')).toBeVisible()
    expect(within(stepsCard).getByText('+200 steps (+22.22%)')).toBeVisible()
    expect(within(stepsCard).getByText('Valid baseline days: 7')).toBeVisible()
  })

  it('TC16 summarises safety events and expands the complete event list', async () => {
    render(<MotionReport activePage="safety" language="en" onLanguageChange={() => {}} />)

    expect(await screen.findByText('Safety events')).toBeVisible()
    expect(screen.getByText('Most frequent location')).toBeVisible()
    expect(screen.getAllByText('Bedroom').length).toBeGreaterThan(0)
    expect(screen.getByLabelText('Risk distribution')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'View all 2 events' }))
    expect(screen.getByText('All analysed events')).toBeVisible()
    expect(screen.getByText('Showing all 2 analysed events')).toBeVisible()
  })

  it('TC17 updates the trend chart when another movement metric is selected', async () => {
    render(<MotionReport activePage="trends" language="en" onLanguageChange={() => {}} />)

    const selector = await screen.findByLabelText('Select trend metric')
    expect(screen.getByRole('img', { name: 'Daily steps 30-day trend' })).toBeVisible()

    fireEvent.change(selector, { target: { value: 'turningStabilityScore' } })
    expect(screen.getByRole('img', { name: 'Turning stability 30-day trend' })).toBeVisible()
  })

  it('TC18 invokes print and downloads the daily movement CSV', async () => {
    render(<MotionReport activePage="daily" language="en" onLanguageChange={() => {}} />)
    await screen.findByText('Daily Movement Summary')

    fireEvent.click(screen.getByRole('button', { name: 'Export report' }))
    expect(window.print).toHaveBeenCalledOnce()

    fireEvent.click(screen.getByRole('button', { name: 'Export CSV' }))
    expect(URL.createObjectURL).toHaveBeenCalledOnce()
    expect(HTMLAnchorElement.prototype.click).toHaveBeenCalledOnce()
    expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:test-report')
  })

  it('TC19 switches language without losing the selected reporting month', async () => {
    const onLanguageChange = vi.fn()
    const view = render(<MotionReport activePage="overview" language="en" onLanguageChange={onLanguageChange} />)

    await screen.findByText('IMU activity report')
    const month = screen.getByLabelText('Reporting month')
    expect(month).toHaveValue('2026-10')
    fireEvent.click(screen.getByRole('button', { name: 'Switch to Chinese' }))
    expect(onLanguageChange).toHaveBeenCalledWith('zh')

    view.rerender(<MotionReport activePage="overview" language="zh" onLanguageChange={onLanguageChange} />)
    expect(await screen.findByText('模拟 IMU 活动报告')).toBeVisible()
    expect(screen.getByLabelText('报告月份')).toHaveValue('2026-10')
  })

  it('US12 represents a month with zero safety events without inventing an event', async () => {
    mocks.loadMonthlyMotionData.mockResolvedValue({ ...report, fallEvents: [] })
    render(<MotionReport activePage="safety" language="en" onLanguageChange={() => {}} />)

    expect(await screen.findByText('No events recorded')).toBeVisible()
    expect(screen.getByText('No safety events recorded.')).toBeVisible()
    expect(screen.getByRole('button', { name: 'View all 0 events' })).toBeVisible()
  })

  it('US12 displays exactly one safety event at the one-event boundary', async () => {
    mocks.loadMonthlyMotionData.mockResolvedValue({ ...report, fallEvents: [report.fallEvents[0]] })
    render(<MotionReport activePage="safety" language="en" onLanguageChange={() => {}} />)

    expect(await screen.findByText('High · 90/100')).toBeVisible()
    expect(screen.getByRole('button', { name: 'View all 1 events' })).toBeVisible()
    expect(screen.getByText('Showing 1 of 1 events')).toBeVisible()
  })

  it('US14 disables CSV export when the selected month contains no daily rows', async () => {
    mocks.loadMonthlyMotionData.mockResolvedValue({
      ...report,
      rows: [],
      summary: { ...report.summary, recordedDays: 0, generatedRecords: 0 },
      fallEvents: [],
    })
    render(<MotionReport activePage="daily" language="en" onLanguageChange={() => {}} />)

    expect(await screen.findByText('Daily Movement Summary')).toBeVisible()
    expect(screen.getByRole('button', { name: 'Export CSV' })).toBeDisabled()
    expect(screen.getByText('Showing 0–0 of 0 days')).toBeVisible()
  })

  it('US15 falls back to English for an unsupported language value', async () => {
    const onLanguageChange = vi.fn()
    render(<MotionReport activePage="overview" language="fr" onLanguageChange={onLanguageChange} />)

    expect(await screen.findByText('IMU activity report')).toBeVisible()
    fireEvent.click(screen.getByRole('button', { name: 'Switch to Chinese' }))
    expect(onLanguageChange).toHaveBeenCalledWith('zh')
  })
})
