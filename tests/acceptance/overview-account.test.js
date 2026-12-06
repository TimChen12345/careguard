import {beforeEach,describe,it,expect,vi} from 'vitest'
const mocks=vi.hoisted(()=>({inactivity:vi.fn(),turning:vi.fn(),daily:vi.fn(),stride:vi.fn(),sway:vi.fn()}))
vi.mock('../../src/data/inactivityDataAdapter',()=>({loadMonthlyInactivity:mocks.inactivity}))
vi.mock('../../src/data/turningStabilityData',()=>({fetchTurningStability:mocks.turning,fetchTurningStabilityDaily:mocks.daily}))
vi.mock('../../src/data/strideVariabilityData',()=>({fetchStrideVariabilityMonth:mocks.stride}))
vi.mock('../../src/data/posturalSwayData',()=>({fetchPosturalSwayMonth:mocks.sway}))
import {loadMotionOverviewEnrichment,strideCardForDay,turningStabilityCardForDay,swayCardForDay} from '../../src/data/motionOverviewMetrics'
import {analyzeMotionData} from '../../src/data/motionData'
import {buildOlderAdultDemo} from '../../lib/demo/older-adult.mjs'
describe('account overview metric regression',()=>{
 beforeEach(()=>{
  vi.clearAllMocks()
  mocks.inactivity.mockResolvedValue({daily:[]})
  mocks.turning.mockResolvedValue({overall_score:84})
  mocks.daily.mockResolvedValue([{report_date:'2026-12-05',overall_score:84}])
  mocks.stride.mockResolvedValue([{report_date:'2026-12-05',status:'baseline_only',stride_time_cv_percent:4.2,valid_stride_count:1000}])
  mocks.sway.mockResolvedValue([{report_date:'2026-12-05',status:'ready',current_median_rms_g:.03}])
 })
 it('uses the report account when MotionDashboard calls without an explicit subject argument',async()=>{
  const subjectId='RES-account-a'
  const result=await loadMotionOverviewEnrichment({summary:{profile:{userId:subjectId}},rows:[{date:'2026-12-05'}]})
  expect(mocks.turning).toHaveBeenCalledWith(subjectId,'2026-12')
  expect(mocks.daily).toHaveBeenCalledWith(subjectId,'2026-12')
  expect(mocks.stride).toHaveBeenCalledWith(expect.objectContaining({subjectId}))
  expect(mocks.sway).toHaveBeenCalledWith(expect.objectContaining({subjectId}))
  expect(strideCardForDay(result,{}).value).not.toBe('—')
  expect(turningStabilityCardForDay(result,{date:'2026-12-05'}).value).not.toBe('—')
  expect(swayCardForDay(result).value).not.toBe('—')
 })
 it('does not fall back to another demo identity if the account is missing',async()=>{
  const result=await loadMotionOverviewEnrichment({rows:[{date:'2026-12-05'}]})
  expect(result.status).toBe('empty')
  expect(mocks.turning).not.toHaveBeenCalled()
 })
 it('counts simulated sit-to-stand events consistently with the stored daily summary',()=>{
  const {data}=buildOlderAdultDemo({id:'overview-count-test',email:'test@example.test'},new Date('2026-12-06T09:00:00Z'))
  const raw=data.imu_motion_records.map(row=>({...row,timestamp:row.recorded_at}))
  const report=analyzeMotionData(raw)
  const day=report.rows.find(row=>row.date==='2026-12-05')
  const stored=data.daily_motion_summary.find(row=>row.date===day.date)
  expect(day.sitToStand).toBeGreaterThan(0)
  expect(day.sitToStand).toBe(stored.sit_to_stand)
  // Existing v2 rows predate the explicit count field and must still work.
  const legacy=analyzeMotionData(raw.map(({sit_to_stand_count,...row})=>row)).rows.find(row=>row.date===day.date)
  expect(legacy.sitToStand).toBe(stored.sit_to_stand)
 })
})
