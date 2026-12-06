import { analyzeInactivity } from './inactivityData.js'

/** Load one subject/month from MySQL and calculate inactivity metrics. */
export async function loadMonthlyInactivity({
  subjectId,
  monthKey,
  minimumSignalQuality = 0.8,
  loadRecords,
} = {}) {
  if (!subjectId) throw new TypeError('subjectId is required')
  if (!/^\d{4}-(0[1-9]|1[0-2])$/.test(monthKey || '')) {
    throw new TypeError('monthKey must use YYYY-MM')
  }

  const loader = loadRecords
    ?? (await import('./motionData.js')).loadImuMotionRecords
  const rows = await loader({ subjectId, monthKey })
  return analyzeInactivity(rows, { subjectId, minimumSignalQuality, utcOffsetMinutes: 480 })
}
