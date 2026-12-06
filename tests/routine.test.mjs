import test from 'node:test'
import assert from 'node:assert/strict'
import { buildOlderAdultDemo } from '../lib/demo/older-adult.mjs'
import { analyzeMotionData, pickOverviewMotionDay } from '../src/data/motionData.js'
import { reportDateKey, reportMinuteOfDay, reportMonthBounds } from '../src/utils/reportTime.mjs'
import { analyzeInactivity } from '../src/data/inactivityData.js'

test('Beijing timeline puts night sleep around midnight and keeps the nap short', () => {
 const {data}=buildOlderAdultDemo({id:'routine-regression',email:'demo@example.test'},new Date('2026-12-06T09:00:00Z'))
 const raw=data.imu_motion_records.map(row=>({...row,timestamp:row.recorded_at}))
 const report=analyzeMotionData(raw)
 const day=report.rows.find(row=>row.date==='2026-12-05')
 assert.equal(day.records,1440)
 assert.equal(day.completenessPercent,100)
 assert.equal(day.timeline[0].startMinute,0)
 assert.equal(day.timeline.at(-1).endMinute,1440)
 assert.equal(day.timeline.reduce((sum,s)=>sum+s.durationMin,0),1440)
 for(const segment of day.timeline.filter(s=>s.activity==='sleep')) {
  assert(segment.endMinute<=405 || segment.startMinute>=1305,`Daytime sleep ${segment.startMinute}–${segment.endMinute}`)
 }
 assert(day.timeline.some(s=>s.activity==='sleep' && s.startMinute===0))
 assert(day.timeline.some(s=>s.activity==='sleep' && s.endMinute===1440))
 const nap=day.timeline.filter(s=>s.activity==='lying' && s.startMinute>=720 && s.startMinute<900)
 assert.equal(nap.length,1)
 assert(nap[0].durationMin>=25 && nap[0].durationMin<=40)
 const night=data.daily_sleep_summary.find(row=>row.date==='2026-12-05')
 assert(reportMinuteOfDay(night.session_start)>=1290 && reportMinuteOfDay(night.session_start)<=1320)
 assert(reportMinuteOfDay(night.session_end)>=375 && reportMinuteOfDay(night.session_end)<=405)
 const measuredSleep=raw.filter(row=>row.activity==='sleep' && row.recorded_at>=night.session_start && row.recorded_at<night.session_end).length
 assert.equal(night.sleep_duration_min,measuredSleep)
 for(const daily of data.daily_motion_summary.filter(row=>row.date.startsWith('2026-12'))) {
  assert.equal(raw.filter(row=>reportDateKey(row.recorded_at)===daily.date).length,daily.records)
 }
})

test('month/day boundaries and inactivity use the same Beijing calendar', () => {
 assert.deepEqual(reportMonthBounds('2027-01'),{startDate:'2026-12-31T16:00:00.000Z',endDate:'2027-01-31T16:00:00.000Z'})
 assert.equal(reportDateKey('2026-12-05T16:00:00Z'),'2026-12-06')
 assert.equal(reportMinuteOfDay('2026-12-05T16:00:00Z'),0)
 assert.equal(pickOverviewMotionDay([{date:'2026-12-05'},{date:'2026-12-06'}],new Date('2026-12-06T18:00:00Z')).date,'2026-12-06')
 const result=analyzeInactivity([{subject_id:'a',recorded_at:'2026-12-05T15:59:00Z',activity:'sitting',window_minutes:2,wear_status:'WORN',signal_quality:1}],{subjectId:'a',utcOffsetMinutes:480})
 assert.deepEqual(result.daily.map(row=>[row.date,row.monitoredMinutes]),[['2026-12-05',1],['2026-12-06',1]])
})
