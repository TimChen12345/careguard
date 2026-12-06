export function formatStrideVariabilityCard(stride, error, zh = false) {
  const displayCount = (value) => {
    const count = Number(value)
    return Number.isInteger(count) && count >= 0
      ? count
      : (zh ? '未知' : 'unknown')
  }

  if (!stride) {
    return {
      value: '—',
      unit: '%',
      detail: error
        ? `Stride demo unavailable · ${error}`
        : (zh ? '步态变异演示未就绪' : 'Stride demo not loaded'),
      simulation: true,
    }
  }

  if (stride.status === 'insufficient_strides') {
    return {
      value: '—',
      unit: '%',
      detail: zh
        ? `步数不足（n=${displayCount(stride.valid_stride_count)}）· 演示`
        : `Not enough strides (n=${displayCount(stride.valid_stride_count)}) · Simulation`,
      simulation: true,
    }
  }

  if (!['ready', 'baseline_only'].includes(stride.status) || stride.stride_time_cv_percent == null) {
    return {
      value: '—',
      unit: '%',
      detail: zh
        ? '步态 CV 不可用 · 演示'
        : 'Stride CV unavailable · Simulation',
      simulation: true,
    }
  }

  const cv = Number(stride.stride_time_cv_percent)
  if (!Number.isFinite(cv)) {
    return {
      value: '—',
      unit: '%',
      detail: zh
        ? '步态 CV 不可用 · 演示'
        : 'Stride CV unavailable · Simulation',
      simulation: true,
    }
  }

  const count = displayCount(stride.valid_stride_count)
  const comparison = stride.baseline_comparison
  const cvComparison = comparison?.metrics?.stride_time_cv_percent
  const baselineCvCandidate = stride.baseline_stride_cv_percent
    ?? stride.baseline_stride_time_cv_percent
    ?? cvComparison?.baseline_value
    ?? cvComparison?.baseline_mean
    ?? cvComparison?.baseline_median
  const baselineCv = baselineCvCandidate == null ? null : Number(baselineCvCandidate)
  const baselineReady = Number.isFinite(baselineCv)
    && (cvComparison?.status ?? stride.stride_cv_baseline_status ?? stride.baseline_status) === 'ready'
  const baselineMonth = stride.baseline_month ?? comparison?.baseline_month
  const baselineDaysRaw = stride.baseline_valid_days ?? cvComparison?.baseline_valid_days
  const baselineDays = displayCount(baselineDaysRaw)
  const minimumBaselineDays = comparison?.minimum_baseline_days ?? cvComparison?.minimum_baseline_days
  const explicitDifference = stride.stride_cv_difference_pp
    ?? stride.stride_time_cv_difference_pp
    ?? cvComparison?.difference
  const difference = explicitDifference == null
    ? (baselineReady ? cv - baselineCv : null)
    : Number(explicitDifference)

  let detail
  if (baselineReady && Number.isFinite(difference)) {
    const sign = difference > 0 ? '+' : ''
    const baselineLabel = baselineMonth
      ? (zh ? `${baselineMonth} 基线` : `${baselineMonth} baseline`)
      : (zh ? '个人基线' : 'personal baseline')
    detail = zh
      ? `${sign}${difference.toFixed(1)} 个百分点较 ${baselineLabel} ${baselineCv.toFixed(1)}% · ${baselineDays ?? 0} 个基线日 · n=${count} · 演示`
      : `${sign}${difference.toFixed(1)} pp vs ${baselineLabel} ${baselineCv.toFixed(1)}% · ${baselineDays ?? 0} baseline days · n=${count} · Simulation`
  } else if (
    (cvComparison?.status ?? stride.stride_cv_baseline_status) === 'insufficient_baseline'
    && minimumBaselineDays != null
  ) {
    detail = zh
      ? `正在建立个人基线 · ${baselineDays ?? 0}/${minimumBaselineDays} 个有效日 · n=${count} · 演示`
      : `Building personal baseline · ${baselineDays ?? 0}/${minimumBaselineDays} valid days · n=${count} · Simulation`
  } else {
    detail = zh
      ? `个人基线不可用 · n=${count} · 演示`
      : `Personal baseline unavailable · n=${count} · Simulation`
  }

  return {
    value: cv.toFixed(1),
    unit: '%',
    detail,
    simulation: true,
  }
}
