import { loadMonthlyInactivity } from './inactivityDataAdapter'
import { pickOverviewMotionDay } from './motionData'
import { fetchPosturalSwayMonth } from './posturalSwayData'
import { fetchStrideVariabilityMonth } from './strideVariabilityData'
import { formatStrideVariabilityCard } from './strideVariabilityDisplay'
import { fetchTurningStability, fetchTurningStabilityDaily } from './turningStabilityData'

export { inactivityCardForDay } from './inactivityDisplay'

/** Dataset/protocol identifiers; subject identity always comes from the account report. */
export const OVERVIEW_DEMO = Object.freeze({
  turningSubjectId: 'SYN-NORMAL-OLDER-001',
  sway: {
    datasetId: 'postural_sway',
    subjectId: 'SYN-SWAY-DEMO-001',
    protocolId: 'opensim_moco_chest_standing_20s_50hz_v1',
  },
  stride: {
    datasetId: 'stride_baseline_demo_v2',
    subjectId: 'SYN-STRIDE-BASELINE-001',
    protocolId: 'synthetic_chest_walk_60s_50hz_baseline_v1',
  },
})

function monthKeyFromReport(report) {
  const fromRow = report?.rows?.[0]?.date || report?.rows?.at?.(-1)?.date
  if (fromRow) return String(fromRow).slice(0, 7)
  const fromSummary = report?.summary?.startDate || report?.summary?.endDate
  if (fromSummary) return String(fromSummary).slice(0, 7)
  return null
}

function pickStrideRow(rows, preferredDate) {
  if (!rows?.length) return null
  if (preferredDate) {
    const match = rows.find((row) => String(row.report_date).slice(0, 10) === preferredDate)
    if (match) return match
  }
  const ready = [...rows].reverse().find((row) => ['ready', 'baseline_only'].includes(row.status))
  return ready || rows.at(-1)
}

function pickSwayRow(rows, preferredDate) {
  if (!rows?.length) return null
  if (preferredDate) {
    const match = rows.find((row) => String(row.report_date).slice(0, 10) === preferredDate)
    if (match) return match
  }
  const ready = [...rows].reverse().find((row) => row.status === 'ready')
  return ready || rows.at(-1)
}

/**
 * Load overview enrichment for the report month.
 * All metrics use the same account subject; owner filtering is enforced by the API.
 */
export async function loadMotionOverviewEnrichment(report, accountSubjectId) {
  const monthKey = monthKeyFromReport(report)
  const subjectId = accountSubjectId || report?.summary?.profile?.userId
  if (!monthKey || !subjectId) {
    return { status: 'empty', monthKey: null, subjectId, inactivity: null, turning: null, swayRows: [], strideRows: [] }
  }

  // Match overview KPIs: last completed day (yesterday), not in-progress today.
  const preferredDate = pickOverviewMotionDay(report?.rows)?.date
    ?? report?.rows?.at?.(-1)?.date
    ?? null

  const [inactivityResult, turningResult, turningDailyResult, swayResult, strideResult] = await Promise.allSettled([
    loadMonthlyInactivity({ subjectId, monthKey, minimumSignalQuality: 0.8 }),
    fetchTurningStability(subjectId, monthKey),
    fetchTurningStabilityDaily(subjectId, monthKey),
    fetchPosturalSwayMonth({ ...OVERVIEW_DEMO.sway, subjectId: subjectId, monthKey }),
    fetchStrideVariabilityMonth({ ...OVERVIEW_DEMO.stride, subjectId: subjectId, monthKey }),
  ])

  const inactivity = inactivityResult.status === 'fulfilled' ? inactivityResult.value : null
  const turning = turningResult.status === 'fulfilled' ? turningResult.value : null
  let turningDaily = turningDailyResult.status === 'fulfilled' ? (turningDailyResult.value ?? []) : []
  // Fallback: daily scores embedded on monthly.result.daily_scores (no table yet).
  if (!turningDaily.length && Array.isArray(turning?.result?.daily_scores)) {
    turningDaily = turning.result.daily_scores.map((row) => ({
      ...row,
      report_date: String(row.report_date).slice(0, 10),
    }))
  }
  const swayRows = swayResult.status === 'fulfilled' ? (swayResult.value ?? []) : []
  const strideRows = strideResult.status === 'fulfilled' ? (strideResult.value ?? []) : []

  return {
    status: 'ready',
    monthKey,
    subjectId,
    preferredDate,
    inactivity,
    turning,
    turningDaily,
    sway: pickSwayRow(swayRows, preferredDate),
    stride: pickStrideRow(strideRows, preferredDate),
    errors: {
      inactivity: inactivityResult.status === 'rejected' ? true : null,
      turning: turningResult.status === 'rejected' ? turningResult.reason?.message : null,
      turningDaily: turningDailyResult.status === 'rejected' ? turningDailyResult.reason?.message : null,
      sway: swayResult.status === 'rejected' ? swayResult.reason?.message : null,
      stride: strideResult.status === 'rejected' ? strideResult.reason?.message : null,
    },
  }
}

export function strideCardForDay(enrichment, _day, zh = false) {
  return formatStrideVariabilityCard(
    enrichment?.stride,
    enrichment?.errors?.stride,
    zh,
  )
}

/**
 * Prefer that day's scored stability; fall back to the month overall score
 * (monthly_score.py / turning_stability_monthly).
 */
export function turningStabilityForDate(enrichment, dayDate) {
  const daily = enrichment?.turningDaily?.find(
    (row) => String(row.report_date).slice(0, 10) === dayDate,
  )
  if (daily && daily.overall_score != null) {
    return {
      score: Number(daily.overall_score),
      coverage: daily.scoring_coverage_percent,
      scored: daily.scored_turn_count,
      status: daily.status,
      grain: 'daily',
      baselineMonth: daily.baseline_month,
      scoreChange: daily.score_change,
    }
  }
  const turning = enrichment?.turning
  if (turning && turning.overall_score != null) {
    return {
      score: Number(turning.overall_score),
      coverage: turning.scoring_coverage_percent,
      scored: turning.scored_turn_count,
      status: 'month',
      grain: 'month',
      baselineMonth: turning.baseline_month,
      scoreChange: turning.score_change,
    }
  }
  return null
}

/** @deprecated use turningStabilityCardForDay */
export function turnsCardForDay(enrichment, day, zh = false) {
  return turningStabilityCardForDay(enrichment, day, zh)
}

export function turningStabilityCardForDay(enrichment, day, zh = false) {
  const turning = enrichment?.turning
  const resolved = turningStabilityForDate(enrichment, day?.date)

  if (!resolved) {
    return {
      value: '—',
      unit: '/100',
      detail: enrichment?.errors?.turning
        ? (zh ? `转身稳定性不可用 · ${enrichment.errors.turning}` : `Unavailable · ${enrichment.errors.turning}`)
        : (zh ? '本月尚无稳定性结果 · 演示' : 'No stability result · Simulation'),
      simulation: true,
    }
  }

  const rounded = Math.round(resolved.score)
  const change = resolved.scoreChange
  const delta = change?.difference_points
  const deltaText = Number.isFinite(Number(delta))
    ? `${Number(delta) > 0 ? '+' : ''}${Number(delta).toFixed(1)} ${zh ? '较基线' : 'vs baseline'}`
    : null
  const grainLabel = resolved.grain === 'daily'
    ? (zh ? '当日相对个人基线' : 'Day vs personal baseline')
    : (zh ? '月度相对个人基线' : 'Month vs personal baseline')
  const coverage = resolved.coverage != null ? Math.round(Number(resolved.coverage)) : null
  const scored = resolved.scored != null ? Math.round(Number(resolved.scored)) : null

  return {
    value: rounded,
    unit: '/100',
    detail: [
      deltaText,
      scored != null ? (zh ? `已评分 ${scored} 次转身` : `${scored} scored turns`) : null,
      coverage != null ? (zh ? `覆盖 ${coverage}%` : `${coverage}% coverage`) : null,
      grainLabel,
      zh ? '演示' : 'Simulation',
    ].filter(Boolean).join(' · '),
    simulation: Boolean(turning) || Boolean(enrichment?.errors?.turning) || Boolean(enrichment?.turningDaily?.length),
  }
}

/** Attach turningStabilityScore onto motion day rows for trends / daily table. */
export function mergeTurningStabilityIntoRows(rows, enrichment) {
  if (!rows?.length) return rows ?? []
  const monthScore = enrichment?.turning?.overall_score != null
    ? Number(enrichment.turning.overall_score)
    : null
  const baselineScore = Number(enrichment?.turning?.score_change?.baseline_score)
  return rows.map((row) => {
    const resolved = turningStabilityForDate(enrichment, row.date)
    const score = resolved?.score ?? monthScore
    return {
      ...row,
      turningStabilityScore: score != null && Number.isFinite(score) ? score : null,
      turningStabilityBaselineScore: Number.isFinite(baselineScore) ? baselineScore : null,
      turningStabilityGrain: resolved?.grain ?? (monthScore != null ? 'month' : null),
    }
  })
}

/** Inject personal turning-stability baseline into motion baseline metrics. */
export function mergeTurningStabilityIntoBaseline(baseline, enrichment) {
  if (!baseline || baseline.status !== 'ready') return baseline
  const mean = Number(enrichment?.turning?.score_change?.baseline_score)
  if (!Number.isFinite(mean)) return baseline
  return {
    ...baseline,
    metrics: {
      ...baseline.metrics,
      turningStabilityScore: {
        status: 'ready',
        validDays: baseline.validDays,
        mean: Math.round(mean * 100) / 100,
        std: null,
        min: Math.round(mean * 100) / 100,
        max: Math.round(mean * 100) / 100,
      },
    },
  }
}

export function swayCardForDay(enrichment, zh = false) {
  const sway = enrichment?.sway
  if (!sway) {
    return {
      value: '—',
      unit: 'g',
      detail: enrichment?.errors?.sway
        ? `Unavailable · ${enrichment.errors.sway}`
        : (zh ? '暂无站立评估数据 · 演示' : 'No standing assessment data · Simulation'),
      simulation: true,
    }
  }

  const rms = sway.current_median_rms_g
  const main = {
    value: rms == null ? '—' : Number(rms).toFixed(3),
    unit: 'g',
    simulation: true,
  }

  if (sway.status === 'ready' && sway.relative_change_percent != null) {
    const change = Number(sway.relative_change_percent)
    const sign = change > 0 ? '+' : ''
    return {
      ...main,
      detail: zh
        ? `相对变化 ${sign}${change.toFixed(1)}% · 基线 ${sway.baseline_valid_days ?? 0} 天 · 演示`
        : `${sign}${change.toFixed(1)}% vs reference · ${sway.baseline_valid_days ?? 0} baseline days · Simulation`,
    }
  }

  if (sway.status === 'insufficient_baseline') {
    return {
      ...main,
      detail: zh
        ? `正在建立参考（${sway.baseline_valid_days ?? 0}/${sway.minimum_baseline_days ?? '?'} 天）· 演示`
        : `Building reference (${sway.baseline_valid_days ?? 0}/${sway.minimum_baseline_days ?? '?'} days) · Simulation`,
    }
  }

  return {
    ...main,
    detail: zh
      ? `状态 ${sway.status || 'unavailable'} · 演示`
      : `Status: ${sway.status || 'unavailable'} · Simulation`,
  }
}
