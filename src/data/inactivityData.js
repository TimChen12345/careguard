const STANDARD_GRAVITY = 9.81

export const DEFAULT_INACTIVE_ACTIVITIES = Object.freeze([
  'inactive',
  'rest',
  'sleep',
  'lying',
  'sitting',
  'standing',
])

export const DEFAULT_INACTIVITY_OPTIONS = Object.freeze({
  inactiveActivities: DEFAULT_INACTIVE_ACTIVITIES,
  minimumSignalQuality: 0,
  requiredWearStatus: 'WORN',
  defaultWindowMinutes: 1,
  minimumAllowedGapMinutes: 1.5,
  gapMultiplier: 1.5,
})

function finiteNumber(value) {
  if (value === null || value === undefined || value === '') return null
  const parsed = Number(value)
  return Number.isFinite(parsed) ? parsed : null
}

function round(value, places = 6) {
  const scale = 10 ** places
  return Math.round((value + Number.EPSILON) * scale) / scale
}

export function normalizeInactivityActivity(row) {
  return String(row?.activity || row?.label || '')
    .trim()
    .toLowerCase()
    .replaceAll(' ', '_')
    .replaceAll('-', '_')
}

export function calculateInactivityMotion(row) {
  const acceleration = ['acc_x', 'acc_y', 'acc_z'].map((field) => finiteNumber(row?.[field]))
  const gyroscope = ['gyro_x', 'gyro_y', 'gyro_z'].map((field) => finiteNumber(row?.[field]))

  return {
    accelerationMagnitudeG: acceleration.every((value) => value !== null)
      ? Math.sqrt(acceleration.reduce((sum, value) => sum + value ** 2, 0)) / STANDARD_GRAVITY
      : null,
    gyroscopeMagnitude: gyroscope.every((value) => value !== null)
      ? Math.sqrt(gyroscope.reduce((sum, value) => sum + value ** 2, 0))
      : null,
  }
}

function mergeOptions(options) {
  const merged = { ...DEFAULT_INACTIVITY_OPTIONS, ...options }
  merged.inactiveActivities = new Set(
    (options.inactiveActivities || DEFAULT_INACTIVITY_OPTIONS.inactiveActivities)
      .map((activity) => normalizeInactivityActivity({ activity })),
  )

  if (!Number.isFinite(merged.minimumSignalQuality) || merged.minimumSignalQuality < 0 || merged.minimumSignalQuality > 1) {
    throw new RangeError('minimumSignalQuality must be between 0 and 1')
  }
  if (!Number.isFinite(merged.defaultWindowMinutes) || merged.defaultWindowMinutes <= 0) {
    throw new RangeError('defaultWindowMinutes must be positive')
  }
  if (!Number.isFinite(merged.minimumAllowedGapMinutes) || merged.minimumAllowedGapMinutes < 0) {
    throw new RangeError('minimumAllowedGapMinutes cannot be negative')
  }
  if (!Number.isFinite(merged.gapMultiplier) || merged.gapMultiplier <= 0) {
    throw new RangeError('gapMultiplier must be positive')
  }
  return merged
}

function parseRecord(row, index, config) {
  const timestampValue = row?.recorded_at || row?.timestamp
  const timestampMs = Date.parse(timestampValue)
  if (!Number.isFinite(timestampMs)) return null

  const configuredWindow = finiteNumber(row?.window_minutes)
  const windowMinutes = configuredWindow !== null && configuredWindow > 0
    ? configuredWindow
    : config.defaultWindowMinutes
  const signalQuality = finiteNumber(row?.signal_quality)
  const hasAcceptableSignal = signalQuality === null || signalQuality >= config.minimumSignalQuality
  const hasRequiredWearStatus = config.requiredWearStatus === null
    || String(row?.wear_status || '').toUpperCase() === String(config.requiredWearStatus).toUpperCase()
  const activity = normalizeInactivityActivity(row)

  return {
    index,
    subjectId: row?.subject_id ? String(row.subject_id) : null,
    timestampMs,
    endMs: timestampMs + windowMinutes * 60_000,
    windowMinutes,
    activity,
    valid: hasAcceptableSignal && hasRequiredWearStatus && activity.length > 0,
    inactive: config.inactiveActivities.has(activity),
    motion: calculateInactivityMotion(row),
  }
}

function addSupportedInterval(intervals, startMs, endMs) {
  const last = intervals.at(-1)
  if (last && startMs <= last.endMs) last.endMs = Math.max(last.endMs, endMs)
  else intervals.push({ startMs, endMs })
}

function supportedMinutes(intervals) {
  return intervals.reduce((total, interval) => total + (interval.endMs - interval.startMs) / 60_000, 0)
}

function mean(values) {
  return values.length ? values.reduce((sum, value) => sum + value, 0) / values.length : null
}

function finishPeriod(period) {
  if (!period) return null
  const accelerationMean = mean(period.accelerationValues)
  const gyroscopeMean = mean(period.gyroscopeValues)
  return {
    subjectId: period.subjectId,
    start: new Date(period.startMs).toISOString(),
    end: new Date(period.endMs).toISOString(),
    durationMinutes: round(supportedMinutes(period.supportedIntervals)),
    recordCount: period.recordCount,
    activities: [...period.activities].sort(),
    meanAccelerationMagnitudeG: accelerationMean === null ? null : round(accelerationMean),
    meanGyroscopeMagnitude: gyroscopeMean === null ? null : round(gyroscopeMean),
    maxGyroscopeMagnitude: period.gyroscopeValues.length
      ? round(Math.max(...period.gyroscopeValues))
      : null,
    _supportedIntervals: period.supportedIntervals,
  }
}

function utcDateKey(timestampMs) {
  return new Date(timestampMs).toISOString().slice(0, 10)
}

function nextUtcMidnight(timestampMs) {
  const date = new Date(timestampMs)
  return Date.UTC(date.getUTCFullYear(), date.getUTCMonth(), date.getUTCDate() + 1)
}

function splitIntervalByUtcDate(startMs, endMs, callback, offsetMinutes = 0) {
  const offset = offsetMinutes * 60000
  endMs += offset
  let cursor = startMs + offset
  while (cursor < endMs) {
    const segmentEnd = Math.min(endMs, nextUtcMidnight(cursor))
    callback(utcDateKey(cursor), (segmentEnd - cursor) / 60_000)
    cursor = segmentEnd
  }
}

function addMinutes(map, date, minutes) {
  map.set(date, (map.get(date) || 0) + minutes)
}

function publicPeriod(period) {
  const { _supportedIntervals, ...result } = period
  return result
}

/**
 * Analyse rows already fetched from public.imu_motion_records.
 * Performs no database or UI work.
 */
export function analyzeInactivity(rows = [], options = {}) {
  if (!Array.isArray(rows)) throw new TypeError('rows must be an array')
  const config = mergeOptions(options)
  const records = rows
    .map((row, index) => parseRecord(row, index, config))
    .filter(Boolean)
    .sort((left, right) => left.timestampMs - right.timestampMs || left.index - right.index)

  const selectedSubjectId = options.subjectId ? String(options.subjectId) : null
  const relevantRecords = selectedSubjectId
    ? records.filter((record) => record.subjectId === selectedSubjectId)
    : records
  const subjectIds = new Set(relevantRecords.map((record) => record.subjectId).filter(Boolean))
  if (!selectedSubjectId && subjectIds.size > 1) {
    throw new Error('analyzeInactivity expects rows for one subject; pass options.subjectId to select one')
  }
  const subjectId = selectedSubjectId || [...subjectIds][0] || null

  const monitoredIntervals = []
  relevantRecords.forEach((record) => {
    if (!record.valid) return
    addSupportedInterval(monitoredIntervals, record.timestampMs, record.endMs)
  })
  const monitoredByDate = new Map()
  monitoredIntervals.forEach((interval) => {
    splitIntervalByUtcDate(interval.startMs, interval.endMs, (date, minutes) => {
      addMinutes(monitoredByDate, date, minutes)
    }, options.utcOffsetMinutes || 0)
  })

  const periods = []
  let currentPeriod = null
  let previousRecord = null
  const closePeriod = () => {
    const finished = finishPeriod(currentPeriod)
    if (finished && finished.durationMinutes > 0) periods.push(finished)
    currentPeriod = null
  }

  for (const record of relevantRecords) {
    if (previousRecord) {
      const spacingMinutes = (record.timestampMs - previousRecord.timestampMs) / 60_000
      const allowedSpacingMinutes = Math.max(
        config.minimumAllowedGapMinutes,
        previousRecord.windowMinutes * config.gapMultiplier,
      )
      if (spacingMinutes > allowedSpacingMinutes) closePeriod()
    }

    if (!record.valid || !record.inactive) {
      closePeriod()
      previousRecord = record
      continue
    }

    if (!currentPeriod) {
      currentPeriod = {
        subjectId,
        startMs: record.timestampMs,
        endMs: record.endMs,
        recordCount: 0,
        activities: new Set(),
        accelerationValues: [],
        gyroscopeValues: [],
        supportedIntervals: [],
      }
    }

    currentPeriod.endMs = Math.max(currentPeriod.endMs, record.endMs)
    currentPeriod.recordCount += 1
    currentPeriod.activities.add(record.activity)
    if (record.motion.accelerationMagnitudeG !== null) {
      currentPeriod.accelerationValues.push(record.motion.accelerationMagnitudeG)
    }
    if (record.motion.gyroscopeMagnitude !== null) {
      currentPeriod.gyroscopeValues.push(record.motion.gyroscopeMagnitude)
    }
    addSupportedInterval(currentPeriod.supportedIntervals, record.timestampMs, record.endMs)
    previousRecord = record
  }
  closePeriod()

  const inactivityByDate = new Map()
  const periodDurationsByDate = new Map()
  periods.forEach((period, periodIndex) => {
    period._supportedIntervals.forEach((interval) => {
      splitIntervalByUtcDate(interval.startMs, interval.endMs, (date, minutes) => {
        addMinutes(inactivityByDate, date, minutes)
        if (!periodDurationsByDate.has(date)) periodDurationsByDate.set(date, new Map())
        const datePeriods = periodDurationsByDate.get(date)
        datePeriods.set(periodIndex, (datePeriods.get(periodIndex) || 0) + minutes)
      }, options.utcOffsetMinutes || 0)
    })
  })

  const dates = [...new Set([...monitoredByDate.keys(), ...inactivityByDate.keys()])].sort()
  const daily = dates.map((date) => {
    const monitoredMinutes = monitoredByDate.get(date) || 0
    const totalInactivityMinutes = inactivityByDate.get(date) || 0
    const datePeriodDurations = [...(periodDurationsByDate.get(date)?.values() || [])]
    return {
      date,
      totalInactivityMinutes: round(totalInactivityMinutes),
      longestInactivityMinutes: round(Math.max(0, ...datePeriodDurations)),
      inactivityPeriodCount: datePeriodDurations.length,
      monitoredMinutes: round(monitoredMinutes),
      inactivityPercentage: monitoredMinutes
        ? round((totalInactivityMinutes / monitoredMinutes) * 100)
        : 0,
    }
  })

  const totalInactivityMinutes = daily.reduce((total, day) => total + day.totalInactivityMinutes, 0)
  const totalMonitoredMinutes = daily.reduce((total, day) => total + day.monitoredMinutes, 0)
  const publicPeriods = periods.map(publicPeriod)
  const monthly = {
    subjectId,
    start: relevantRecords.length ? new Date(relevantRecords[0].timestampMs).toISOString() : null,
    end: relevantRecords.length ? new Date(relevantRecords.at(-1).endMs).toISOString() : null,
    totalInactivityMinutes: round(totalInactivityMinutes),
    averageDailyInactivityMinutes: daily.length ? round(totalInactivityMinutes / daily.length) : 0,
    longestInactivityMinutes: round(Math.max(0, ...publicPeriods.map((period) => period.durationMinutes))),
    inactivityPeriodCount: publicPeriods.length,
    totalMonitoredMinutes: round(totalMonitoredMinutes),
    inactivityPercentage: totalMonitoredMinutes
      ? round((totalInactivityMinutes / totalMonitoredMinutes) * 100)
      : 0,
    recordedDays: daily.length,
  }

  return { monthly, daily, periods: publicPeriods }
}
