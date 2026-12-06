import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => ({ loadMonthlySleepData: vi.fn() }))

vi.mock('../../src/data/reportData', async (importOriginal) => {
  const actual = await importOriginal()
  return { ...actual, loadMonthlySleepData: mocks.loadMonthlySleepData }
})

import { BlanketRealtime } from '../../src/components/BlanketRealtime'
import { BlanketReport } from '../../src/components/BlanketReport'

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

describe('TC09 - live sleep monitoring', () => {
  it('displays all required valid live measurements', () => {
    render(<BlanketRealtime
      language="en"
      onLanguageChange={() => {}}
      onRefresh={() => {}}
      vitals={{
        deviceId: 'BLANKET-01',
        stage: 'Light sleep',
        moveState: 'Slight',
        inBed: true,
        hr: 64,
        rr: 15,
        apnea: 8,
        hrv: 72,
        wifi: -45,
        lastReport: '22:30',
        pageRefresh: '22:30',
        hrSeries: [62, 64],
        rrSeries: [14, 15],
        timestamps: ['22:29', '22:30'],
        chartStart: '22:29',
        chartEnd: '22:30',
        eqTime: '22:30',
        rxTime: '22:30',
      }}
    />)

    const metricCard = (label) => screen.getAllByText(label)[0].closest('.metric-card')

    expect(within(metricCard('Heart rate')).getByText('64')).toBeVisible()
    expect(within(metricCard('Respiratory rate')).getByText('15')).toBeVisible()
    expect(within(metricCard('In bed')).getByText('Occupied')).toBeVisible()
    expect(within(metricCard('Body movement')).getByText('Slight')).toBeVisible()
    expect(within(metricCard('Sleep apnea')).getByText('8')).toBeVisible()
  })

  it('shows a waiting state when no live sample has arrived', () => {
    render(<BlanketRealtime language="en" onLanguageChange={() => {}} onRefresh={() => {}} vitals={null} />)

    expect(screen.getByText('No live sleep data yet')).toBeVisible()
    expect(screen.getByText(/No live sleep samples yet/)).toBeVisible()
    expect(screen.getByRole('button', { name: 'Reload data' })).toBeVisible()
  })

  it('shows a safe retrieval message without displaying stale measurements', () => {
    render(<BlanketRealtime
      language="en"
      onLanguageChange={() => {}}
      onRefresh={() => {}}
      vitals={null}
      loadError="Live readings are temporarily unavailable."
    />)

    expect(screen.getByText('Failed to load: Live readings are temporarily unavailable.')).toBeVisible()
    expect(screen.queryByText('Heart rate')).not.toBeInTheDocument()
  })
})

describe('TC10 - historical sleep report', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    const current = [sleepRow('2026-06-01'), sleepRow('2026-06-02', { sleep_score: 88 })]
    const previous = Array.from({ length: 7 }, (_, index) =>
      sleepRow(`2026-05-${String(index + 1).padStart(2, '0')}`, { sleep_duration_min: 400 + index * 5 }),
    )
    mocks.loadMonthlySleepData.mockImplementation(async (month) => month === '2026-06' ? current : previous)
  })

  it('loads the selected month with summaries, trends and nightly records', async () => {
    render(<BlanketReport initialMonth="2026-06" activePage="overview" language="en" onLanguageChange={() => {}} />)

    expect(await screen.findByText('Monthly sleep report')).toBeVisible()
    await waitFor(() => expect(screen.getByText(/2 of 30 nights recorded/)).toBeVisible())
    expect(screen.getByText('Sleep at a glance')).toBeVisible()
    expect(screen.getByText('Patterns across the month')).toBeInTheDocument()
    expect(screen.getByText('Sleep details')).toBeInTheDocument()
    expect(screen.getByLabelText('Reporting month')).toHaveValue('2026-06')
    expect(mocks.loadMonthlySleepData).toHaveBeenCalledWith('2026-06')
    expect(mocks.loadMonthlySleepData).toHaveBeenCalledWith('2026-05')

    fireEvent.click(screen.getByRole('button', { name: 'Show details for 2026/06/02' }))
    const heading = await screen.findByRole('heading', {
    name: 'Personal baseline',
    level: 4,
  })
    expect(heading).toBeVisible()

    const panel = heading.closest('section')
    const durationCard = within(panel).getByText('Sleep duration').closest('article')

    expect(within(durationCard).getByText('420')).toBeVisible()
    expect(within(durationCard).getByText('415')).toBeVisible()
    expect(within(durationCard).getByText('+5 min (+1.2%)')).toBeVisible()
    expect(within(durationCard).getByText('Valid baseline days: 7')).toBeVisible()
  })
})
