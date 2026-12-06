import test from 'node:test'
import assert from 'node:assert/strict'
import {calculateImuScore,deteriorationDeficit,scoreDeficits} from '../lib/data/imu-score.mjs'
const date='2026-12-05',subjectId='resident-test'
function fixture() {
 const rows={daily_motion_summary:[],stride_variability_daily:[],turning_stability_daily:[],postural_sway_daily:[]}
 for(let i=30;i>=0;i--) {
  const day=new Date(new Date(`${date}T00:00:00Z`).getTime()-i*86400000).toISOString().slice(0,10)
  const common={subject_id:subjectId,report_date:day,status:'ready'}
  rows.daily_motion_summary.push({...common,date:day,steps:3000})
  rows.stride_variability_daily.push({...common,mean_step_length_m:.5,mean_step_time_s:.5,stride_time_cv_percent:4})
  rows.turning_stability_daily.push({...common,overall_score:80})
  rows.postural_sway_daily.push({...common,current_median_rms_g:.03})
 }
 return rows
}
const calculate=(rows,extra={})=>calculateImuScore({date,subjectId,rows,now:new Date('2026-12-06T09:00:00Z'),...extra})
test('reference example deficits yield exactly 40 and engineering anchors are explicit',()=>{
 assert.equal(scoreDeficits([.7,.6,.5,.8,.4]),40)
 assert.equal(scoreDeficits([]),null)
 assert.equal(deteriorationDeficit(.3),.7)
 assert.equal(deteriorationDeficit(.5),1)
 assert.equal(deteriorationDeficit(-.3),0)
})
test('stable personal baseline scores 100 without using the scored day in the baseline',()=>{
 const rows=fixture()
 let result=calculate(rows)
 assert.equal(result.score,100)
 assert.equal(result.validMetricCount,5)
 assert(result.metrics.every(metric=>metric.baselineDays===30))
 rows.daily_motion_summary.at(-1).steps=2100
 result=calculate(rows)
 assert.equal(result.metrics.find(metric=>metric.key==='activity').baseline,3000)
 assert.equal(result.metrics.find(metric=>metric.key==='activity').deficit,.7)
 assert.equal(result.score,86)
})
test('improvement is not penalized; absent metrics and zero baselines never become healthy zeros',()=>{
 const rows=fixture()
 rows.daily_motion_summary.at(-1).steps=4000
 assert.equal(calculate(rows).score,100)
 rows.stride_variability_daily=[]
 rows.postural_sway_daily=[]
 assert.equal(calculate(rows).score,null)
 for(const row of rows.daily_motion_summary)row.steps=0
 assert.equal(calculate(rows).metrics.find(metric=>metric.key==='activity').status,'zero_baseline')
})
test('gaps, duplicate protocols, other subjects and in-progress days are excluded',()=>{
 const rows=fixture()
 rows.turning_stability_daily.shift()
 assert.equal(calculate(rows).metrics.find(metric=>metric.key==='turning').status,'insufficient_baseline')
 rows.postural_sway_daily.push({...rows.postural_sway_daily.at(-1),protocol_id:'another'})
 assert.equal(calculate(rows).metrics.find(metric=>metric.key==='sway').status,'ambiguous_current')
 for(const values of Object.values(rows)) for(const row of values)row.subject_id='someone-else'
 assert.equal(calculate(rows).score,null)
 assert.equal(calculate(fixture(),{now:new Date('2026-12-05T08:00:00Z')}).score,null)
})
test('confirmed events contribute a full deficit and remain a separate visible signal',()=>{
 const event={subject_id:subjectId,occurred_at:'2026-12-05T03:00:00Z',event_type:'near_fall',confirmed:true}
 const result=calculate(fixture(),{events:[event]})
 assert.equal(result.eventDeficit,1)
 assert.equal(result.score,83)
 assert.equal(result.confirmedEventCount,1)
 assert.equal(calculate(fixture(),{events:[{...event,confirmed:false}]}).score,100)
})
