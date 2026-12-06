import {render,screen,fireEvent,waitFor,cleanup} from '@testing-library/react'
import {beforeEach,afterEach,describe,it,expect,vi} from 'vitest'
import {LocaleContext} from '../../src/components/LocaleContext'
import {translateText} from '../../src/utils/pageTranslation'
const mocks=vi.hoisted(()=>({motion:vi.fn(),enrichment:vi.fn(),sleep:vi.fn()}))
vi.mock('../../src/actions/members',()=>({listMembers:vi.fn().mockResolvedValue([{id:'account',email:'demo@example.test',full_name:'Good'}]),createMember:vi.fn().mockResolvedValue({success:true,member:{email:'demo@example.test',temporaryPassword:'Connected'}}),removeMember:vi.fn().mockResolvedValue({success:true})}))
vi.mock('next/navigation',()=>({useRouter:()=>({push:vi.fn(),refresh:vi.fn()})}))
vi.mock('../../src/data/motionData',async load=>({...await load(),loadMonthlyMotionData:mocks.motion}))
vi.mock('../../src/data/motionOverviewMetrics',async load=>({...await load(),loadMotionOverviewEnrichment:mocks.enrichment}))
vi.mock('../../src/data/reportData',async load=>({...await load(),loadMonthlySleepData:mocks.sleep}))
import {buildOlderAdultDemo} from '../../lib/demo/older-adult.mjs'
import {analyzeMotionData} from '../../src/data/motionData'
import {calculateImuScore} from '../../lib/data/imu-score.mjs'
import {MembersManager} from '../../src/components/MembersManager'
import {MotionReport} from '../../src/components/MotionReport'
import {BlanketReport} from '../../src/components/BlanketReport'
import {MotionRealtime} from '../../src/components/MotionRealtime'
import {BlanketRealtime} from '../../src/components/BlanketRealtime'
import {buildMotionLiveSnapshotFromRows} from '../../src/data/motionData'
import {buildVitalsFromLiveSamples} from '../../src/data/sleepData'
const {data,identity}=buildOlderAdultDemo({id:'locale-test',email:'test@example.test'},new Date('2026-12-06T09:00:00Z'))
const raw=data.imu_motion_records.map(row=>({...row,timestamp:row.recorded_at,event_count:row.walking_speed_scale}))
const report={...analyzeMotionData(raw),baseline:{status:'ready',month:'2026-11',validDays:30,minimumDays:7,metrics:{}},fallEvents:[{id:'e',timestamp:'2026-12-05T02:00:00Z',location:'Bedroom',severity:'High',riskScore:80,eventType:'Elevated motion'}]}
const score=calculateImuScore({date:'2026-12-05',subjectId:identity.subjectId,rows:data,now:new Date('2026-12-06T09:00:00Z')})
const wrap=(children,language='zh')=><LocaleContext.Provider value={language}>{children}</LocaleContext.Provider>
beforeEach(()=>{
 mocks.motion.mockResolvedValue(report)
 mocks.sleep.mockImplementation(async month=>data.daily_sleep_summary.filter(row=>row.date.startsWith(month)))
 mocks.enrichment.mockResolvedValue({turning:data.turning_stability_monthly.at(-1),turningDaily:data.turning_stability_daily,stride:data.stride_variability_daily.find(row=>row.report_date==='2026-12-05'),sway:data.postural_sway_daily.find(row=>row.report_date==='2026-12-05'),inactivity:{daily:[{date:'2026-12-05',longestInactivityMinutes:450,monitoredMinutes:1440,inactivityPercentage:93.5}]},errors:{}})
 vi.stubGlobal('fetch',vi.fn().mockResolvedValue({ok:true,json:async()=>score}))
})
afterEach(()=>vi.unstubAllGlobals())
function englishRemainder(container) {
 return ((container.textContent||'').replace(/i0m7Bw2647o|IMU-UNSW-01|CareGuard|IMU|CSV|HRV|REM|MySQL|UTC\+8|CV|EN|Wi-Fi|dBm|m\/s|n=|RES-locale-test|SYN-OPENSIM-001|\bg\b/g,'').match(/[A-Za-z][A-Za-z-]*/g)||[]).filter(word=>!['g','X','Y','Z','v'].includes(word))
}
describe('complete Chinese rendering and safe round-trip switching',()=>{
 it('translates dynamic values without changing names or values',()=>{
  expect(translateText('2h 25m','zh')).toBe('2 小时 25 分钟')
  expect(translateText('Baseline ready: based on 30 valid days from 2026-11.','zh')).toContain('基线已就绪')
  expect(translateText('Jordan Miller','zh')).toBe('Jordan Miller')
  expect(translateText('CareGuard','zh')).toBe('CareGuard')
  expect(translateText('Daily steps','en')).toBe('Daily steps')
 })
 it('renders the full IMU report and scoring details in Chinese, then switches back without DOM mutations',async()=>{
  const view=render(wrap(<MotionReport language="en" onLanguageChange={()=>{}}/>,'en'))
  await screen.findByText('IMU activity report')
  view.rerender(wrap(<MotionReport language="zh" onLanguageChange={()=>{}}/>))
  await screen.findByText('IMU 功能状态分')
  await waitFor(()=>expect(view.container.querySelector('.imu-score-value strong')).toHaveTextContent(String(score.score)))
  fireEvent.click(screen.getByText('查看计算依据和分项'))
  expect(englishRemainder(view.container)).toEqual([])
  expect(screen.getByLabelText('报告月份')).toHaveValue('2026-12')
  view.rerender(wrap(<MotionReport language="en" onLanguageChange={()=>{}}/>,'en'))
  expect(await screen.findByText('IMU activity report')).toBeVisible()
  expect(view.container.textContent.replace('中文','')).not.toMatch(/[\u4e00-\u9fff]/)
 })
 it('renders the sleep report, baseline details and chart tooltip in Chinese',async()=>{
  const view=render(wrap(<BlanketReport language="zh" initialMonth="2026-12" onLanguageChange={()=>{}}/>))
  await waitFor(()=>expect(screen.getByText('睡眠概览')).toBeInTheDocument())
  await waitFor(()=>expect(mocks.sleep).toHaveBeenCalled())
  expect(englishRemainder(view.container)).toEqual([])
  const chart=view.container.querySelector('.interactive-chart')
  if(chart)fireEvent.mouseMove(chart,{clientX:100})
  expect(englishRemainder(view.container)).toEqual([])
 })
 it('renders real-time sensor cards and chart tooltips in Chinese',()=>{
  const motion=buildMotionLiveSnapshotFromRows(data.imu_vitals_live.map(row=>({...row,timestamp:row.recorded_at})))
  const view=render(wrap(<MotionRealtime motion={motion} status="connected" language="zh" onLanguageChange={()=>{}} onRefresh={()=>{}}/>))
  expect(englishRemainder(view.container)).toEqual([])
  cleanup()
  const vitals=buildVitalsFromLiveSamples(data.sleep_vitals_live)
  const sleepView=render(wrap(<BlanketRealtime vitals={vitals} language="zh" onLanguageChange={()=>{}} onRefresh={()=>{}}/>))
  expect(englishRemainder(sleepView.container).filter(word=>!['DEMO-SLEEP'].includes(word))).toEqual([])
 })

 it('translates account management without translating names or passwords',async()=>{
  render(wrap(<MembersManager/>))
  expect(await screen.findByText('Good')).toBeVisible()
  expect(screen.getByRole('heading',{name:'账号'})).toBeVisible()
  fireEvent.change(screen.getByLabelText('邮箱'),{target:{value:'demo@example.test'}})
  fireEvent.change(screen.getByLabelText('临时密码'),{target:{value:'Connected'}})
  fireEvent.click(screen.getByRole('button',{name:'创建账号'}))
  expect(await screen.findByText('账号已创建。')).toBeVisible()
  expect(screen.getByText('Connected',{exact:false})).toHaveTextContent('Connected')
 })

})
