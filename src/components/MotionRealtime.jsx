'use client'


import { useTranslation } from './LocaleContext'
import { useAccount } from './AccountContext'
import { LanguageToggle } from './LanguageToggle'
import { MotionLiveChart } from './MotionLiveChart'
import { isHistoricalSample } from '../utils/reportTime.mjs'
import { fmt, fmtClock } from '../utils/time'

function LiveMetric({ label, value, unit, icon, tone, status = 'Live model', statusTone = 'stable' }) {
  const localize = useTranslation()

  return <div className={`metric-card motion-live-card ${tone}`}>
    <div className="m-label"><span className="m-icon">{localize(icon)}</span>{localize(label)}</div>
    <div className={`m-value${String(value).length > 9 ? ' text' : ''}`}><span>{localize(value)}</span>{localize(unit ? <span className="unit">{localize(unit)}</span> : null)}</div>
    <div className="m-sub"><span className={`metric-status ${statusTone}`}><span className="dot" />{localize(status)}</span></div>
  </div>
}

const MOTION_STATES = {
  INACTIVE: ['Inactive', '静止'],
  SITTING: ['Sitting', '坐姿'],
  STANDING: ['Standing', '站立'],
  WALKING: ['Walking', '行走'],
  SIT_TO_STAND: ['Sit to stand', '坐站转换'],
}

function formatEquipmentTime(timestamp) {
  if (!timestamp) return '--'
  return fmt(new Date(timestamp))
}

export function MotionRealtime({ motion, status, loadError, onRefresh, language, onLanguageChange }) {
  const localize = useTranslation(language)

  const account = useAccount()

  const zh = language === 'zh'
  const connected = status === 'connected' && motion
  const now = new Date()
  const historical = connected && isHistoricalSample(motion.equipmentTimestamp,now)
  const loading = status === 'loading'
  const sourceStatus = loading
    ? (zh ? '正在加载…' : 'Loading…')
    : connected
      ? (zh ? '实时监测中' : 'Live monitoring')
      : loadError
        ? (zh ? `加载失败：${loadError}` : `Failed to load: ${loadError}`)
        : (zh ? '等待数据' : 'Waiting for data')
  const metricStatus = loading ? (zh ? '正在加载' : 'Loading') : connected ? (historical ? localize('Recorded device reading') : (zh ? '实时' : 'Live')) : (zh ? '不可用' : 'Unavailable')
  const state = connected ? (MOTION_STATES[motion.motionState]?.[zh ? 1 : 0] || motion.motionState.replaceAll('_', ' ')) : '--'
  const riskLevel = connected ? (motion.fallRisk < 25 ? (zh ? '较低事件指数' : 'Lower event index') : motion.fallRisk < 60 ? (zh ? '中等事件指数' : 'Moderate event index') : (zh ? '较高事件指数' : 'Higher event index')) : metricStatus
  const equipmentTime = connected ? formatEquipmentTime(motion.equipmentTimestamp) : '--'
  const receptionTime = connected && motion.receivedAt ? fmt(new Date(motion.receivedAt)) : localize('Not provided')
  const pageRefresh = connected && motion.fetchedAt ? fmt(new Date(motion.fetchedAt)) : '—'
  const chartStart = connected ? fmtClock(new Date(motion.recentRows[0].timestamp)) : '--:--:--'
  const chartEnd = connected ? fmtClock(new Date(motion.recentRows.at(-1).timestamp)) : '--:--:--'


  return <section className="motion-realtime monitoring-page">
    <div className="topbar">
      <div>
        <h2>{localize(zh ? '运动监测' : 'Motion monitoring')}</h2>
        <p className="desc">{localize(zh ? '查看当前活动、冲击事件和传感器趋势。' : 'Current activity, impact events and sensor trends.')} <span className="demo-label">{localize(zh ? '模拟数据' : 'Demo data')}</span></p>
      </div>
      <div className="topbar-meta resident-context">
        <LanguageToggle language={language} onChange={onLanguageChange} />
        <div><span className="lbl">{localize("Resident")}</span><strong>{account?.displayName || (zh ? '住户' : 'Resident')}</strong></div>
        <span className="context-divider" />
        <div><span className="lbl">{localize("Device")}</span><b>{localize("IMU-UNSW-01")}</b></div>
        <span className={`status-badge ${connected ? 'online' : 'pending'}`}><span className="dot" />{localize(connected ? (zh ? '在线' : 'Online') : loading ? (zh ? '正在连接' : 'Connecting') : (zh ? '离线' : 'Offline'))}</span>
      </div>
    </div>

    <div className="status-strip">
      <div className="strip-info">
        <span className="monitoring-live"><span className="dot" />{localize(historical ? 'Historical snapshot' : sourceStatus)}</span>
        <div className="divider" />
        <span>{localize(zh ? '最新采样时间' : 'Latest sample')} <b>{localize(equipmentTime)}</b></span>
      </div>
      <button type="button" className="btn refresh-button" disabled={loading} onClick={onRefresh} aria-label={localize(zh ? '刷新实时数据流' : 'Refresh live stream')} title={localize(zh ? '刷新实时数据流' : 'Refresh live stream')}>↻</button>
    </div>

    {connected && motion.liveSimulation && <p className="demo-data-notice">{localize('Live motion simulation · new sample every 2 seconds · separate from historical reports.')}</p>}
    {historical && <p className="demo-data-notice">{localize('Historical sample snapshot; refreshing checks for new records and does not change capture times. All times are Beijing time (UTC+8).')}</p>}
    <div className="section-head"><h3>{localize(zh ? '当前活动与传感器读数' : 'Activity & sensor readings')}</h3></div>

    <div className="metric-grid">
      <LiveMetric label={zh ? 'X 轴加速度' : 'Acceleration X'} value={connected ? motion.accelerationX.toFixed(3) : '--'} unit="g" tone="motion-x" status={metricStatus} icon="←" />
      <LiveMetric label={zh ? 'Y 轴加速度' : 'Acceleration Y'} value={connected ? motion.accelerationY.toFixed(3) : '--'} unit="g" tone="motion-y" status={metricStatus} icon="↑" />
      <LiveMetric label={zh ? 'Z 轴加速度' : 'Acceleration Z'} value={connected ? motion.accelerationZ.toFixed(3) : '--'} unit="g" tone="motion-z" status={metricStatus} icon="◉" />
      <LiveMetric label={zh ? '方向' : 'Orientation'} value={connected ? motion.orientation.toFixed(1) : '--'} unit="°" tone="motion-orientation" status={metricStatus} icon="◔" />
      <LiveMetric label={zh ? '运动状态' : 'Motion state'} value={state} tone="motion-state" status={metricStatus} icon="♟" />
      <LiveMetric label={zh ? '瞬时运动事件指数' : 'Instant motion event index'} value={connected ? motion.fallRisk : '--'} unit={connected ? '/100' : ''} tone="motion-risk" status={riskLevel} statusTone={connected && motion.fallRisk >= 60 ? 'warning' : 'stable'} icon="△" />
      <LiveMetric label={zh ? '冲击事件' : 'Impact events'} value={connected ? motion.impactEvents : '--'} tone="motion-impact" status={connected ? (zh ? '最近 60 个采样点' : 'Last 60 samples') : metricStatus} icon="◇" />
      <LiveMetric label={zh ? 'Wi-Fi 信号' : 'Wi-Fi signal'} value={connected ? motion.wifi : '--'} unit="dBm" tone="motion-wifi" status={connected ? (zh ? '已连接' : 'Connected') : metricStatus} icon="⌁" />
    </div>

    <div className="trend-panel">
      <div className="trend-head"><div><span className="eyebrow">{localize("The last 60 samples")}</span><h4>{localize("Motion trajectory")}</h4></div><div className="legend"><span><i style={{ background: '#72e5d8' }} />{localize("Acceleration")}</span><span><i style={{ background: '#8da9ff' }} />{localize("Orientation")}</span></div></div>
      <div className="chart-wrap">{localize(connected ? <MotionLiveChart rows={motion.recentRows}  /> : <div className="chart-empty">{localize(sourceStatus)}</div>)}</div>
      <div className="chart-foot"><span>{localize(chartStart)}</span><span className="refresh-tag"><span className={`dot${connected ? '' : ' idle'}`} />{localize(connected ? (zh ? '每 2 秒自动刷新' : 'Automatic refresh every 2 seconds') : sourceStatus)}</span><span>{localize(chartEnd)}</span></div>
    </div>

    <p className="motion-card-note">{localize("Page refreshed")}: {pageRefresh} · UTC+8</p>
    <div className="equip-info"><div className="ei-head"><span className="eyebrow">{localize("Equipment information")}</span><h5>{localize("Data acquisition link")}</h5></div><div className="ei-fields">
      <div className="f"><div className="lbl">{localize("Product key")}</div><div className="val">{localize("IMU-UNSW-01")}</div></div>
      <div className="f"><div className="lbl">{localize("Firmware version")}</div><div className="val">{localize("synthetic-v1")}</div></div>
      <div className="f"><div className="lbl">{localize("Battery level")}</div><div className="val">{localize(connected ? `${motion.battery}%` : '--')}</div></div>
      <div className="f"><div className="lbl">{localize("Data quality")}</div><div className="val good">{localize(connected ? `${Math.round(motion.signalQuality * 100)}%` : '--')}</div></div>
      <div className="f"><div className="lbl">{localize("Sample time (UTC+8)")}</div><div className="val">{localize(equipmentTime)}</div></div>
      <div className="f"><div className="lbl">{localize("Device reception time (UTC+8)")}</div><div className="val">{localize(receptionTime)}</div></div>
    </div></div>
  </section>
}
