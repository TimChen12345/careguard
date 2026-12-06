export function inactivityCardForDay(enrichment, dayDate, { status = 'ready', zh = false } = {}) {
  if (status === 'loading') {
    return {
      value: '—',
      unit: '',
      detail: zh ? '正在加载不活动数据…' : 'Loading inactivity data…',
      simulation: false,
    }
  }

  if (status === 'error' || enrichment?.errors?.inactivity) {
    return {
      value: '—',
      unit: '',
      detail: zh
        ? '不活动数据暂时不可用，请重试。'
        : 'Inactivity data unavailable. Please retry.',
      simulation: false,
    }
  }

  const daily = enrichment?.inactivity?.daily?.find((row) => row.date === dayDate)
  const monthly = enrichment?.inactivity?.monthly
  if (!daily && !monthly) {
    return {
      value: '—',
      unit: '',
      detail: 'No monitored motion data',
      simulation: false,
    }
  }

  if ((daily && daily.monitoredMinutes <= 0) || (!daily && monthly?.recordedDays === 0)) {
    return {
      value: '—',
      unit: '',
      detail: 'No monitored motion for this day',
      simulation: false,
    }
  }

  const longest = daily?.longestInactivityMinutes ?? monthly?.longestInactivityMinutes

  return {
    value: Number.isFinite(longest) ? Math.round(longest) : '—',
    unit: 'min',
    detail: zh
      ? '单次连续不活动时长，包含睡眠'
      : 'Single continuous period · includes sleep',
    simulation: false,
  }
}
