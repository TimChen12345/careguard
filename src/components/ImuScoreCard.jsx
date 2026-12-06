'use client'

import { useTranslation } from './LocaleContext'
import { useEffect, useState } from 'react'
const bandNames={baseline_consistent:['Baseline consistent','接近个人基线'],minor_deviation:['Minor deviation','轻微偏离'],larger_deviation:['Larger deviation','较大偏离'],marked_deviation:['Marked deviation','明显偏离']}
const reasons={missing_current:['Missing measurement','缺少当天指标'],ambiguous_current:['Multiple measurement protocols','当天存在多个测量协议'],insufficient_baseline:['Needs 30 valid baseline days','需要 30 天有效基线'],zero_baseline:['Baseline cannot be normalized','基线无法归一化'],incomplete_day:['Day still in progress','当天尚未结束']}
export function ImuScoreCard({language='en',date}) {
  const localize = useTranslation(language)

 const zh=language==='zh'
 const [state,setState]=useState({loading:true,data:null,error:null})
 useEffect(()=>{
  let cancelled=false
  setState({loading:true,data:null,error:null})
  fetch(`/api/imu-score${date?`?date=${encodeURIComponent(date)}`:''}`,{cache:'no-store'}).then(async response=>{
   const data=await response.json()
   if(!response.ok) throw new Error(data.error||'Score unavailable')
   if(!cancelled)setState({loading:false,data,error:null})
  }).catch(()=>{if(!cancelled)setState({loading:false,data:null,error:true})})
  return ()=>{cancelled=true}
 },[date])
 const {data,loading,error}=state
 return <section className="imu-score-panel" aria-label={localize(zh?'IMU 功能状态评分':'IMU functional score')}>
  <div className="imu-score-main"><div><span className="eyebrow">{localize(zh?'个人 30 天基线对比':'Personal 30-day baseline')}</span><h3>{localize(zh?'IMU 功能状态分':'IMU functional score')}</h3><p>{localize(loading?(zh?'正在计算…':'Calculating…'):error?(zh?'评分暂时无法加载，请刷新页面。':'Score unavailable. Refresh to retry.'):data?.score===null?(zh?'有效数据不足，暂不评分':'Insufficient data to score'):bandNames[data.band]?.[zh?1:0])}</p></div><div className="imu-score-value"><strong>{localize(data?.score??'—')}</strong><span>/100</span></div></div>
  {localize(data&&<><div className="imu-score-meta"><span>{localize(zh?'数据日期':'Data date')} · {localize(data.date)}{localize(" · UTC+8")}</span><span>{localize(zh?'有效指标':'Available metrics')} · {localize(data.validMetricCount)}/{localize(data.totalMetricCount)}</span><span>{localize(data.isSynthetic?(zh?'模拟数据 · 计算结果':'Synthetic inputs · calculated score'):(zh?'按规则计算':'Rule-based calculation'))}</span></div><details><summary>{localize(zh?'查看计算依据和分项':'View calculation and components')}</summary><p>{localize(zh?'分数 = 100 ×（1 − 有效缺陷值的平均数）。只统计完整日期，基线为此前 30 天，不包含当天。':'Score = 100 × (1 − mean valid deficits). Completed days only; the baseline is the preceding 30 days, excluding the scored day.')}</p><div className="imu-score-table-wrap"><table><thead><tr>{localize((zh?['指标','当天','基线','有效天数','缺陷值']:['Metric','Current','Baseline','Days','Deficit']).map(label=><th key={label}>{localize(label)}</th>))}</tr></thead><tbody>{localize(data.metrics.map(metric=><tr key={metric.key}><td>{localize(zh?metric.zh:metric.label)}</td><td>{localize(metric.current===null?'—':Number(metric.current).toFixed(2))} {localize(metric.unit)}</td><td>{localize(metric.baseline===null?'—':Number(metric.baseline).toFixed(2))}</td><td>{localize(metric.baselineDays)}/30</td><td>{localize(metric.deficit===null?(reasons[metric.status]?.[zh?1:0]||'—'):metric.deficit.toFixed(3))}</td></tr>))}</tbody></table></div><p>{localize(zh?'尚未接入：坐站平滑度、左右步态对称性、动作切换质量；这些缺失项不按正常值计入。':'Not available: sit-to-stand smoothness, walking symmetry and transition quality. Missing measures are excluded, not scored as normal.')}</p><p>{localize(zh?'文献提供缺陷均值公式；具体映射为本项目的待校准规则：恶化 30% → 缺陷 0.7，恶化 50% → 缺陷 1，其间分段线性计算。至少需要 3 项有效指标。':'The supplied reference defines the mean-deficit formula. This implementation uses provisional piecewise calibration: 30% deterioration → 0.7 deficit; 50% → 1. At least 3 valid metrics are required.')}</p></details>{localize(data.confirmedEventCount>0&&<p role="alert">{localize(zh?'当天记录有已确认跌倒或近跌倒事件；该事件以缺陷 1 计入，需独立关注。':'A confirmed fall or near-fall was recorded; an event deficit of 1 is included and the event needs separate review.')}</p>)}</>)}
  <p className="imu-score-note">{localize(zh?'文献框架的工程实现，映射和等级尚未临床验证；不是跌倒概率或医学诊断。':'Reference-informed engineering implementation; calibration and bands are not clinically validated. Not a fall probability or diagnosis.')}</p>
 </section>
}
