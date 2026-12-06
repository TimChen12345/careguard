import { createClient } from '../../lib/data/client'

function monthStart(monthKey) {
  if (!/^\d{4}-\d{2}$/.test(monthKey)) {
    throw new TypeError('monthKey must use YYYY-MM')
  }
  return `${monthKey}-01`
}

/**
 * Fetches an already-calculated monthly turning-stability result.
 * The raw 30 Hz analysis runs in the server-side Python pipeline, not here.
 */
export async function fetchTurningStability(subjectId, monthKey) {
  if (!subjectId) throw new TypeError('subjectId is required')

  const database = createClient()
  const { data, error } = await database
    .from('turning_stability_monthly')
    .select('subject_id,report_month,baseline_month,overall_score,score_change,scored_turn_count,unscored_turn_count,scoring_coverage_percent,detected_turn_counts,groups,feature_medians,quality,result,calculated_at')
    .eq('subject_id', subjectId)
    .eq('report_month', monthStart(monthKey))
    .maybeSingle()

  if (error) throw new Error(`Unable to load turning stability: ${error.message}`)
  return data
}

/**
 * Fetches per-day turning-stability scores for a month (same maths as monthly_score.py).
 */
export async function fetchTurningStabilityDaily(subjectId, monthKey) {
  if (!subjectId) throw new TypeError('subjectId is required')
  if (!/^\d{4}-\d{2}$/.test(monthKey)) {
    throw new TypeError('monthKey must use YYYY-MM')
  }

  const database = createClient()
  const start = `${monthKey}-01`
  const [year, month] = monthKey.split('-').map(Number)
  const end = new Date(Date.UTC(year, month, 1)).toISOString().slice(0, 10)

  const { data, error } = await database
    .from('turning_stability_daily')
    .select(
      'subject_id,report_date,baseline_month,overall_score,score_change,scored_turn_count,unscored_turn_count,scoring_coverage_percent,detected_turn_counts,groups,status,calculated_at',
    )
    .eq('subject_id', subjectId)
    .gte('report_date', start)
    .lt('report_date', end)
    .order('report_date', { ascending: true })

  if (error) {
    // Table may not exist until the daily migration is applied.
    throw new Error(`Unable to load daily turning stability: ${error.message}`)
  }
  return data ?? []
}

