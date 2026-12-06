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

/** Fetch dashboard-ready stride assessments; raw IMU samples stay server-side. */
export async function fetchStrideVariabilityMonth({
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
    .from('stride_variability_daily')
    .select('dataset_id,subject_id,protocol_id,report_date,source_type,algorithm_id,model_id,status,classification,high_variability_score,mean_stride_time_s,stride_time_std_s,stride_time_cv_percent,valid_stride_count,analysis_duration_s,recording_duration_s,mean_step_time_s,median_step_time_s,step_time_std_s,step_time_cv_percent,mean_step_length_m,median_step_length_m,step_length_std_m,step_length_cv_percent,valid_step_count,valid_length_step_count,length_method,baseline_month,baseline_status,baseline_valid_days,baseline_valid_steps,baseline_mean_step_time_s,baseline_mean_step_length_m,step_time_difference_s,step_time_change_percent,step_length_difference_m,step_length_change_percent,baseline_comparison,quality,features,result,calculated_at')
    .eq('dataset_id', datasetId)
    .eq('subject_id', subjectId)
    .eq('protocol_id', protocolId)
    .gte('report_date', monthStart)
    .lt('report_date', nextMonth)
    .order('report_date', { ascending: true })

  if (error) throw new Error(`Unable to load stride variability: ${error.message}`)
  return data ?? []
}

/** Fetch derived step events for a report; this never exposes raw IMU samples. */
export async function fetchStrideStepEvents({
  datasetId,
  subjectId,
  protocolId,
  reportDate,
  recordingId,
} = {}) {
  if (![datasetId, subjectId, protocolId, reportDate].every((value) => typeof value === 'string' && value.trim())) {
    throw new TypeError('datasetId, subjectId, protocolId, and reportDate are required')
  }
  if (!/^\d{4}-(0[1-9]|1[0-2])-([0-2]\d|3[01])$/.test(reportDate)) {
    throw new TypeError('reportDate must use YYYY-MM-DD')
  }

  const database = createClient()
  let query = database
    .from('stride_step_events')
    .select('dataset_id,subject_id,protocol_id,recording_date,recording_id,step_index,start_time_s,end_time_s,event_time_s,step_time_s,step_length_m,length_method,quality,source_type,algorithm_id,calculated_at')
    .eq('dataset_id', datasetId)
    .eq('subject_id', subjectId)
    .eq('protocol_id', protocolId)
    .eq('recording_date', reportDate)
    .order('recording_id', { ascending: true })
    .order('step_index', { ascending: true })

  if (recordingId !== undefined) {
    if (typeof recordingId !== 'string' || !recordingId.trim()) {
      throw new TypeError('recordingId must be a non-empty string when provided')
    }
    query = query.eq('recording_id', recordingId)
  }

  const { data, error } = await query
  if (error) throw new Error(`Unable to load stride step events: ${error.message}`)
  return data ?? []
}
