import {render,screen,fireEvent,waitFor} from '@testing-library/react'
import {afterEach,describe,it,expect,vi} from 'vitest'
import {ImuScoreCard} from '../../src/components/ImuScoreCard'
afterEach(()=>vi.unstubAllGlobals())
describe('IMU score dashboard card',()=>{
 it('shows the computed score and explains its provisional calibration',async()=>{
  vi.stubGlobal('fetch',vi.fn().mockResolvedValue({ok:true,json:async()=>({score:40,date:'2026-12-05',band:'larger_deviation',validMetricCount:3,totalMetricCount:5,isSynthetic:true,metrics:[],confirmedEventCount:0})}))
  render(<ImuScoreCard language="en" />)
  expect(await screen.findByText('40')).toBeVisible()
  expect(screen.getByText(/Synthetic inputs/)).toBeVisible()
  fireEvent.click(screen.getByText('View calculation and components'))
  expect(screen.getByText(/30% deterioration/)).toBeVisible()
  expect(screen.getByText(/not clinically validated/)).toBeVisible()
 })
 it('does not replace missing measurements with a healthy score',async()=>{
  vi.stubGlobal('fetch',vi.fn().mockResolvedValue({ok:true,json:async()=>({score:null,date:'2026-12-05',validMetricCount:1,totalMetricCount:5,isSynthetic:true,metrics:[],confirmedEventCount:0})}))
  render(<ImuScoreCard />)
  expect(await screen.findByText('Insufficient data to score')).toBeVisible()
  expect(screen.queryByText('100')).not.toBeInTheDocument()
 })
 it('clears a previous score when switching dates and a request fails',async()=>{
  vi.stubGlobal('fetch',vi.fn().mockResolvedValueOnce({ok:true,json:async()=>({score:86,date:'2026-12-05',band:'minor_deviation',validMetricCount:5,totalMetricCount:5,metrics:[],confirmedEventCount:0})}).mockRejectedValueOnce(new Error('offline')))
  const {rerender}=render(<ImuScoreCard date="2026-12-05" />)
  expect(await screen.findByText('86')).toBeVisible()
  rerender(<ImuScoreCard date="2026-12-04" />)
  await waitFor(()=>expect(screen.getByText('Score unavailable. Refresh to retry.')).toBeVisible())
  expect(screen.queryByText('86')).not.toBeInTheDocument()
 })
})
