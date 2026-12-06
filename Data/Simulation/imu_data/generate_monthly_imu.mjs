import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const NUMERIC_FIELDS = ['acc_x', 'acc_y', 'acc_z', 'gyro_x', 'gyro_y', 'gyro_z']
const LEGACY_LABELS = ['INACTIVE', 'SIT_TO_STAND', 'SITTING', 'STANDING', 'WALKING']
const MODEL_NAME = 'elder_activity_markov_gaussian_v3'
const SUBJECT_ID = 'SYN-ELDER-001'
const SENSOR_POSITION = 'CHEST'
const SAMPLE_RATE_HZ = 100
const WINDOW_SECONDS = 60
const root = path.dirname(path.dirname(fileURLToPath(import.meta.url)))

function parseArgs() {
  const args = {
    sample: path.join(root, 'imu_data', 'sample_imu_multiday(UNSW).csv'),
    output: path.join(root, 'imu_data', 'generated_imu_august_2026.csv'),
    startDate: '2026-08-01',
    days: 30,
    seed: 3888,
  }
  for (let index = 2; index < process.argv.length; index += 2) {
    const key = process.argv[index]
    const value = process.argv[index + 1]
    if (key === '--sample') args.sample = value
    if (key === '--output') args.output = value
    if (key === '--start-date') args.startDate = value
    if (key === '--days') args.days = Number(value)
    if (key === '--seed') args.seed = Number(value)
  }
  if (!Number.isInteger(args.days) || args.days <= 0) throw new Error('--days must be greater than zero')
  return args
}

function parseCsv(text) {
  const lines = text.trim().split(/\r?\n/)
  const fields = lines.shift().split(',')
  return lines.filter(Boolean).map((line) => {
    const values = line.split(',')
    return Object.fromEntries(fields.map((field, index) => [field, values[index] ?? '']))
  })
}

function createRng(seed) {
  let state = seed >>> 0
  const random = () => {
    state = (1664525 * state + 1013904223) >>> 0
    return state / 4294967296
  }
  let spare = null
  random.gauss = () => {
    if (spare !== null) {
      const value = spare
      spare = null
      return value
    }
    const radius = Math.sqrt(-2 * Math.log(Math.max(random(), Number.EPSILON)))
    const angle = 2 * Math.PI * random()
    spare = radius * Math.sin(angle)
    return radius * Math.cos(angle)
  }
  return random
}

function clamp(value, min, max) {
  return Math.max(min, Math.min(max, value))
}

function weightedChoice(rng, options) {
  let cursor = rng() * options.reduce((sum, [, weight]) => sum + weight, 0)
  for (const [value, weight] of options) {
    cursor -= weight
    if (cursor <= 0) return value
  }
  return options.at(-1)[0]
}

function scaleWeights(options, scale) {
  return options.map(([label, weight]) => {
    const isActive = ['WALKING', 'SLOW_WALKING', 'FAST_WALKING', 'OUTDOOR_WALKING', 'HOUSEHOLD_ACTIVITY', 'TURNING'].includes(label)
    return [label, weight * (isActive ? scale : 1)]
  })
}

function fitActivityModel(rows) {
  const values = Object.fromEntries(LEGACY_LABELS.map((label) => [label, Object.fromEntries(NUMERIC_FIELDS.map((field) => [field, []]))]))
  const transitions = Object.fromEntries(LEGACY_LABELS.map((label) => [label, new Map()]))
  let previous = null

  for (const row of [...rows].sort((a, b) => a.timestamp.localeCompare(b.timestamp))) {
    const label = String(row.label).trim().toUpperCase()
    if (!LEGACY_LABELS.includes(label)) continue
    for (const field of NUMERIC_FIELDS) values[label][field].push(Number(row[field]))
    if (previous) transitions[previous].set(label, (transitions[previous].get(label) ?? 0) + 1)
    previous = label
  }

  const fallback = {
    INACTIVE: { acc_x: [0, 0.004], acc_y: [0, 0.004], acc_z: [9.81, 0.006], gyro_x: [0, 0.001], gyro_y: [0, 0.001], gyro_z: [0, 0.001] },
    SITTING: { acc_x: [0.03, 0.01], acc_y: [0, 0.01], acc_z: [9.80, 0.02], gyro_x: [0, 0.004], gyro_y: [0, 0.004], gyro_z: [0, 0.004] },
    STANDING: { acc_x: [0.06, 0.018], acc_y: [0.01, 0.018], acc_z: [9.79, 0.03], gyro_x: [0, 0.006], gyro_y: [0, 0.006], gyro_z: [0, 0.006] },
    SIT_TO_STAND: { acc_x: [0.13, 0.05], acc_y: [0.04, 0.05], acc_z: [9.82, 0.08], gyro_x: [0.03, 0.018], gyro_y: [0.04, 0.018], gyro_z: [0.02, 0.018] },
    WALKING: { acc_x: [0.34, 0.09], acc_y: [0.12, 0.08], acc_z: [9.56, 0.16], gyro_x: [0.18, 0.07], gyro_y: [0.10, 0.07], gyro_z: [0.24, 0.08] },
  }
  const stats = {}
  for (const label of LEGACY_LABELS) {
    stats[label] = {}
    for (const field of NUMERIC_FIELDS) {
      const series = values[label][field].filter(Number.isFinite)
      if (!series.length) {
        stats[label][field] = fallback[label][field]
        continue
      }
      const mean = series.reduce((sum, value) => sum + value, 0) / series.length
      const variance = series.reduce((sum, value) => sum + (value - mean) ** 2, 0) / series.length
      stats[label][field] = [mean, Math.max(Math.sqrt(variance), 0.0005)]
    }
  }
  return { stats, transitions }
}

function createDayProfile(rng, dayIndex) {
  const activityScale = clamp(1 + rng.gauss() * 0.13 + (dayIndex % 7 === 3 ? 0.08 : 0), 0.76, 1.28)
  const outdoorScale = clamp(1 + rng.gauss() * 0.20, 0.55, 1.45)
  const cadenceScale = clamp(1 + rng.gauss() * 0.06, 0.88, 1.12)
  const orientationBias = clamp(rng.gauss() * 4, -10, 10)
  const positionOptions = ['Chest centre', 'Chest slightly left', 'Chest slightly right', 'Chest slightly higher', 'Chest slightly lower']
  return {
    activityScale,
    outdoorScale,
    cadenceScale,
    orientationBias,
    sensorPosition: positionOptions[dayIndex % positionOptions.length],
    restScale: clamp(1 + rng.gauss() * 0.08, 0.86, 1.18),
  }
}

function scheduleOptions(dayIndex, minute, profile) {
  const outdoorDay = [1, 4, 6].includes(dayIndex % 7)
  const exerciseDay = [1, 3, 6].includes(dayIndex % 7)
  const active = profile.activityScale

  if (minute < 360 || minute >= 1320) return [['SLEEP', 1]]
  if (minute < 405) return [['SLEEP', 0.52], ['LYING', 0.30 * profile.restScale], ['GETTING_OUT_OF_BED', 0.18]]
  if (minute < 480) return scaleWeights([['GETTING_OUT_OF_BED', 0.20], ['STANDING', 0.22], ['SLOW_WALKING', 0.12], ['SITTING', 0.34], ['HOUSEHOLD_ACTIVITY', 0.12]], active)
  if (minute < 600) return scaleWeights([['SITTING', 0.49], ['STANDING', 0.18], ['HOUSEHOLD_ACTIVITY', 0.16], ['SLOW_WALKING', 0.10], ['SIT_TO_STAND', 0.07]], active)
  if (minute < 720) return scaleWeights(outdoorDay
    ? [['OUTDOOR_WALKING', 0.24 * profile.outdoorScale], ['WALKING', 0.14], ['SITTING', 0.34], ['STANDING', 0.16], ['HOUSEHOLD_ACTIVITY', 0.08], ['TURNING', 0.04]]
    : [['WALKING', 0.13], ['SITTING', 0.46], ['STANDING', 0.20], ['HOUSEHOLD_ACTIVITY', 0.12], ['TURNING', 0.05], ['SIT_TO_STAND', 0.04]], active)
  if (minute < 900) return scaleWeights(exerciseDay
    ? [['FAST_WALKING', 0.12], ['WALKING', 0.16], ['SITTING', 0.42], ['STANDING', 0.18], ['HOUSEHOLD_ACTIVITY', 0.08], ['TURNING', 0.04]]
    : [['SITTING', 0.58], ['STANDING', 0.22], ['SLOW_WALKING', 0.08], ['HOUSEHOLD_ACTIVITY', 0.08], ['BENDING', 0.04]], active)
  if (minute < 1080) return scaleWeights([['SITTING', 0.50], ['STANDING', 0.22], ['WALKING', 0.10], ['HOUSEHOLD_ACTIVITY', 0.10], ['TURNING', 0.04], ['SIT_TO_STAND', 0.04]], active)
  if (minute < 1200) return scaleWeights(outdoorDay
    ? [['OUTDOOR_WALKING', 0.14 * profile.outdoorScale], ['WALKING', 0.10], ['SITTING', 0.46], ['STANDING', 0.18], ['HOUSEHOLD_ACTIVITY', 0.08], ['TURNING', 0.04]]
    : [['SITTING', 0.57], ['STANDING', 0.22], ['WALKING', 0.08], ['HOUSEHOLD_ACTIVITY', 0.08], ['TURNING', 0.05]], active)
  if (minute < 1290) return scaleWeights([['SITTING', 0.48], ['LYING', 0.16], ['STANDING', 0.12], ['GOING_TO_BED', 0.12], ['HOUSEHOLD_ACTIVITY', 0.08], ['SLOW_WALKING', 0.04]], active)
  return [['GOING_TO_BED', 0.25], ['LYING', 0.45], ['SLEEP', 0.30]]
}

function markovLabel(rng, previous, intended, transitions) {
  const intendedLabels = new Set(intended.map(([label]) => label))
  if (previous && intendedLabels.has(previous) && rng() < 0.68) return previous
  if (!previous || !transitions[previous]?.size || rng() < 0.76) return weightedChoice(rng, intended)
  const learned = [...transitions[previous].entries()].filter(([label]) => intendedLabels.has(label))
  return weightedChoice(rng, learned.length ? learned : intended)
}

const SENSOR_SOURCE = {
  SLEEP: 'INACTIVE', LYING: 'INACTIVE', SITTING: 'SITTING', STANDING: 'STANDING',
  SIT_TO_STAND: 'SIT_TO_STAND', STAND_TO_SIT: 'SIT_TO_STAND', WALKING: 'WALKING',
  SLOW_WALKING: 'WALKING', FAST_WALKING: 'WALKING', TURNING: 'STANDING', BENDING: 'SIT_TO_STAND',
  HOUSEHOLD_ACTIVITY: 'STANDING', OUTDOOR_WALKING: 'WALKING', GETTING_OUT_OF_BED: 'SIT_TO_STAND', GOING_TO_BED: 'SIT_TO_STAND',
}

function activityCadence(rng, label, profile) {
  if (!['WALKING', 'SLOW_WALKING', 'FAST_WALKING', 'OUTDOOR_WALKING'].includes(label)) return 0
  const base = label === 'SLOW_WALKING' ? 76 : label === 'FAST_WALKING' ? 108 : label === 'OUTDOOR_WALKING' ? 96 : 91
  return clamp(base * profile.cadenceScale + rng.gauss() * 3.2, 60, 125)
}

function movementIntensity(label, rng) {
  const base = {
    SLEEP: 0.04, LYING: 0.06, SITTING: 0.12, STANDING: 0.24, SIT_TO_STAND: 0.52,
    STAND_TO_SIT: 0.48, WALKING: 0.62, SLOW_WALKING: 0.45, FAST_WALKING: 0.82,
    TURNING: 0.38, BENDING: 0.42, HOUSEHOLD_ACTIVITY: 0.50, OUTDOOR_WALKING: 0.68,
    GETTING_OUT_OF_BED: 0.48, GOING_TO_BED: 0.34,
  }[label] ?? 0.1
  return clamp(base + rng.gauss() * 0.045, 0, 1)
}

function sampleSensorValues(rng, label, stats, minuteIndex, profile, sensorState) {
  const sourceLabel = SENSOR_SOURCE[label] ?? 'INACTIVE'
  const sourceStats = stats[sourceLabel]
  const dayScale = label.includes('WALKING') ? profile.activityScale : 1
  const values = Object.fromEntries(NUMERIC_FIELDS.map((field) => {
    const [mean, std] = sourceStats[field]
    const realismNoise = field.startsWith('acc_') ? 0.010 : 0.006
    return [field, mean + rng.gauss() * Math.max(std * (0.92 + dayScale * 0.10), realismNoise)]
  }))

  const phase = (minuteIndex % 4) * Math.PI / 2
  const intensity = movementIntensity(label, rng)
  const walking = ['WALKING', 'SLOW_WALKING', 'FAST_WALKING', 'OUTDOOR_WALKING'].includes(label)
  const movementWave = walking ? Math.sin(phase) * (0.08 + intensity * 0.08) : Math.sin(phase * 0.5) * intensity * 0.025
  values.acc_x += movementWave
  values.acc_y += Math.cos(phase) * movementWave * 0.65
  values.acc_z += Math.abs(movementWave) * 0.45
  if (label === 'TURNING') values.gyro_z += 0.06 + rng.gauss() * 0.018
  if (label === 'BENDING') values.gyro_y += 0.04 + rng.gauss() * 0.015

  const orientation = profile.orientationBias + rng.gauss() * 2.2
  const rotation = orientation * Math.PI / 180
  const rotatedX = values.acc_x * Math.cos(rotation) - values.acc_y * Math.sin(rotation)
  const rotatedY = values.acc_x * Math.sin(rotation) + values.acc_y * Math.cos(rotation)
  values.acc_x = rotatedX
  values.acc_y = rotatedY

  for (const field of NUMERIC_FIELDS) {
    const driftStep = field.startsWith('acc_') ? 0.00008 : 0.00004
    sensorState.drift[field] = clamp(sensorState.drift[field] + rng.gauss() * driftStep, -0.025, 0.025)
    values[field] += sensorState.bias[field] + sensorState.drift[field] + rng.gauss() * (field.startsWith('acc_') ? 0.0025 : 0.0015)
  }

  return { values, orientation, intensity }
}

function generateRows(sampleRows, start, days, seed) {
  const { stats, transitions } = fitActivityModel(sampleRows)
  const rng = createRng(seed)
  const rows = []
  const totalMinutes = days * 24 * 60
  const startDate = new Date(`${start}T00:00:00Z`)
  const sensorState = {
    bias: Object.fromEntries(NUMERIC_FIELDS.map((field) => [field, field.startsWith('acc_') ? rng.gauss() * 0.02 : rng.gauss() * 0.006])),
    drift: Object.fromEntries(NUMERIC_FIELDS.map((field) => [field, 0])),
  }
  let previous = null
  let currentProfile = null

  for (let index = 0; index < totalMinutes; index += 1) {
    const dayIndex = Math.floor(index / 1440)
    const minute = index % 1440
    if (minute === 0) currentProfile = createDayProfile(rng, dayIndex)
    const timestamp = new Date(startDate.getTime() + index * 60_000).toISOString()
    const activity = markovLabel(rng, previous, scheduleOptions(dayIndex, minute, currentProfile), transitions)
    const sensor = sampleSensorValues(rng, activity, stats, index, currentProfile, sensorState)
    const cadence = activityCadence(rng, activity, currentProfile)
    const endTimestamp = new Date(startDate.getTime() + (index + 1) * 60_000).toISOString()
    const values = Object.fromEntries(NUMERIC_FIELDS.map((field) => [field, sensor.values[field].toFixed(5)]))
    rows.push({
      timestamp,
      day: dayIndex + 1,
      subject_id: SUBJECT_ID,
      activity: activity.toLowerCase(),
      activity_start: timestamp,
      activity_end: endTimestamp,
      sensor_position: SENSOR_POSITION,
      sensor_orientation: `${currentProfile.sensorPosition}; ${sensor.orientation.toFixed(1)} deg`,
      ...values,
      ax: values.acc_x,
      ay: values.acc_y,
      az: values.acc_z,
      gx: values.gyro_x,
      gy: values.gyro_y,
      gz: values.gyro_z,
      sample_rate_hz: SAMPLE_RATE_HZ,
      window_seconds: WINDOW_SECONDS,
      window_minutes: 1,
      sample_count: SAMPLE_RATE_HZ * WINDOW_SECONDS,
      battery_level: Math.max(74, 96 - Math.floor((index / totalMinutes) * 22)),
      wear_status: 'WORN',
      label: activity,
      cadence_spm: cadence.toFixed(2),
      movement_intensity: sensor.intensity.toFixed(3),
      event_count: ['SIT_TO_STAND', 'STAND_TO_SIT', 'TURNING'].includes(activity) ? 1 : 0,
      signal_quality: clamp(0.97 + rng.gauss() * 0.012, 0.90, 0.99).toFixed(3),
      data_source: 'SYNTHETIC',
      generation_model: MODEL_NAME,
    })
    previous = activity
  }
  return rows
}

function writeCsv(output, rows) {
  const fields = Object.keys(rows[0])
  const lines = [fields.join(','), ...rows.map((row) => fields.map((field) => row[field]).join(','))]
  fs.mkdirSync(path.dirname(output), { recursive: true })
  fs.writeFileSync(output, `${lines.join('\n')}\n`, 'utf8')
}

const args = parseArgs()
const sampleRows = parseCsv(fs.readFileSync(args.sample, 'utf8').replace(/^\uFEFF/, ''))
const rows = generateRows(sampleRows, args.startDate, args.days, args.seed)
writeCsv(args.output, rows)
console.log(`Generated ${rows.length.toLocaleString()} one-minute IMU windows`)
const endDate = new Date(`${args.startDate}T00:00:00Z`)
endDate.setUTCDate(endDate.getUTCDate() + args.days - 1)
console.log(`Date range: ${args.startDate} to ${endDate.toISOString().slice(0, 10)}`)
console.log(`Model: ${MODEL_NAME}; seed=${args.seed}; sample_rate=${SAMPLE_RATE_HZ}Hz; sensor=${SENSOR_POSITION}`)
console.log(`Output: ${args.output}`)
