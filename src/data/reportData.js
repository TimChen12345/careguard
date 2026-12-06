import { pad } from '../utils/time'
import { createClient } from '../../lib/data/client'

function daysInMonth(y, m) {
  return new Date(y, m, 0).getDate()
}

function formatTime(value) {
  if (!value) return '—'
  // Old SQL exports without a zone are local wall times; ISO instants need conversion.
  if (!/(Z|[+-]\d{2}:?\d{2})$/i.test(value)) return value.split(/[T ]/)[1]?.slice(0,5) || '—'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? '—' : date.toLocaleTimeString('en-GB',{hour:'2-digit',minute:'2-digit',timeZone:'Asia/Shanghai'})
}

export function buildBlanketReport(monthKey, csvRows = []) {
  const [y, m] = monthKey.split('-').map(Number)

  const realRows = csvRows.filter((row) =>
    row.date?.startsWith(monthKey)
  )

  if (realRows.length === 0) {
    return {
      rows: [],
      summary: {
        avgDuration: '—',
        avgScore: '—',
        avgEfficiency: '—',
        avgHr: '—',
        avgRr: '—',
        totalApnea: '—',
        recordedNights: 0,
        nightsInPeriod: daysInMonth(y, m),
      },
    }
  }

  const rows = []
  let sumDur = 0
  let sumScore = 0
  let sumHr = 0
  let sumRr = 0
  let sumEff = 0
  let sumApnea = 0
  let count = 0

  const days = realRows.map((row) => Number(row.date.split('-')[2]))

  for (const d of days) {
    let bedtime = '—'
    let wakeup = '—'

    let durationMin = 0
    let efficiency = 0
    let score = 0

    let avgHr = 0
    let avgRr = 0

    let bedExits = null

    let apneas = null

    const dateKey = `${y}-${pad(m)}-${pad(d)}`

    const realRow = realRows.find(
      (row) => row.date === dateKey
    )

    if (realRow) {
      const realDuration = Number(
        realRow.sleep_duration_min
      )

      const realEfficiency = Number(
        realRow.sleep_efficiency
      )

      const realScore = Number(
        realRow.sleep_score
      )

      const realHr = Number(
        realRow.avg_heart_rate
      )

      const realRr = Number(
        realRow.avg_respiratory_rate
      )

      const realBedExits = Number(
        realRow.bed_exit_count
      )

      const rawApnea =
        realRow.apnea_count

      const realApneas =
        rawApnea === '' ||
        rawApnea == null
          ? NaN
          : Number(rawApnea)

      bedtime = formatTime(realRow.session_start)
      wakeup = formatTime(realRow.session_end)

      if (Number.isFinite(realDuration)) {
        durationMin = realDuration
      }

      if (Number.isFinite(realEfficiency)) {
        efficiency = realEfficiency
      }

      if (Number.isFinite(realScore)) {
        score = realScore
      }

      if (Number.isFinite(realHr)) {
        avgHr = realHr
      }

      if (Number.isFinite(realRr)) {
        avgRr = realRr
      }

      if (Number.isFinite(realBedExits)) {
        bedExits = realBedExits
      }

      if (Number.isFinite(realApneas)) {
        apneas = realApneas
      }
    }

    const ahi =
      apneas == null ||
      durationMin <= 0
        ? '—'
        : (
            apneas /
            (durationMin / 60)
          ).toFixed(1)

    sumDur += durationMin
    sumScore += score
    sumHr += avgHr
    sumRr += avgRr
    sumEff += efficiency

    if (apneas != null) {
      sumApnea += apneas
    }

    count++

    const roundedDuration = Math.round(
      durationMin
    )

    const hrs = Math.floor(
      roundedDuration / 60
    )

    const mins =
      roundedDuration % 60

    rows.push({
      date:
        `${y}/${pad(m)}/${pad(d)}`,

      bedtime,

      wakeup,

      duration:
        `${hrs}h ${mins}m`,

      efficiency:
        `${efficiency}%`,

      score,

      avgHr:
        `${avgHr} bpm`,

      avgRr:
        `${avgRr} br/min`,

      bedExits,
      apneas,
      ahi,

      durationMin,
      efficiencyValue: efficiency,
      avgHrValue: avgHr,
      avgRrValue: avgRr,
      day: d,
    })
  }

  const avgDurMin = Math.round(
    sumDur / count
  )

  const avgH = Math.floor(
    avgDurMin / 60
  )

  const avgM =
    avgDurMin % 60

  return {
    rows: rows.reverse(),

    summary: {
        avgDuration:
        `${avgH}h ${avgM}m`,

      avgDurationMin: avgDurMin,

      avgScore:
        Math.round(
          sumScore / count
        ),

      avgEfficiency:
        Math.round(
          sumEff / count
        ),

      avgHr:
        Math.round(
          sumHr / count
        ),

      avgRr:
        Math.round(
          sumRr / count
        ),

      totalApnea:
        sumApnea,

      avgApnea:
        roundSleepValue(sumApnea / count),

      recordedNights:
        count,

      nightsInPeriod:
        daysInMonth(y, m),
    },
  }
}

export const MONTH_OPTIONS = [
  {
    value: '2026-08',
    label: 'August 2026'
  },
  {
    value: '2026-07',
    label: 'July 2026'
  },
  {
    value: '2026-06',
    label: 'June 2026'
  },
  {
    value: '2026-05',
    label: 'May 2026'
  },
]

export async function loadMonthlySleepData(monthKey) {
  const [year, month] = monthKey.split('-').map(Number)
  const database = createClient()

  const startDate = `${monthKey}-01`
  const endDate = new Date(Date.UTC(year, month, 1))
    .toISOString()
    .slice(0, 10)

  const { data, error } = await database
    .from('daily_sleep_summary')
    .select('*')
    .gte('date', startDate)
    .lt('date', endDate)
    .order('date', { ascending: false })

  if (error) throw error

  return data ?? []
}

export function getPreviousMonth(monthKey) {
  const [year, month] = monthKey.split('-').map(Number)

  return new Date(Date.UTC(year, month - 2, 1)).toISOString().slice(0, 7)
}

function sleepNumber(value) {
  if (value == null || String(value).trim() === '') {
    return null
  }

  const number = Number(value)

  return Number.isFinite(number) ? number : null
}

function roundSleepValue(value) {

  return Math.round(value * 100) / 100
}

export function buildSleepBaseline(monthKey, previousRows, deviceId) {
  if (deviceId == null || String(deviceId).trim() === '') {

    throw new Error('A device ID is required for the sleep baseline.')
  }

  const previousMonth = getPreviousMonth(monthKey)
  const minimumDays = 7

  const monthRows = previousRows.filter((row) =>String(row.device_id) === String(deviceId) && row.date?.startsWith(`${previousMonth}-`))

  // Count each date only once.
  const dailyRows = new Map()

  for (const row of monthRows) {
    const duration = sleepNumber(row.sleep_duration_min)

    if (duration !== null && duration > 0) {
      dailyRows.set(row.date, row)
    }
  }

  const validRows = [...dailyRows.values()]

  const baseline = {
    deviceId: String(deviceId),
    month: previousMonth,
    validDays: validRows.length,
    minimumDays,
    status: 'ready',
    message: '',
    metrics: {},
  }

  if (monthRows.length === 0) {
    baseline.status = 'missing_previous_month'
    baseline.message = 'Previous month data is missing.'
    return baseline
  }

  if (validRows.length < minimumDays) {
    baseline.status = 'insufficient_data'
    baseline.message = `Only ${validRows.length} valid days are available. At least 7 are required.`

    return baseline
  }

  const fields = [
    'sleep_duration_min',
    'sleep_score',
    'sleep_efficiency',
    'avg_heart_rate',
    'avg_respiratory_rate',
    'bed_exit_count',
    'apnea_count',
  ]

  for (const field of fields) {
    const values = []

    for (const row of validRows) {
      const value = sleepNumber(row[field])

      if (value === null || value < 0) continue

      if (['avg_heart_rate', 'avg_respiratory_rate'].includes(field) && value === 0) {

        continue
      }

      if (['sleep_score', 'sleep_efficiency'].includes(field) && value > 100) {

        continue
      }

      values.push(value)
    }

    if (values.length < minimumDays) {
      baseline.metrics[field] = {
        status: 'insufficient_data',
        validDays: values.length,
        mean: null,
        std: null,
        min: null,
        max: null,
      }
      continue
    }

    const mean = values.reduce((total, value) => total + value, 0) / values.length

    const variance = values.reduce((total, value) => total + (value - mean) ** 2, 0) / (values.length - 1)

    baseline.metrics[field] = {
      status: 'ready',
      validDays: values.length,
      mean: roundSleepValue(mean),
      std: roundSleepValue(Math.sqrt(variance)),
      min: roundSleepValue(Math.min(...values)),
      max: roundSleepValue(Math.max(...values)),
    }
  }

  baseline.message = `Based on ${baseline.validDays} valid days from ${previousMonth}.`

  return baseline
}

export function compareSleepDay(record, baseline) {
  if (!record || baseline?.status !== 'ready') return null
  if (String(record.device_id) !== baseline.deviceId) return null
  if (!record.date || getPreviousMonth(record.date.slice(0, 7)) !== baseline.month) return null

  const duration = sleepNumber(record.sleep_duration_min)
  if (duration === null || duration <= 0) return null

  const comparison = {}

  for (const [field, metric] of Object.entries(baseline.metrics)) {
    const current = sleepNumber(record[field])
    let valid = current !== null && current >= 0

    if (['avg_heart_rate', 'avg_respiratory_rate'].includes(field) && current === 0) valid = false
    if (['sleep_score', 'sleep_efficiency'].includes(field) && current > 100) valid = false

    const average = sleepNumber(metric.mean)
    const baselineReady = metric.status === 'ready' && average !== null
    const status = !valid ? 'missing_current' : !baselineReady ? 'insufficient_baseline' : 'ready'
    const change = status === 'ready' ? current - average : null
    const percent = change !== null && average !== 0 ? change / average * 100 : null

    comparison[field] = {
      status,
      current: valid ? roundSleepValue(current) : null,
      baseline: baselineReady ? average : null,
      validDays: metric.validDays,
      change: change === null ? null : roundSleepValue(change),
      percent: percent === null ? null : roundSleepValue(percent),
    }
  }

  return comparison
}

export function compareSleepOverview(summary, baseline) {
  if (!summary || baseline?.status !== 'ready' || !summary.recordedNights) return null

  const currentValues = {
    sleep_duration_min: summary.avgDurationMin,
    sleep_score: summary.avgScore,
    sleep_efficiency: summary.avgEfficiency,
    avg_heart_rate: summary.avgHr,
    avg_respiratory_rate: summary.avgRr,
    apnea_count: summary.avgApnea,
  }

  const comparison = {}

  for (const [field, metric] of Object.entries(baseline.metrics)) {
    const current = sleepNumber(currentValues[field])
    let valid = current !== null && current >= 0

    if (['avg_heart_rate', 'avg_respiratory_rate'].includes(field) && current === 0) valid = false
    if (['sleep_score', 'sleep_efficiency'].includes(field) && current > 100) valid = false

    const average = sleepNumber(metric.mean)
    const baselineReady = metric.status === 'ready' && average !== null
    const status = !valid ? 'missing_current' : !baselineReady ? 'insufficient_baseline' : 'ready'
    const change = status === 'ready' ? current - average : null
    const percent = change !== null && average !== 0 ? (change / average) * 100 : null

    comparison[field] = {
      status,
      current: valid ? roundSleepValue(current) : null,
      baseline: baselineReady ? average : null,
      validDays: metric.validDays,
      change: change === null ? null : roundSleepValue(change),
      percent: percent === null ? null : roundSleepValue(percent),
    }
  }

  return comparison
}

export function formatSleepBaselineDelta(comparison, field, zh = false) {
  const item = comparison?.[field]
  if (!item || item.status !== 'ready' || item.change == null) {
    return zh ? '基线未就绪' : 'Baseline pending'
  }

  const rounded = Math.round(item.change)
  const sign = rounded >= 0 ? '+' : ''

  if (field === 'sleep_duration_min') {
    return `${sign}${rounded} ${zh ? '分钟较上月' : 'min vs last month'}`
  }
  if (field === 'sleep_score') {
    return `${sign}${rounded} ${zh ? '分较上月' : 'points vs last month'}`
  }
  if (field === 'sleep_efficiency') {
    return `${sign}${rounded} ${zh ? '个百分点较上月' : 'pp vs last month'}`
  }
  if (field === 'avg_heart_rate') {
    return `${sign}${rounded} ${zh ? '次/分较上月' : 'bpm vs last month'}`
  }
  if (field === 'avg_respiratory_rate') {
    return `${sign}${rounded} ${zh ? '次/分较上月' : 'br/min vs last month'}`
  }
  if (field === 'apnea_count') {
    const apneaSign = item.change >= 0 ? '+' : ''
    return `${apneaSign}${item.change.toFixed(1)} ${zh ? '次/晚较上月' : 'per night vs last month'}`
  }

  return `${sign}${rounded} ${zh ? '较上月' : 'vs last month'}`
}