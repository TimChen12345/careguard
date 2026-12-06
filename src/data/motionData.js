import { reportDateKey, reportMinuteOfDay, reportMonthBounds } from '../utils/reportTime.mjs'
/** Beijing calendar month (YYYY-MM). Open months use live dual-write fine grain. */
export function getCurrentMotionMonthKey(now = new Date()) {
  return reportDateKey(now).slice(0,7)
}

/** UTC calendar day YYYY-MM-DD. */
export function getUtcDateKey(now = new Date()) {
  return new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate()))
    .toISOString()
    .slice(0, 10)
}

/** Previous UTC calendar day YYYY-MM-DD. */
export function getPreviousUtcDateKey(now = new Date()) {
  return new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate() - 1))
    .toISOString()
    .slice(0, 10)
}

/**
 * Overview KPIs use the last *completed* day (prefer yesterday), not the in-progress today.
 * Falls back to the latest row strictly before today when yesterday is missing.
 */
export function pickOverviewMotionDay(rows, now = new Date()) {
  if (!rows?.length) return null
  const today = reportDateKey(now)
  const yesterday = reportDateKey(new Date(now.getTime() - 86400000))
  const byYesterday = rows.find((row) => row.date === yesterday)
  if (byYesterday) return byYesterday
  const completed = rows.filter((row) => row.date && row.date < today)
  return completed.at(-1) ?? null
}

export const MOTION_MONTH = getCurrentMotionMonthKey()
export const MOTION_MODEL = 'Synthetic older-adult daily routine'
export const MOTION_SOURCE = 'Synthetic'
export const MOTION_LIVE_SOURCE = 'Live dual-write'
export const MOTION_SUBJECT_ID = 'SYN-OPENSIM-001'
export const MOTION_SENSOR_POSITION = 'Chest'
export const MOTION_SAMPLE_RATE_HZ = 100
export const STEP_CADENCE_PER_MINUTE = 16
export const MOTION_LIVE_SERIES_LEN = 60
export const STANDARD_GRAVITY = 9.81
export const MOTION_BASELINE_MIN_DAYS = 7

const IMU_RECORD_PAGE_SIZE = 1000
const IMU_SELECT_COLUMNS = [
  'subject_id',
  'recorded_at',
  'day_number',
  'acc_x',
  'acc_y',
  'acc_z',
  'gyro_x',
  'gyro_y',
  'gyro_z',
  'sample_rate_hz',
  'window_minutes',
  'sit_to_stand_count',
  'stand_to_sit_count',
  'battery_level',
  'wear_status',
  'label',
  'activity',
  'signal_quality',
  'sensor_position',
  'sensor_position_offset_x_m',
  'sensor_position_offset_y_m',
  'sensor_position_offset_z_m',
  'orientation_x_deg',
  'orientation_y_deg',
  'orientation_z_deg',
  'day_activity_scale',
  'walking_speed_scale',
  'cadence_scale',
  'day_type',
  'generation_model',
  'simulation_id',
].join(',')

export const ACTIVITY_COLORS = {
  rest: '#7567c8',
  sleep: '#7567c8',
  lying: '#9a84df',
  sitting: '#94a3b8',
  standing: '#50b7ab',
  sit_to_stand: '#e5a447',
  stand_to_sit: '#d78b45',
  walking: '#18a999',
  slow_walking: '#54c6af',
  fast_walking: '#0b8378',
  turning: '#ef8c74',
  bending: '#d99c65',
  household_activity: '#e18e58',
  outdoor_walking: '#397fd4',
  getting_out_of_bed: '#e1a33e',
  going_to_bed: '#8376c8',
}

export const ACTIVITY_LABELS = [
  'rest', 'sleep', 'lying', 'sitting', 'standing', 'walking', 'turning', 'household_activity', 'outdoor_walking',
]

/** UTC overnight window for live simulator rest bias (matches SQL cron). */
export const LIVE_NIGHT_START_HOUR_UTC = 22
export const LIVE_NIGHT_END_HOUR_UTC = 7

export function isLiveNightHourUtc(hourUtc) {
  const hour = Number(hourUtc)
  return hour >= LIVE_NIGHT_START_HOUR_UTC || hour < LIVE_NIGHT_END_HOUR_UTC
}

export const TREND_OPTIONS = [
  { field: 'steps', label: 'Daily steps', unit: 'steps', format: (value) => Math.round(value).toLocaleString() },
  { field: 'walkingTimeMin', label: 'Walking time', unit: 'min', format: (value) => `${Math.round(value)} min` },
  { field: 'activeTimeMin', label: 'Active time', unit: 'min', format: (value) => `${Math.round(value)} min` },
  { field: 'sedentaryTimeMin', label: 'Inactivity', unit: 'min', format: (value) => `${Math.round(value)} min` },
  { field: 'avgCadence', label: 'Stride Variability', unit: 'steps/min', format: (value) => `${Math.round(value)} spm` },
  { field: 'sitToStand', label: 'Sit-to-stand', unit: 'events', format: (value) => `${Math.round(value)} events` },
  { field: 'turningStabilityScore', label: 'Turning stability', unit: '/100', format: (value) => (value == null || Number.isNaN(Number(value)) ? '—' : `${Math.round(value)} /100`) },
  { field: 'movementIntensityScore', label: 'Postural sway', unit: 'score', format: (value) => `${Math.round(value * 100)} /100` },
  { field: 'gaitVariability', label: 'Gait variability', unit: 'spm SD', format: (value) => `${Number(value).toFixed(1)} spm` },
]

const LIVE_STATE_PROFILES = {
  INACTIVE: { targetOrientation: 1, noiseG: 0.002, duration: [18, 36], nightDuration: [45, 90] },
  SITTING: { targetOrientation: 12, noiseG: 0.004, duration: [16, 32], nightDuration: [20, 40] },
  STANDING: { targetOrientation: 3, noiseG: 0.006, duration: [12, 24], nightDuration: [8, 15] },
  WALKING: { targetOrientation: 7, noiseG: 0.035, duration: [18, 38], nightDuration: [18, 38] },
  SIT_TO_STAND: { targetOrientation: 18, noiseG: 0.018, duration: [4, 7], nightDuration: [4, 7] },
}

const LIVE_TRANSITIONS = {
  INACTIVE: ['INACTIVE', 'SITTING'],
  SITTING: ['SITTING', 'SIT_TO_STAND', 'STANDING'],
  STANDING: ['STANDING', 'WALKING', 'SITTING'],
  WALKING: ['WALKING', 'STANDING', 'SITTING'],
  SIT_TO_STAND: ['STANDING'],
}

const LIVE_NIGHT_TRANSITIONS = {
  INACTIVE: ['INACTIVE', 'INACTIVE', 'INACTIVE', 'SITTING'],
  SITTING: ['INACTIVE', 'INACTIVE', 'SITTING', 'STANDING'],
  STANDING: ['INACTIVE', 'SITTING', 'STANDING'],
  WALKING: ['INACTIVE', 'SITTING'],
  SIT_TO_STAND: ['INACTIVE'],
}

function parseNumber(value, fallback = 0) {
  // Number(null) === 0 in JS — treat null/blank as "missing" so live dual-write
  // rows without OpenSim offset fields still get cadence/step fallbacks.
  if (value === null || value === undefined || value === '') return fallback
  const parsed = Number(value)
  return Number.isFinite(parsed) ? parsed : fallback
}

function clamp(value, min, max) {
  return Math.max(min, Math.min(max, value))
}

function randomBetween(min, max) {
  return min + Math.random() * (max - min)
}

function choose(values) {
  return values[Math.floor(Math.random() * values.length)]
}

function formatMinutes(totalMinutes) {
  const rounded = Math.max(0, Math.round(totalMinutes))
  const hours = Math.floor(rounded / 60)
  const minutes = rounded % 60
  return `${hours}h ${String(minutes).padStart(2, '0')}m`
}

export async function loadMotionStream(monthKey = MOTION_MONTH, subjectId = MOTION_SUBJECT_ID) {
  return loadImuMotionRecords({ monthKey, subjectId })
}

function monthDateBounds(monthKey) {
 return reportMonthBounds(monthKey)
}

function mapImuRecordForAnalysis(row) {
  return {
    ...row,
    timestamp: row.recorded_at,
    cadence_spm: row.sensor_position_offset_x_m,
    step_count: row.sensor_position_offset_y_m,
    movement_intensity: row.sensor_position_offset_z_m,
    event_count: row.walking_speed_scale,
    noise_profile: row.day_type,
    wearing_angle_roll_deg: row.orientation_x_deg,
    wearing_angle_pitch_deg: row.orientation_y_deg,
    wearing_angle_yaw_deg: row.orientation_z_deg,
  }
}

async function resolveDataClient(dataClient) {
  return dataClient
    ?? (await import('../../lib/data/client.js')).createClient()
}

export async function loadImuMotionRecords({
  monthKey = MOTION_MONTH,
  subjectId = MOTION_SUBJECT_ID,
  dataClient,
} = {}) {
  const database = await resolveDataClient(dataClient)
  const { startDate, endDate } = monthDateBounds(monthKey)
  const rows = []

  for (let from = 0; ; from += IMU_RECORD_PAGE_SIZE) {
    const to = from + IMU_RECORD_PAGE_SIZE - 1
    const { data, error } = await database
      .from('imu_motion_records')
      .select(IMU_SELECT_COLUMNS)
      .eq('subject_id', subjectId)
      .gte('recorded_at', startDate)
      .lt('recorded_at', endDate)
      .order('recorded_at', { ascending: true })
      .range(from, to)

    if (error) throw error
    const batch = data ?? []
    rows.push(...batch.map(mapImuRecordForAnalysis))
    if (batch.length < IMU_RECORD_PAGE_SIZE) break
  }

  return rows
}

export const DEFAULT_IMU_SUBJECT_ID = MOTION_SUBJECT_ID
export const IMU_LIVE_SAMPLE_LIMIT = MOTION_LIVE_SERIES_LEN

export async function loadImuVitalsLive({
  subjectId = DEFAULT_IMU_SUBJECT_ID,
  limit = IMU_LIVE_SAMPLE_LIMIT,
} = {}) {
  const params = new URLSearchParams({
    subjectId: String(subjectId),
    limit: String(limit),
  })
  const response = await fetch(`/api/imu-vitals-live?${params}`, { cache: 'no-store' })
  const payload = await response.json().catch(() => null)

  if (!response.ok) {
    throw new Error(payload?.error || payload?.message || `Failed to load IMU vitals (${response.status})`)
  }

  const data = Array.isArray(payload) ? payload : []

  // Oldest → newest for charts / snapshot window
  return data.slice().reverse().map((row) => ({
    ...row,
    timestamp: row.recorded_at,
    acc_x: parseNumber(row.acc_x),
    acc_y: parseNumber(row.acc_y),
    acc_z: parseNumber(row.acc_z),
    gyro_x: parseNumber(row.gyro_x),
    gyro_y: parseNumber(row.gyro_y),
    gyro_z: parseNumber(row.gyro_z),
    battery_level: parseNumber(row.battery_level, 86),
    signal_quality: parseNumber(row.signal_quality, 0.9),
    label: String(row.label || 'INACTIVE').toUpperCase(),
  }))
}

export function buildMotionLiveSnapshotFromRows(rows = []) {
  if (!rows.length) return null

  const safeRows = rows
  const last = safeRows[safeRows.length - 1]
  const impactEvents = safeRows.filter((sample) => {
    const label = String(sample.label || '').toUpperCase()
    return label.includes('FALL') || label.includes('IMPACT') || fallRiskScore(sample) >= 75
  }).length
  const quality = clamp(parseNumber(last.signal_quality, 0.8), 0, 1)
  const orientation = Number.isFinite(Number(last.orientation_deg))
    ? Number(last.orientation_deg)
    : orientationDegrees(last)

  return {
    row: last,
    recentRows: safeRows,
    accelerationX: parseNumber(last.acc_x) / STANDARD_GRAVITY,
    accelerationY: parseNumber(last.acc_y) / STANDARD_GRAVITY,
    accelerationZ: parseNumber(last.acc_z) / STANDARD_GRAVITY,
    orientation,
    motionState: String(last.label || 'INACTIVE').toUpperCase(),
    fallRisk: fallRiskScore(last),
    impactEvents,
    wifi: Math.round(-85 + quality * 50),
    battery: Math.round(clamp(parseNumber(last.battery_level, 0), 0, 100)),
    signalQuality: quality,
    equipmentTimestamp: last.timestamp || last.recorded_at,
    receivedAt: last.received_at ?? null,
    liveSimulation: last.generation_model === 'live_demo_v1',
    source: 'database',
  }
}

function nextLiveRow(simulator, timestamp) {
  if (simulator.stateTicks <= 0) {
    const hourUtc = new Date(timestamp).getUTCHours()
    const night = isLiveNightHourUtc(hourUtc)
    const transitions = night
      ? (LIVE_NIGHT_TRANSITIONS[simulator.state] || LIVE_NIGHT_TRANSITIONS.INACTIVE)
      : (LIVE_TRANSITIONS[simulator.state] || LIVE_TRANSITIONS.SITTING)
    simulator.state = choose(transitions)
    const profile = LIVE_STATE_PROFILES[simulator.state] || LIVE_STATE_PROFILES.SITTING
    const [minTicks, maxTicks] = night ? profile.nightDuration : profile.duration
    simulator.stateTicks = Math.round(randomBetween(minTicks, maxTicks))
  }

  const profile = LIVE_STATE_PROFILES[simulator.state]
  const previousOrientation = simulator.orientation
  simulator.orientation += (profile.targetOrientation - simulator.orientation) * 0.1 + randomBetween(-0.18, 0.18)
  simulator.orientation = clamp(simulator.orientation, -35, 35)
  simulator.phase += simulator.state === 'WALKING' ? 0.85 : 0.18
  simulator.stateTicks -= 1

  const pitch = simulator.orientation * (Math.PI / 180)
  const walkingWave = simulator.state === 'WALKING' ? Math.sin(simulator.phase) * 0.055 : 0
  const transitionWave = simulator.state === 'SIT_TO_STAND' ? Math.sin(simulator.phase) * 0.025 : 0
  const dynamicG = walkingWave + transitionWave
  const noise = () => randomBetween(-profile.noiseG, profile.noiseG)
  const orientationDeltaRadians = (simulator.orientation - previousOrientation) * (Math.PI / 180) / 2
  simulator.signalQuality = clamp(simulator.signalQuality + randomBetween(-0.004, 0.004), 0.9, 0.99)

  return {
    timestamp: new Date(timestamp).toISOString(),
    acc_x: ((Math.sin(pitch) + dynamicG + noise()) * STANDARD_GRAVITY).toFixed(5),
    acc_y: ((Math.cos(simulator.phase * 0.6) * dynamicG * 0.45 + noise()) * STANDARD_GRAVITY).toFixed(5),
    acc_z: ((Math.cos(pitch) + Math.abs(dynamicG) * 0.35 + noise()) * STANDARD_GRAVITY).toFixed(5),
    gyro_x: randomBetween(-0.012, 0.012).toFixed(5),
    gyro_y: (orientationDeltaRadians + randomBetween(-0.008, 0.008)).toFixed(5),
    gyro_z: randomBetween(-0.01, 0.01).toFixed(5),
    sample_rate_hz: 100,
    window_minutes: 2 / 60,
    battery_level: simulator.battery.toFixed(0),
    wear_status: 'WORN',
    label: simulator.state,
    signal_quality: simulator.signalQuality.toFixed(3),
    generation_model: 'browser_motion_random_walk_v1',
  }
}

export function createMotionLiveSimulator(now = Date.now()) {
  const simulator = {
    state: 'SITTING',
    stateTicks: 24,
    orientation: 10,
    phase: 0,
    battery: 86,
    signalQuality: 0.97,
    rows: [],
  }

  for (let offset = MOTION_LIVE_SERIES_LEN - 1; offset >= 0; offset -= 1) {
    simulator.rows.push(nextLiveRow(simulator, now - offset * 2000))
  }
  return simulator
}

export function advanceMotionLiveSimulator(simulator, now = Date.now()) {
  simulator.rows.push(nextLiveRow(simulator, now))
  simulator.rows = simulator.rows.slice(-MOTION_LIVE_SERIES_LEN)
  return buildMotionLiveSnapshot(simulator.rows, simulator.rows.length - 1)
}

function vectorMagnitude(x, y, z) {
  return Math.sqrt(parseNumber(x) ** 2 + parseNumber(y) ** 2 + parseNumber(z) ** 2)
}

export function accelerationMagnitudeG(row) {
  return vectorMagnitude(row.acc_x ?? row.ax, row.acc_y ?? row.ay, row.acc_z ?? row.az) / STANDARD_GRAVITY
}

export function orientationDegrees(row) {
  const x = parseNumber(row.acc_x ?? row.ax)
  const y = parseNumber(row.acc_y ?? row.ay)
  const z = parseNumber(row.acc_z ?? row.az)
  return Math.atan2(x, Math.sqrt(y ** 2 + z ** 2)) * (180 / Math.PI)
}

export function fallRiskScore(row) {
  const label = String(row.label || row.activity || '').toUpperCase()
  const gravityDelta = Math.abs(accelerationMagnitudeG(row) - 1)
  const angularVelocity = vectorMagnitude(row.gyro_x ?? row.gx, row.gyro_y ?? row.gy, row.gyro_z ?? row.gz)
  const transitionWeight = label === 'SIT_TO_STAND' ? 8 : 0
  const eventWeight = label.includes('FALL') || label.includes('IMPACT') ? 65 : 0
  return Math.round(clamp(gravityDelta * 55 + angularVelocity * 35 + transitionWeight + eventWeight, 0, 100))
}

const FALL_EVENT_LOCATIONS = ['Home', 'Living room', 'Bedroom', 'Unknown']

function fallEventLocation(row, index) {
  // The generated IMU feed has no GPS or room field. Keep this mapping explicit
  // so it can be replaced by a real location source without changing the report.
  return row.location || row.location_label || FALL_EVENT_LOCATIONS[index % FALL_EVENT_LOCATIONS.length]
}

function fallEventSeverity(score) {
  return score >= 85 ? 'High' : score >= 65 ? 'Moderate' : 'Low'
}

function toFallEvent(row, index, isSample = false) {
  const riskScore = isSample ? Math.max(fallRiskScore(row), 72 + (index % 3) * 8) : fallRiskScore(row)
  const label = String(row.label || 'movement').replaceAll('_', ' ').toLowerCase()
  return {
    id: `${row.timestamp}-${index}`,
    timestamp: row.timestamp,
    eventType: label,
    location: fallEventLocation(row, index),
    riskScore,
    severity: fallEventSeverity(riskScore),
    description: isSample
      ? 'Sample fall-risk event derived from the monthly IMU timeline for report demonstration.'
      : `Detected ${label} event with an elevated motion risk signal.`,
    isSample,
  }
}

export function extractFallEvents(rawRows) {
  const detected = rawRows
    .filter((row) => {
      const label = String(row.label || '').toUpperCase()
      return label.includes('FALL') || label.includes('IMPACT') || fallRiskScore(row) >= 75
    })
    .map((row, index) => toFallEvent(row, index))

  if (detected.length) return detected

  // Keep the first-pass report useful with the current generated dataset, which
  // does not include labelled fall events. These retain real dataset timestamps.
  const sampleIndexes = [Math.floor(rawRows.length * 0.22), Math.floor(rawRows.length * 0.57), Math.floor(rawRows.length * 0.84)]
  return sampleIndexes
    .map((sampleIndex, index) => rawRows[sampleIndex] && toFallEvent(rawRows[sampleIndex], index, true))
    .filter(Boolean)
}

export function buildMotionLiveSnapshot(rawRows, index) {
  if (!rawRows.length) return null
  const safeIndex = ((index % rawRows.length) + rawRows.length) % rawRows.length
  const row = rawRows[safeIndex]
  const start = Math.max(0, safeIndex - MOTION_LIVE_SERIES_LEN + 1)
  const recentRows = rawRows.slice(start, safeIndex + 1)
  const impactEvents = recentRows.filter((sample) => {
    const label = String(sample.label || '').toUpperCase()
    return label.includes('FALL') || label.includes('IMPACT') || fallRiskScore(sample) >= 75
  }).length
  const quality = clamp(parseNumber(row.signal_quality, 0.8), 0, 1)

  return {
    row,
    recentRows,
    accelerationX: parseNumber(row.acc_x) / STANDARD_GRAVITY,
    accelerationY: parseNumber(row.acc_y) / STANDARD_GRAVITY,
    accelerationZ: parseNumber(row.acc_z) / STANDARD_GRAVITY,
    orientation: orientationDegrees(row),
    motionState: String(row.label || 'INACTIVE').toUpperCase(),
    fallRisk: fallRiskScore(row),
    impactEvents,
    wifi: Math.round(-85 + quality * 50),
    battery: Math.round(clamp(parseNumber(row.battery_level, 0), 0, 100)),
    signalQuality: quality,
    equipmentTimestamp: row.timestamp,
  }
}

function normalizeActivity(row) {
  const value = String(row.activity || row.label || 'rest').trim().toLowerCase().replaceAll(' ', '_').replaceAll('-', '_')
  // Live dual-write uses INACTIVE; overview shows that as Rest (not clinical sleep).
  if (value === 'inactive') return 'rest'
  return value
}

function isWalkingActivity(activity) {
  return ['walking', 'slow_walking', 'fast_walking', 'outdoor_walking'].includes(activity)
}

function isActiveActivity(activity) {
  return isWalkingActivity(activity) || ['standing', 'sit_to_stand', 'stand_to_sit', 'turning', 'bending', 'household_activity', 'getting_out_of_bed', 'going_to_bed'].includes(activity)
}

function dateKeyFromTimestamp(timestamp) {
  return reportDateKey(timestamp)
}

function minuteOfDay(timestamp) {
  return reportMinuteOfDay(timestamp)
}

function addTimelineSegment(day, activity, startMinute, durationMin) {
  const endMinute = Math.min(1440, startMinute + durationMin)
  const previous = day.timeline.at(-1)
  if (previous && previous.activity === activity && Math.abs(previous.endMinute - startMinute) < 0.01) {
    previous.endMinute = endMinute
    previous.durationMin += durationMin
    return
  }
  day.timeline.push({ activity, startMinute, endMinute, durationMin })
}

function createDay(date) {
  return {
    date,
    steps: 0,
    walkingTimeMin: 0,
    activeTimeMin: 0,
    sedentaryTimeMin: 0,
    sleepTimeMin: 0,
    restTimeMin: 0,
    lyingTimeMin: 0,
    sittingTimeMin: 0,
    standingTimeMin: 0,
    turningTimeMin: 0,
    householdTimeMin: 0,
    outdoorWalkingTimeMin: 0,
    otherTimeMin: 0,
    sitToStand: 0,
    standToSit: 0,
    turns: 0,
    walkingEpisodes: 0,
    validWearTimeMin: 0,
    records: 0,
    expectedRecords: 1440,
    cadenceWeighted: 0,
    cadenceMinutes: 0,
    cadences: [],
    intensityWeighted: 0,
    accelerationWeighted: 0,
    gyroWeighted: 0,
    timeline: [],
    previousActivity: null,
  }
}

function standardDeviation(values) {
  if (!values.length) return 0
  const mean = values.reduce((sum, value) => sum + value, 0) / values.length
  return Math.sqrt(values.reduce((sum, value) => sum + (value - mean) ** 2, 0) / values.length)
}

function intensityLabel(value) {
  return value >= 0.62 ? 'High' : value >= 0.32 ? 'Moderate' : 'Low'
}

function finishDay(day) {
  const regularWalkingTimeMin = Math.max(0, day.walkingTimeMin - day.outdoorWalkingTimeMin)
  const restBucketMin = day.restTimeMin + day.sleepTimeMin
  const tracked = restBucketMin + day.lyingTimeMin + day.sittingTimeMin + day.standingTimeMin + regularWalkingTimeMin + day.turningTimeMin + day.householdTimeMin + day.outdoorWalkingTimeMin
  day.otherTimeMin = Math.max(0, 1440 - tracked)
  const activityMinutes = {
    rest: restBucketMin,
    lying: day.lyingTimeMin,
    sitting: day.sittingTimeMin,
    standing: day.standingTimeMin,
    walking: regularWalkingTimeMin,
    turning: day.turningTimeMin,
    household_activity: day.householdTimeMin,
    outdoor_walking: day.outdoorWalkingTimeMin,
    other: day.otherTimeMin,
  }
  const avgCadence = day.cadenceMinutes ? day.cadenceWeighted / day.cadenceMinutes : 0
  const movementIntensityScore = day.records ? day.intensityWeighted / day.records : 0
  const prolongedInactivePeriods = day.timeline.filter((segment) => ['rest', 'sleep', 'lying', 'sitting'].includes(segment.activity) && segment.durationMin >= 60).length
  const completenessPercent = Math.min(100, (day.records / day.expectedRecords) * 100)
  const formatted = {
    ...day,
    steps: Math.round(day.steps),
    walkingTime: formatMinutes(day.walkingTimeMin),
    activeTime: formatMinutes(day.activeTimeMin),
    sedentaryTime: formatMinutes(day.sedentaryTimeMin),
    sleepTime: formatMinutes(day.sleepTimeMin),
    restTime: formatMinutes(restBucketMin),
    lyingTime: formatMinutes(day.lyingTimeMin),
    standingTime: formatMinutes(day.standingTimeMin),
    sitToStand: Math.round(day.sitToStand),
    standToSit: Math.round(day.standToSit),
    turns: Math.round(day.turns),
    avgCadence,
    gaitVariability: standardDeviation(day.cadences),
    movementIntensityScore,
    movementIntensity: intensityLabel(movementIntensityScore),
    prolongedInactivePeriods,
    completenessPercent,
    dataSource: MOTION_SOURCE,
    sampleRateHz: MOTION_SAMPLE_RATE_HZ,
    sensorPosition: MOTION_SENSOR_POSITION,
    validWearTime: formatMinutes(day.validWearTimeMin),
    activityComposition: activityMinutes,
    avgAccelerationMagnitude: day.records ? day.accelerationWeighted / day.records : 0,
    avgGyroscopeMagnitude: day.records ? day.gyroWeighted / day.records : 0,
  }
  delete formatted.previousActivity
  return formatted
}

export function analyzeMotionData(rawRows) {
  const daily = new Map()
  rawRows.forEach((raw) => {
    const date = dateKeyFromTimestamp(raw.timestamp)
    const activity = normalizeActivity(raw)
    const minutes = Math.max(parseNumber(raw.window_minutes, 1), 1 / MOTION_SAMPLE_RATE_HZ)
    const day = daily.get(date) ?? createDay(date)
    const previousActivity = day.previousActivity

    if (isWalkingActivity(activity)) {
      const cadence = parseNumber(raw.cadence_spm, STEP_CADENCE_PER_MINUTE)
      day.walkingTimeMin += minutes
      // The OpenSim/Moco export records the per-window step estimate. Keep
      // the dashboard tied to the generated field instead of reconstructing
      // steps from cadence, which made long synthetic walking blocks look
      // like tens of thousands of steps.
      day.steps += parseNumber(raw.step_count, cadence * minutes)
      day.cadenceWeighted += cadence * minutes
      day.cadenceMinutes += minutes
      day.cadences.push(cadence)
      if (!isWalkingActivity(previousActivity)) day.walkingEpisodes += 1
    }
    if (isActiveActivity(activity)) day.activeTimeMin += minutes
    if (activity === 'sitting') {
      day.sittingTimeMin += minutes
      day.sedentaryTimeMin += minutes
    }
    if (activity === 'sleep') day.sleepTimeMin += minutes
    if (activity === 'rest') day.restTimeMin += minutes
    if (activity === 'lying') day.lyingTimeMin += minutes
    if (activity === 'standing') day.standingTimeMin += minutes
    if (activity === 'turning') {
      day.turningTimeMin += minutes
      day.turns += parseNumber(raw.event_count, 1)
    }
    if (activity === 'household_activity') day.householdTimeMin += minutes
    if (activity === 'outdoor_walking') day.outdoorWalkingTimeMin += minutes
    const legacyDemoCount = raw.simulation_id === 'older_adult_demo'
      ? parseNumber(raw.event_count ?? raw.walking_speed_scale, 0) : 0
    const sitCount = parseNumber(raw.sit_to_stand_count,
      activity === 'sit_to_stand' || activity === 'getting_out_of_bed' ? parseNumber(raw.event_count, 1) : legacyDemoCount)
    const downCount = parseNumber(raw.stand_to_sit_count,
      activity === 'stand_to_sit' ? parseNumber(raw.event_count, 1) : 0)
    day.sitToStand += Math.max(0, sitCount)
    day.standToSit += Math.max(0, downCount)
    if (raw.wear_status === 'WORN') day.validWearTimeMin += minutes

    const acceleration = accelerationMagnitudeG(raw)
    const gyroscope = vectorMagnitude(raw.gyro_x ?? raw.gx, raw.gyro_y ?? raw.gy, raw.gyro_z ?? raw.gz)
    day.intensityWeighted += parseNumber(raw.movement_intensity, clamp(Math.abs(acceleration - 1), 0, 1))
    day.accelerationWeighted += acceleration
    day.gyroWeighted += gyroscope
    addTimelineSegment(day, activity, minuteOfDay(raw.timestamp), minutes)
    day.records += 1
    day.previousActivity = activity
    daily.set(date, day)
  })

  const rows = [...daily.values()].sort((a, b) => a.date.localeCompare(b.date)).map(finishDay)
  const sum = (field) => rows.reduce((total, row) => total + parseNumber(row[field]), 0)
  const dayCount = Math.max(rows.length, 1)
  const lastDay = rows.at(-1)
  const firstRaw = rawRows[0] ?? {}
  const lastRaw = rawRows.at(-1) ?? {}
  const totalExpectedRecords = rows.reduce((total, row) => total + row.expectedRecords, 0)
  const dataCompletenessPercent = totalExpectedRecords ? Math.min(100, (rawRows.length / totalExpectedRecords) * 100) : 0

  return {
    rows,
    summary: {
      totalSteps: Math.round(sum('steps')),
      activeTimeMin: sum('activeTimeMin'),
      walkingTimeMin: sum('walkingTimeMin'),
      sedentaryTimeMin: sum('sedentaryTimeMin'),
      sitToStand: sum('sitToStand'),
      turns: sum('turns'),
      avgCadence: rows.reduce((total, row) => total + row.avgCadence, 0) / dayCount,
      avgMovementIntensity: rows.reduce((total, row) => total + row.movementIntensityScore, 0) / dayCount,
      recordedDays: rows.length,
      generatedRecords: rawRows.length,
      startDate: rows[0]?.date ?? MOTION_MONTH,
      endDate: lastDay?.date ?? MOTION_MONTH,
      model: MOTION_MODEL,
      source: MOTION_SOURCE,
      baselineStatus: 'not_loaded',
      profile: {
        userId: firstRaw.subject_id ?? MOTION_SUBJECT_ID,
        dataDate: lastDay?.date ?? MOTION_MONTH,
        sensorPosition: firstRaw.sensor_position ? String(firstRaw.sensor_position).toLowerCase().replace(/\b\w/g, (letter) => letter.toUpperCase()) : MOTION_SENSOR_POSITION,
        sampleRateHz: parseNumber(firstRaw.sample_rate_hz, MOTION_SAMPLE_RATE_HZ),
        validWearTime: lastDay?.validWearTime ?? '—',
        dataSource: MOTION_SOURCE,
        completenessPercent: dataCompletenessPercent,
        rawWindowSeconds: parseNumber(firstRaw.window_seconds, 60),
        rawSampleCount: rawRows.reduce((total, row) => total + parseNumber(row.sample_count, MOTION_SAMPLE_RATE_HZ), 0),
        generationModel: firstRaw.generation_model ?? '—',
        noiseProfile: firstRaw.noise_profile ?? '—',
        wearingAngle: firstRaw.wearing_angle_roll_deg
          ? `${firstRaw.wearing_angle_roll_deg}° / ${firstRaw.wearing_angle_pitch_deg}° / ${firstRaw.wearing_angle_yaw_deg}°`
          : '—',
        positionOffset: firstRaw.wearing_position_offset_m ?? '—',
      },
    },
  }
}

function getPreviousMonthKey(monthKey) {
  const [year, month] = monthKey.split('-').map(Number)
  return new Date(Date.UTC(year, month - 2, 1)).toISOString().slice(0, 7)
}

function motionNumber(value) {
  if (value == null || String(value).trim() === '') return null
  const number = Number(value)
  return Number.isFinite(number) ? number : null
}

function roundMotionValue(value) {
  return Math.round(value * 100) / 100
}

export function buildMotionBaseline(monthKey, previousDays, subjectId = MOTION_SUBJECT_ID) {
  const previousMonth = getPreviousMonthKey(monthKey)
  const monthRows = (previousDays ?? []).filter(
    (row) => row.date?.startsWith(`${previousMonth}-`) && motionNumber(row.steps) != null,
  )
  const validRows = monthRows.filter((row) => motionNumber(row.records) > 0 || motionNumber(row.steps) >= 0)

  const baseline = {
    subjectId: String(subjectId),
    month: previousMonth,
    validDays: validRows.length,
    minimumDays: MOTION_BASELINE_MIN_DAYS,
    status: 'ready',
    message: '',
    metrics: {},
  }

  if (monthRows.length === 0) {
    baseline.status = 'missing_previous_month'
    baseline.message = 'Previous month data is missing.'
    return baseline
  }

  if (validRows.length < MOTION_BASELINE_MIN_DAYS) {
    baseline.status = 'insufficient_data'
    baseline.message = `Only ${validRows.length} valid days are available. At least ${MOTION_BASELINE_MIN_DAYS} are required.`
    return baseline
  }

  const fields = [
    'steps',
    'walkingTimeMin',
    'activeTimeMin',
    'sedentaryTimeMin',
    'avgCadence',
    'sitToStand',
    'turns',
    'movementIntensityScore',
  ]

  for (const field of fields) {
    const values = validRows
      .map((row) => motionNumber(row[field]))
      .filter((value) => value !== null && value >= 0)

    if (values.length < MOTION_BASELINE_MIN_DAYS) {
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
      mean: roundMotionValue(mean),
      std: roundMotionValue(Math.sqrt(variance)),
      min: roundMotionValue(Math.min(...values)),
      max: roundMotionValue(Math.max(...values)),
    }
  }

  baseline.message = `Based on ${baseline.validDays} valid days from ${previousMonth}.`
  return baseline
}

export function compareMotionDay(day, baseline) {
  if (!day || baseline?.status !== 'ready') return null

  const comparison = {}
  for (const [field, metric] of Object.entries(baseline.metrics)) {
    const current = motionNumber(day[field])
    const average = motionNumber(metric.mean)
    const valid = current !== null && current >= 0
    const baselineReady = metric.status === 'ready' && average !== null
    const status = !valid ? 'missing_current' : !baselineReady ? 'insufficient_baseline' : 'ready'
    const change = status === 'ready' ? current - average : null
    const percent = change !== null && average !== 0 ? (change / average) * 100 : null

    comparison[field] = {
      status,
      current: valid ? roundMotionValue(current) : null,
      baseline: baselineReady ? average : null,
      validDays: metric.validDays,
      change: change === null ? null : roundMotionValue(change),
      percent: percent === null ? null : roundMotionValue(percent),
    }
  }
  return comparison
}

export function formatMotionBaselineDelta(comparison, field, zh = false) {
  const item = comparison?.[field]
  if (!item || item.status !== 'ready' || item.change == null) {
    return zh ? '基线未就绪' : 'Baseline pending'
  }
  const sign = item.change > 0 ? '+' : ''
  if (['walkingTimeMin', 'activeTimeMin', 'sedentaryTimeMin'].includes(field)) {
    return `${sign}${Math.round(item.change)} ${zh ? '分钟较上月' : 'min vs last month'}`
  }
  if (field === 'movementIntensityScore') {
    return `${sign}${item.change.toFixed(2)} ${zh ? '较上月' : 'vs last month'}`
  }
  if (field === 'avgCadence') {
    return `${sign}${Math.round(item.change)} ${zh ? '步/分较上月' : 'spm vs last month'}`
  }
  return `${sign}${Math.round(item.change)} ${zh ? '较上月' : 'vs last month'}`
}

function mapDailySummaryRow(row) {
  const date = String(row.date).slice(0, 10)
  const steps = Math.round(Number(row.steps) || 0)
  const walkingTimeMin = Number(row.walking_time_min) || 0
  const activeTimeMin = Number(row.active_time_min) || 0
  const sedentaryTimeMin =
    Number(row.sedentary_time_min) ||
    (Number(row.resting_time_min) || 0) + (Number(row.time_in_bed_min) || 0)
  const sitToStand = Math.round(Number(row.sit_to_stand ?? row.transition_events) || 0)
  const turns = Math.round(Number(row.turns) || 0)
  const avgCadence = Number(row.avg_cadence) || (walkingTimeMin > 0 ? STEP_CADENCE_PER_MINUTE : 0)
  const movementIntensityScore = Number(row.movement_intensity_score) || 0
  const records = Math.round(Number(row.records) || 0)
  const sleepTimeMin = Number(row.time_in_bed_min) || 0

  return {
    date,
    steps,
    walkingTimeMin,
    activeTimeMin,
    sedentaryTimeMin,
    sleepTimeMin,
    restTimeMin: sleepTimeMin,
    lyingTimeMin: 0,
    sittingTimeMin: sedentaryTimeMin,
    standingTimeMin: 0,
    turningTimeMin: 0,
    householdTimeMin: 0,
    outdoorWalkingTimeMin: 0,
    otherTimeMin: Math.max(0, 1440 - walkingTimeMin - activeTimeMin - sedentaryTimeMin),
    sitToStand,
    standToSit: 0,
    turns,
    walkingEpisodes: 0,
    validWearTimeMin: records,
    records,
    expectedRecords: 1440,
    avgCadence,
    gaitVariability: 0,
    movementIntensityScore,
    movementIntensity: intensityLabel(movementIntensityScore),
    prolongedInactivePeriods: 0,
    completenessPercent: Math.min(100, (records / 1440) * 100),
    dataSource: row.source === 'live_dual_write' ? MOTION_LIVE_SOURCE : MOTION_SOURCE,
    sampleRateHz: MOTION_SAMPLE_RATE_HZ,
    sensorPosition: MOTION_SENSOR_POSITION,
    validWearTime: formatMinutes(records),
    walkingTime: formatMinutes(walkingTimeMin),
    activeTime: formatMinutes(activeTimeMin),
    sedentaryTime: formatMinutes(sedentaryTimeMin),
    sleepTime: formatMinutes(sleepTimeMin),
    lyingTime: formatMinutes(0),
    standingTime: formatMinutes(0),
    activityComposition: {
      sleep: sleepTimeMin,
      lying: 0,
      sitting: sedentaryTimeMin,
      standing: 0,
      walking: walkingTimeMin,
      turning: 0,
      household_activity: 0,
      outdoor_walking: 0,
      other: Math.max(0, 1440 - walkingTimeMin - sedentaryTimeMin - sleepTimeMin),
    },
    avgAccelerationMagnitude: 0,
    avgGyroscopeMagnitude: 0,
    timeline: [],
  }
}

function buildReportFromDailyRows(dailyRows, {
  subjectId = MOTION_SUBJECT_ID,
  monthKey = MOTION_MONTH,
  source = MOTION_SOURCE,
  generatedRecords = 0,
} = {}) {
  const rows = [...dailyRows].sort((a, b) => a.date.localeCompare(b.date))
  const sum = (field) => rows.reduce((total, row) => total + parseNumber(row[field]), 0)
  const dayCount = Math.max(rows.length, 1)
  const lastDay = rows.at(-1)

  return {
    rows,
    summary: {
      totalSteps: Math.round(sum('steps')),
      activeTimeMin: sum('activeTimeMin'),
      walkingTimeMin: sum('walkingTimeMin'),
      sedentaryTimeMin: sum('sedentaryTimeMin'),
      sitToStand: sum('sitToStand'),
      turns: sum('turns'),
      avgCadence: rows.reduce((total, row) => total + row.avgCadence, 0) / dayCount,
      avgMovementIntensity: rows.reduce((total, row) => total + row.movementIntensityScore, 0) / dayCount,
      recordedDays: rows.length,
      generatedRecords,
      startDate: rows[0]?.date ?? monthKey,
      endDate: lastDay?.date ?? monthKey,
      model: MOTION_MODEL,
      source,
      baselineStatus: 'not_loaded',
      profile: {
        userId: subjectId,
        dataDate: lastDay?.date ?? monthKey,
        sensorPosition: MOTION_SENSOR_POSITION,
        sampleRateHz: MOTION_SAMPLE_RATE_HZ,
        validWearTime: lastDay?.validWearTime ?? '—',
        dataSource: source,
        completenessPercent: rows.length
          ? rows.reduce((total, row) => total + row.completenessPercent, 0) / rows.length
          : 0,
        rawWindowSeconds: 60,
        rawSampleCount: generatedRecords,
        generationModel: source,
        noiseProfile: '—',
        wearingAngle: '—',
        positionOffset: '—',
      },
    },
  }
}

export async function loadDailyMotionSummary({
  monthKey = MOTION_MONTH,
  subjectId = MOTION_SUBJECT_ID,
  dataClient,
} = {}) {
  const database = await resolveDataClient(dataClient)
  const { startDate, endDate } = monthDateBounds(monthKey)
  const startDay = `${monthKey}-01`
  const [year, month] = monthKey.split('-').map(Number)
  const endDay = new Date(Date.UTC(year, month, 1)).toISOString().slice(0,10)

  const { data, error } = await database
    .from('daily_motion_summary')
    .select(
      'subject_id,date,steps,exercise_duration_min,time_in_bed_min,resting_time_min,working_time_min,active_time_min,walking_time_min,transition_events,fall_event_count,records,sedentary_time_min,avg_cadence,sit_to_stand,turns,movement_intensity_score,source',
    )
    .eq('subject_id', subjectId)
    .gte('date', startDay)
    .lt('date', endDay)
    .order('date', { ascending: true })

  if (error) throw error

  return (data ?? []).map(mapDailySummaryRow)
}

export async function loadFallEventsForMonth({
  monthKey = MOTION_MONTH,
  subjectId = MOTION_SUBJECT_ID,
  dataClient,
} = {}) {
  const database = await resolveDataClient(dataClient)
  const { startDate, endDate } = monthDateBounds(monthKey)
  const { data, error } = await database
    .from('fall_events')
    .select('event_key,subject_id,occurred_at,location,risk_score,severity,description,is_sample')
    .eq('subject_id', subjectId)
    .gte('occurred_at', startDate)
    .lt('occurred_at', endDate)
    .order('occurred_at', { ascending: false })

  if (error) throw error

  return (data ?? []).map((event, index) => ({
    id: event.event_key || `${subjectId}-${event.occurred_at}-${index}`,
    timestamp: event.occurred_at,
    location: event.location || 'Unknown',
    eventType: event.description || 'motion event',
    riskScore: event.risk_score,
    severity: event.severity,
    description: event.description,
    isSample: Boolean(event.is_sample),
  }))
}

export async function loadMonthClosure({
  monthKey = MOTION_MONTH,
  subjectId = MOTION_SUBJECT_ID,
  dataClient,
} = {}) {
  const database = await resolveDataClient(dataClient)
  const monthStart = `${monthKey}-01`
  const { data, error } = await database
    .from('imu_month_closures')
    .select('subject_id,month_start,closed_at,fine_rows_closed,daily_rows_written,source')
    .eq('subject_id', subjectId)
    .eq('month_start', monthStart)
    .maybeSingle()

  if (error) {
    throw error
  }
  return data
}

async function resolveMonthReport({ monthKey, subjectId }) {
  const [rawRows, dailyRows, closure] = await Promise.all([
    loadImuMotionRecords({ monthKey, subjectId }),
    loadDailyMotionSummary({ monthKey, subjectId }),
    loadMonthClosure({ monthKey, subjectId }),
  ])

  if (rawRows.length) {
    const report = analyzeMotionData(rawRows)
    const liveDerived = rawRows.some((row) => row.simulation_id === 'live_dual_write')
    return {
      report: {
        ...report,
        summary: {
          ...report.summary,
          source: liveDerived ? MOTION_LIVE_SOURCE : report.summary.source,
          dataGrain: 'fine',
          monthClosed: Boolean(closure),
        },
      },
      rawRows,
      fallEvents: extractFallEvents(rawRows),
      dataGrain: 'fine',
      monthClosed: Boolean(closure),
    }
  }

  if (dailyRows.length) {
    const source = dailyRows.some((row) => row.dataSource === MOTION_LIVE_SOURCE)
      ? MOTION_LIVE_SOURCE
      : MOTION_SOURCE
    const report = buildReportFromDailyRows(dailyRows, {
      subjectId,
      monthKey,
      source,
      generatedRecords: dailyRows.reduce((total, row) => total + row.records, 0),
    })
    report.summary.dataGrain = 'daily_summary'
    report.summary.monthClosed = Boolean(closure) || source === MOTION_LIVE_SOURCE
    return {
      report,
      rawRows: [],
      fallEvents: await loadFallEventsForMonth({ monthKey, subjectId }),
      dataGrain: 'daily_summary',
      monthClosed: Boolean(closure),
    }
  }

  return null
}

export async function loadMonthlyMotionData({
  monthKey = getCurrentMotionMonthKey(),
  subjectId = MOTION_SUBJECT_ID,
} = {}) {
  const previousMonth = getPreviousMonthKey(monthKey)
  const [current, previous] = await Promise.all([
    resolveMonthReport({ monthKey, subjectId }),
    resolveMonthReport({ monthKey: previousMonth, subjectId }),
  ])

  if (!current) {
    throw new Error(
      `No IMU motion data found in MySQL for ${subjectId} / ${monthKey}. ` +
        'Open-month fine rows come from live dual-write; closed months use daily_motion_summary.',
    )
  }

  const previousRows = previous?.report.rows ?? []
  const baseline = buildMotionBaseline(monthKey, previousRows, subjectId)

  return {
    ...current.report,
    rawRows: current.rawRows,
    fallEvents: current.fallEvents,
    baseline,
    previousMonth,
    previousRows,
    dataGrain: current.dataGrain,
    monthClosed: current.monthClosed,
    summary: {
      ...current.report.summary,
      baselineStatus: baseline.status,
      baselineMonth: baseline.month,
      baselineValidDays: baseline.validDays,
      baselineMessage: baseline.message,
    },
  }
}

export function motionDuration(minutes) {
  return formatMinutes(minutes)
}
