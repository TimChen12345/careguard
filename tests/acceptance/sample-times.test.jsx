import {describe,it,expect} from 'vitest'
import {render,screen} from '@testing-library/react'
import {buildVitalsFromLiveSamples} from '../../src/data/sleepData'
import {MotionLiveChart} from '../../src/components/MotionLiveChart'
import {formatReportClock} from '../../src/utils/reportTime.mjs'
const samples=[{recorded_at:'2026-12-05T19:57:00Z',heart_rate:63,respiratory_rate:14,in_bed:true},{recorded_at:'2026-12-05T21:55:00Z',heart_rate:64,respiratory_rate:14,in_bed:true}]
describe('sample timestamps are distinct from page refresh and ingestion time',()=>{
 it('refreshing a historical snapshot never re-times the samples',()=>{
  const first=buildVitalsFromLiveSamples(samples,{fetchedAt:new Date('2026-12-06T10:00:00Z')})
  const second=buildVitalsFromLiveSamples(samples,{fetchedAt:new Date('2026-12-06T10:01:00Z')})
  expect(first.eqTime).toBe('2026-12-06 05:55:00')
  expect(first.pageRefresh).toBe('2026-12-06 18:00:00')
  expect(second.pageRefresh).toBe('2026-12-06 18:01:00')
  expect(first.rxTime).toBeNull()
  expect(first.isHistorical).toBe(true)
  expect(first.chartStart).toBe('03:57:00')
  expect(first.chartEnd).toBe('05:55:00')
  expect(second.eqTime).toBe(first.eqTime)
  expect(second.timestamps).toEqual(first.timestamps)
 })
 it('only shows reception time when supplied by the data source',()=>{
  const vitals=buildVitalsFromLiveSamples([{...samples[1],received_at:'2026-12-05T21:55:04Z'}],{fetchedAt:new Date('2026-12-06T10:00:00Z')})
  expect(vitals.rxTime).toBe('2026-12-06 05:55:04')
 })
 it('the IMU chart uses recorded time instead of moving old samples to now',()=>{
  render(<MotionLiveChart rows={[{timestamp:samples[1].recorded_at,acc_z:9.81,acc_x:0,acc_y:0}]} refreshTimestamp={new Date('2026-12-06T10:00:00Z').getTime()}/>)
  expect(screen.getByRole('button').getAttribute('aria-label')).toContain('05:55:00')
  expect(formatReportClock(samples[1].recorded_at)).toBe('05:55:00')
 })
})
