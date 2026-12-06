import { REPORT_OFFSET_MS, reportDateKey, formatReportDateTime, isHistoricalSample } from '../utils/reportTime.mjs'
import { pad } from '../utils/time'

const STAGE_LABELS = {
  deep: 'Deep sleep',
  light: 'Light sleep',
  awake: 'Awake',
  rem: 'REM',
  other: 'Other',
}

const MOVE_LABELS = {
  none: 'None',
  slight: 'Slight',
  moderate: 'Moderate',
}

const DEFAULT_LIVE_DEVICE_ID = 863060076192434
const LIVE_SAMPLE_LIMIT = 60

const MONTH_NAMES = [
  'January',
  'February',
  'March',
  'April',
  'May',
  'June',
  'July',
  'August',
  'September',
  'October',
  'November',
  'December',
]

export function formatRecordDate(dateStr) {
  if (!dateStr) return '—'
  const [y, m, d] = dateStr.split('-').map(Number)
  return `${d} ${MONTH_NAMES[m - 1]} ${y}`
}

export function formatMonthLabel(monthKey) {
  const [y, m] = monthKey.split('-').map(Number)
  return `${MONTH_NAMES[m - 1]} ${y}`
}

export function getMonthOptions(csvRows) {
  const months = new Set()

  for (const row of csvRows) {
    if (row.date) {
      months.add(row.date.slice(0, 7))
    }
  }

  return [...months]
    .sort()
    .reverse()
    .map((value) => ({
      value,
      label: formatMonthLabel(value),
    }))
}

export async function loadSleepReport() {
 return { daily: await loadSleepCsv() }
}

export async function loadSleepVitalsLive({
  deviceId = DEFAULT_LIVE_DEVICE_ID,
  limit = LIVE_SAMPLE_LIMIT,
} = {}) {
  const params = new URLSearchParams({
    deviceId: String(deviceId),
    limit: String(limit),
  })
  const response = await fetch(`/api/sleep-vitals-live?${params}`, { cache: 'no-store' })
  const payload = await response.json().catch(() => null)

  if (!response.ok) {
    throw new Error(payload?.error || payload?.message || `Failed to load sleep vitals (${response.status})`)
  }

  const data = Array.isArray(payload) ? payload : []
  // Oldest → newest for charts
  return data.slice().reverse()
}

export async function loadSleepCsv() {
 const { createClient } = await import('../../lib/data/client.js')
 const {data,error} = await createClient().from('daily_sleep_summary').select('*').order('date',{ascending:false}).limit(1000)
 if(error) throw error
 return data
}

function timeFromSession(value) {
 if (!value) return '—'
 const date = new Date(value)
 return Number.isNaN(date.getTime()) ? '—' : date.toLocaleTimeString('en-GB',{hour:'2-digit',minute:'2-digit',timeZone:'Asia/Shanghai'})
}
function toNumber(value) {
 if (value === '' || value == null) return null
 const num = Number(value)
 return Number.isFinite(num) ? num : null
}

export function buildBlanketReport(monthKey, csvRows = []) {
  const realRows = csvRows.filter((row) => row.date?.startsWith(monthKey))

  const rows = realRows.map((realRow) => {
    const [y, m, d] = realRow.date.split('-').map(Number)
    const durationMin = toNumber(realRow.sleep_duration_min) ?? 0
    const efficiency = toNumber(realRow.sleep_efficiency) ?? 0
    const score = toNumber(realRow.sleep_score) ?? 0
    const avgHr = toNumber(realRow.avg_heart_rate) ?? 0
    const avgRr = toNumber(realRow.avg_respiratory_rate) ?? 0
    const bedExits = toNumber(realRow.bed_exit_count)
    const apneas = toNumber(realRow.apnea_count) ?? 0
    const roundedDuration = Math.round(durationMin)
    const hrs = Math.floor(roundedDuration / 60)
    const mins = roundedDuration % 60
    const ahi =
      durationMin <= 0 ? '—' : (apneas / (durationMin / 60)).toFixed(1)

    return {
      date: `${y}/${pad(m)}/${pad(d)}`,
      isoDate: realRow.date,
      bedtime: timeFromSession(realRow.session_start),
      wakeup: timeFromSession(realRow.session_end),
      duration: `${hrs}h ${mins}m`,
      efficiency: `${efficiency}%`,
      score,
      avgHr: `${avgHr} bpm`,
      avgRr: `${avgRr} br/min`,
      bedExits,
      apneas,
      ahi,
      durationMin: roundedDuration,
      efficiencyValue: efficiency,
      avgHrValue: avgHr,
      avgRrValue: avgRr,
      day: d,
      deviceId: realRow.device_id,
      sessionStart: realRow.session_start,
      sessionEnd: realRow.session_end,
    }
  })

  rows.sort((a, b) => a.isoDate.localeCompare(b.isoDate))

  const count = rows.length

  if (count === 0) {
    return {
      rows: [],
      summary: {
        avgDuration: '—',
        avgScore: '—',
        avgEfficiency: '—',
        avgHr: '—',
        avgRr: '—',
        totalApnea: 0,
        recordedNights: 0,
        nightsInPeriod: 0,
      },
    }
  }

  const sumDur = rows.reduce((sum, row) => sum + row.durationMin, 0)
  const sumScore = rows.reduce((sum, row) => sum + row.score, 0)
  const sumEff = rows.reduce((sum, row) => sum + row.efficiencyValue, 0)
  const sumHr = rows.reduce((sum, row) => sum + row.avgHrValue, 0)
  const sumRr = rows.reduce((sum, row) => sum + row.avgRrValue, 0)
  const sumApnea = rows.reduce((sum, row) => sum + row.apneas, 0)
  const avgDurMin = Math.round(sumDur / count)

  return {
    rows: [...rows].reverse(),
    summary: {
      avgDuration: `${Math.floor(avgDurMin / 60)}h ${avgDurMin % 60}m`,
      avgScore: Math.round(sumScore / count),
      avgEfficiency: Math.round(sumEff / count),
      avgHr: Math.round(sumHr / count),
      avgRr: Math.round(sumRr / count),
      totalApnea: sumApnea,
      recordedNights: count,
      nightsInPeriod: count,
    },
  }
}

function fmtClockFromTimestamp(timestamp) {
  if (!timestamp) return '—'
  const date = new Date(new Date(String(timestamp).includes('T') ? timestamp : timestamp.replace(' ', 'T')).getTime() + REPORT_OFFSET_MS)
  if (Number.isNaN(date.getTime())) return '—'
  return `${pad(date.getUTCHours())}:${pad(date.getUTCMinutes())}:${pad(date.getUTCSeconds())}`
}

function fmtDateTimeLocal(timestamp) {
  if (!timestamp) return '—'
  const date = new Date(new Date(timestamp).getTime() + REPORT_OFFSET_MS)
  if (Number.isNaN(date.getTime())) return '—'
  return `${date.getUTCFullYear()}-${pad(date.getUTCMonth() + 1)}-${pad(date.getUTCDate())} ${pad(date.getUTCHours())}:${pad(date.getUTCMinutes())}:${pad(date.getUTCSeconds())}`
}

function isoDateLocal(timestamp) {
  const date = timestamp ? new Date(timestamp) : new Date()
  return Number.isNaN(date.getTime()) ? null : reportDateKey(date)
}

function clamp(value, min, max) {
  return Math.max(min, Math.min(max, value))
}

/** Coarse relaxation score from successive HR sample deltas (live table has no HRV column). */
function hrvScoreFromHrSeries(hrSeries = []) {
  if (hrSeries.length < 2) return 58
  let sumSq = 0
  for (let i = 1; i < hrSeries.length; i += 1) {
    const delta = hrSeries[i] - hrSeries[i - 1]
    sumSq += delta * delta
  }
  const rmssd = Math.sqrt(sumSq / (hrSeries.length - 1))
  return Math.round(clamp(88 - rmssd * 7, 28, 96))
}

/** Approximate RSSI from sample freshness (live table has no Wi-Fi column). */
function wifiFromSampleAge(recordedAt) {
  const ageMs = Date.now() - new Date(recordedAt).getTime()
  if (!Number.isFinite(ageMs)) return -62
  if (ageMs < 3 * 60_000) return -46
  if (ageMs < 10 * 60_000) return -58
  return -72
}

export function buildVitalsFromLiveSamples(samples = [], { fetchedAt = new Date() } = {}) {
  if (!samples.length) return null

  const last = samples[samples.length - 1]
  const hr = Math.round(toNumber(last.heart_rate) ?? 0)
  const rr = Math.round(toNumber(last.respiratory_rate) ?? 0)
  const stage = STAGE_LABELS[last.sleep_stage] ?? 'Light sleep'
  const moveState = MOVE_LABELS[last.movement] ?? 'None'
  const recordedAt = last.recorded_at
  const recordDate = isoDateLocal(recordedAt)
  const stamp = fmtDateTimeLocal(recordedAt)
  const hrSeries = samples.map((point) => Math.round(toNumber(point.heart_rate) ?? 0))
  const rrSeries = samples.map((point) => Math.round(toNumber(point.respiratory_rate) ?? 0))
  const timestamps = samples.map((point) => point.recorded_at)

  return {
    hr,
    rr,
    hrv: hrvScoreFromHrSeries(hrSeries),
    wifi: wifiFromSampleAge(recordedAt),
    inBed: Boolean(last.in_bed),
    stage,
    moveState,
    apnea: 0,
    hrSeries,
    rrSeries,
    timestamps,
    recordDate,
    recordDateLabel: formatRecordDate(recordDate),
    deviceId: String(last.device_id ?? DEFAULT_LIVE_DEVICE_ID),
    deviceType: last.device_type ?? 'JLSP01',
    sessionStart: samples[0]?.recorded_at ?? '',
    sessionEnd: recordedAt ?? '',
    bedtime: fmtClockFromTimestamp(samples[0]?.recorded_at).slice(0, 5),
    sleepScore: null,
    bedExits: null,
    lastReport: stamp,
    pageRefresh: formatReportDateTime(fetchedAt),
    fetchedAt: new Date(fetchedAt).toISOString(),
    recordedAt,
    liveSimulation: last.generation_model === 'live_demo_v1',
    isHistorical: isHistoricalSample(recordedAt,fetchedAt),
    eqTime: stamp,
    rxTime: last.received_at ? formatReportDateTime(last.received_at) : null,
    chartStart: fmtClockFromTimestamp(samples[0]?.recorded_at),
    chartEnd: fmtClockFromTimestamp(recordedAt),
    trendPointCount: samples.length,
    source: samples.some(row=>row.source_type==='synthetic'||row.is_sample===true) ? 'synthetic' : 'device',
  }
}

export function buildVitalsFromSleepData(daily = [], trend = [], sampleCount = 60) {
  const session = daily[0]

  if (!session) {
    return null
  }

  const trendPoints = trend
    .filter((point) => point.heart_rate != null && point.respiratory_rate != null)
    .slice(-sampleCount)

  const lastPoint = trendPoints[trendPoints.length - 1] ?? {}
  const hr = Math.round(lastPoint.heart_rate ?? session.avg_heart_rate ?? 0)
  const rr = Math.round(lastPoint.respiratory_rate ?? session.avg_respiratory_rate ?? 0)
  const stage = STAGE_LABELS[lastPoint.sleep_stage] ?? 'Light sleep'
  const hrSeries = trendPoints.map((point) => Math.round(point.heart_rate))
  const rrSeries = trendPoints.map((point) => Math.round(point.respiratory_rate))
  const sessionStart = session.session_start ?? ''
  const sessionEnd = session.session_end ?? ''

  return {
    hr,
    rr,
    hrv: '—',
    wifi: '—',
    inBed: true,
    stage,
    moveState: 'None',
    apnea: toNumber(session.apnea_count) ?? 0,
    hrSeries,
    rrSeries,
    recordDate: session.date,
    recordDateLabel: formatRecordDate(session.date),
    deviceId: String(session.device_id ?? '—'),
    deviceType: session.device_type ?? '—',
    sessionStart,
    sessionEnd,
    bedtime: timeFromSession(sessionStart),
    sleepScore: toNumber(session.sleep_score),
    bedExits: toNumber(session.bed_exit_count),
    lastReport: sessionEnd ? formatReportDateTime(sessionEnd) : '—',
    pageRefresh: formatReportDateTime(new Date()),
    recordedAt: sessionEnd || session.date,
    isHistorical: true,
    eqTime: sessionEnd ? formatReportDateTime(sessionEnd) : '—',
    rxTime: session.received_at ? formatReportDateTime(session.received_at) : null,
    chartStart: fmtClockFromTimestamp(trendPoints[0]?.timestamp),
    chartEnd: fmtClockFromTimestamp(lastPoint.timestamp),
    trendPointCount: trendPoints.length,
    source: 'file',
  }
}
