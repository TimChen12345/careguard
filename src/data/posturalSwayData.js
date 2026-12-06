import { createClient } from '../../lib/data/client'

function nextMonthStart(monthKey) {
  if (!/^\d{4}-(0[1-9]|1[0-2])$/.test(monthKey || '')) {
    throw new TypeError('monthKey must use YYYY-MM')
  }
  const [year, month] = monthKey.split('-').map(Number)
  return month === 12
    ? `${year + 1}-01-01`
    : `${year}-${String(month + 1).padStart(2, '0')}-01`
}

/** Fetch dashboard-ready daily sway results; raw IMU samples stay server-side. */
export async function fetchPosturalSwayMonth({
  datasetId,
  subjectId,
  protocolId,
  monthKey,
} = {}) {
  if (![datasetId, subjectId, protocolId].every((value) => typeof value === 'string' && value.trim())) {
    throw new TypeError('datasetId, subjectId, and protocolId are required')
  }

  const monthStart = `${monthKey}-01`
  const nextMonth = nextMonthStart(monthKey)
  const database = createClient()
  const { data, error } = await database
    .from('postural_sway_daily')
    .select('dataset_id,subject_id,protocol_id,report_date,source_type,algorithm_id,status,current_median_rms_g,baseline_median_rms_g,difference_g,relative_change_percent,low_window_count,medium_window_count,high_window_count,invalid_window_count,valid_window_support_seconds,lookback_days,minimum_baseline_days,baseline_valid_days,baseline_is_full_window,window_reports,result,calculated_at')
    .eq('dataset_id', datasetId)
    .eq('subject_id', subjectId)
    .eq('protocol_id', protocolId)
    .gte('report_date', monthStart)
    .lt('report_date', nextMonth)
    .order('report_date', { ascending: true })

  if (error) throw new Error(`Unable to load postural sway: ${error.message}`)
  return data ?? []
}
