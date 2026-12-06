import { reportDateKey } from '../../src/utils/reportTime.mjs'

export const IMU_SCORE_METHOD = 'personal-deficit-v1'
export const METRICS = [
 {key:'gaitSpeed',label:'Gait speed',zh:'步速',direction:'lower',collection:'stride_variability_daily',field:'gait_speed_m_s',unit:'m/s'},
 {key:'strideVariability',label:'Stride variability',zh:'步态变异率',direction:'higher',collection:'stride_variability_daily',field:'stride_time_cv_percent',unit:'%'},
 {key:'turning',label:'Turning stability',zh:'转身稳定性',direction:'lower',collection:'turning_stability_daily',field:'overall_score',unit:'/100'},
 {key:'sway',label:'Postural sway',zh:'姿势晃动',direction:'higher',collection:'postural_sway_daily',field:'current_median_rms_g',unit:'g'},
 {key:'activity',label:'Daily activity',zh:'日常活动量',direction:'lower',collection:'daily_motion_summary',field:'steps',unit:'steps'},
]
const validNumber = value => value !== null && value !== undefined && value !== '' && Number.isFinite(Number(value)) ? Number(value) : null

// Engineering calibration, not a validated clinical threshold. The supplied
// reference illustrates ~30% decline as ~0.7 deficit but gives no complete map.
export function deteriorationDeficit(fraction) {
 const value=Math.max(0,fraction)
 return Math.min(1,value<=.3 ? value/.3*.7 : .7+(value-.3)/.2*.3)
}
export function scoreDeficits(deficits) {
 const valid=deficits.filter(value=>Number.isFinite(value)&&value>=0&&value<=1)
 if(!valid.length) return null
 return Math.round(100*(1-valid.reduce((sum,v)=>sum+v,0)/valid.length))
}
function dateOf(row) { return String(row.report_date || row.date || '').slice(0,10) }
function valueOf(row,metric) {
 // No cadence/step-count substitution for gait speed; use explicit measurements
 // or derived step length/time only when both are available with valid units.
 if(metric.key==='gaitSpeed') {
  const measured=validNumber(row.gait_speed_m_s)
  if(measured!==null) return measured>0?measured:null
  const length=validNumber(row.mean_step_length_m),time=validNumber(row.mean_step_time_s)
  return length>0&&time>0 ? length/time : null
 }
 return validNumber(row[metric.field])
}
function eligible(row) {
 return !row.status || ['ready','baseline_only'].includes(row.status)
}
// Rows must already have been scoped to the authenticated account by the SQL layer.
export function calculateImuScore({date,subjectId,rows,events=[],now=new Date()}) {
 const end=new Date(`${date}T00:00:00+08:00`)
 if(Number.isNaN(end.getTime()) || reportDateKey(end)!==date) throw new Error('Invalid score date')
 const baselineStart=reportDateKey(new Date(end.getTime()-30*86400000))
 const currentComplete=date<reportDateKey(now)
 const usedRows=[]
 const metrics=METRICS.map(metric=>{
  const candidates=(rows[metric.collection]||[]).filter(row=>row.subject_id===subjectId&&eligible(row))
  // A metric must come from one dataset/protocol per day; ambiguous duplicates
  // are excluded, rather than silently mixing different measurements.
  const byDate=new Map()
  for(const row of candidates) {
   const day=dateOf(row)
   if(day<baselineStart||day>date) continue
   const items=byDate.get(day)||[];items.push(row);byDate.set(day,items)
  }
  const history=[]
  for(const [day,items] of byDate) {
   if(day>=date||items.length!==1) continue
   const value=valueOf(items[0],metric)
   if(value!==null&&value>=0) history.push({value,row:items[0]})
  }
  const today=byDate.get(date)||[]
  const current=today.length===1?valueOf(today[0],metric):null
  const baseline=history.length===30?history.reduce((sum,item)=>sum+item.value,0)/30:null
  let status=!currentComplete?'incomplete_day':today.length>1?'ambiguous_current':current===null||current<0?'missing_current':history.length<30?'insufficient_baseline':baseline<=0?'zero_baseline':'ready'
  const worsening=status==='ready'?Math.max(0,metric.direction==='lower'?(baseline-current)/baseline:(current-baseline)/baseline):null
  const deficit=worsening===null?null:deteriorationDeficit(worsening)
  if(status==='ready') usedRows.push(today[0],...history.map(item=>item.row))
  return {...metric,current,baseline,baselineDays:history.length,status,worsening,deficit}
 })
 const confirmedEvents=events.filter(event=>event.subject_id===subjectId&&event.confirmed===true&&['fall','near_fall'].includes(event.event_type)&&reportDateKey(event.occurred_at)===date)
 const deficits=metrics.filter(metric=>metric.status==='ready').map(metric=>metric.deficit)
 if(currentComplete&&confirmedEvents.length) deficits.push(1)
 // A general movement-quality score requires multiple measures, including one
 // movement quality metric; activity count alone is not a quality assessment.
 const readyMetrics=metrics.filter(metric=>metric.status==='ready')
 const enough=readyMetrics.length>=3&&readyMetrics.some(metric=>metric.key!=='activity')
 const score=enough?scoreDeficits(deficits):null
 const band=score===null?'unavailable':score>=90?'baseline_consistent':score>=70?'minor_deviation':score>=40?'larger_deviation':'marked_deviation'
 return {method:IMU_SCORE_METHOD,date,baselineStart,baselineEnd:reportDateKey(new Date(end.getTime()-86400000)),baselineRequiredDays:30,score,band,status:score===null?'insufficient_data':'ready',metrics,validMetricCount:readyMetrics.length,totalMetricCount:METRICS.length,missingMetrics:['sit-to-stand smoothness','walking symmetry','transition quality'],eventDeficit:confirmedEvents.length?1:null,confirmedEventCount:confirmedEvents.length,isSynthetic:usedRows.some(row=>row.is_sample===true||row.source_type==='synthetic'||String(row.generation_model||'').startsWith('older_adult_routine')),calibration:{declineAtDeficit07:.3,declineAtDeficit1:.5},provisional:true}
}
