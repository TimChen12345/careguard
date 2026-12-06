'use client'


import { useTranslation } from './LocaleContext'
import { useAccount } from './AccountContext'
import { VitalChart } from './VitalChart'
import { LanguageToggle } from './LanguageToggle'

function MetricCard({ iconBg, icon, label, value, unit, sub, textValue }) {
  const localize = useTranslation()

  return (
    <div className="metric-card">
      <div className="m-label">
        <span className="m-icon" style={{ background: iconBg }}>
          {localize(icon)}
        </span>
        {localize(label)}
      </div>
      <div className={`m-value${textValue ? ' text' : ''}`}>
        <span>{localize(value)}</span>
        {localize(unit ? <span className="unit">{localize(unit)}</span> : null)}
      </div>
      <div className="m-sub">{localize(sub)}</div>
    </div>
  )
}

export function BlanketRealtime({ vitals, loadError, onRefresh, language = 'en', onLanguageChange }) {
  const localize = useTranslation(language)

  const account = useAccount()

  const zh = language === 'zh'

  if (!vitals) {
    return (
      <section className="monitoring-page blanket-realtime">
        <div className="empty-state">
          <h4>{localize(zh ? '暂无实时睡眠数据' : 'No live sleep data yet')}</h4>
          <p>
            {localize(loadError
              ? (zh ? `加载失败：${loadError}` : `Failed to load: ${loadError}`)
              : (zh
                ? '暂无实时睡眠数据，请导入或接入设备数据。'
                : 'No live sleep samples yet. Import data or connect a device.'))}
          </p>
          <button type="button" className="btn" onClick={onRefresh} style={{ marginTop: 16 }}>
            {localize(zh ? '重新加载' : 'Reload data')}
          </button>
        </div>
      </section>
    )
  }

  const stage = zh
    ? ({
        Awake: '清醒',
        'Light sleep': '浅睡眠',
        'Deep sleep': '深睡眠',
        REM: '快速眼动睡眠',
        Other: '其他',
      }[vitals.stage] || vitals.stage)
    : vitals.stage
  const moveLabel = zh
    ? ({ None: '无', Slight: '轻微', Moderate: '中等' }[vitals.moveState] || vitals.moveState)
    : vitals.moveState
  const wifiSub =
    typeof vitals.wifi === 'number'
      ? (vitals.wifi > -50
        ? (zh ? '信号质量：优秀（由采样新鲜度估算）' : 'Signal quality: Excellent (estimated from sample freshness)')
        : vitals.wifi > -65
          ? (zh ? '信号质量：良好（由采样新鲜度估算）' : 'Signal quality: Good (estimated from sample freshness)')
          : (zh ? '信号质量：一般（由采样新鲜度估算）' : 'Signal quality: Fair (estimated from sample freshness)'))
      : (zh ? '当前数据集中未提供' : 'Not available in current dataset')
  const hrvSub = typeof vitals.hrv === 'number'
    ? (zh ? '由近期心率波动估算' : 'Estimated from recent heart-rate variability')
    : (zh ? '放松 / 焦虑评分' : 'Relaxation / anxiety score')
  const moveSub =
    vitals.moveState === 'None' ? (zh ? '信号振幅：4' : 'Signal amplitude: 4') : (zh ? '信号振幅：17' : 'Signal amplitude: 17')
  const historical = vitals.isHistorical === true
  const liveSimulation = vitals.liveSimulation === true
  const dateLabel = vitals.recordDate || vitals.recordDateLabel || '—'
  const conditionText = vitals.inBed
    ? (zh
      ? `${account?.displayName || (zh ? '住户' : 'Resident')} 当前在床，处于${stage}。心率和呼吸频率均在已配置的监测范围内。`
      : `${account?.displayName || (zh ? '住户' : 'Resident')} is in bed and currently in ${vitals.stage.toLowerCase()}. Heart rate and respiratory rate are within the configured monitoring range.`)
    : (zh
      ? `${account?.displayName || (zh ? '住户' : 'Resident')} 当前不在床。监测器继续接收空床信号。`
      : `${account?.displayName || (zh ? '住户' : 'Resident')} is currently out of bed. The monitor is still receiving vacant-bed signals.`)

  return (
    <section className="monitoring-page blanket-realtime">
      <div className="topbar">
        <div>
          <span className="eyebrow">{localize("Sleep Blanket · ")}{localize(dateLabel)}{localize(' ')}
            <span className="live-chip">
              <span className="dot" />
              {localize(liveSimulation ? 'Live simulation' : historical ? 'Historical snapshot' : 'Live')}
            </span>
          </span>
          <h2>{localize(zh ? '睡眠监测' : 'Sleep monitoring')}</h2>
          <p className="desc">
            {localize(zh
              ? '在床状态、生命体征和睡眠趋势。'
              : 'Bed occupancy, vital signs and sleep trends.')} <span className="demo-label">{localize(zh ? '模拟数据' : 'Demo data')}</span>
          </p>
        </div>
        <div className="topbar-meta resident-context">
          <LanguageToggle language={language} onChange={onLanguageChange} />
          <span className="lbl">{localize(zh ? '住户' : 'Resident')}</span>
          <strong>{account?.displayName || (zh ? '住户' : 'Resident')}</strong>
          <span className="context-divider" />
          <span>{localize(zh ? '设备' : 'Device')} <b>{localize(vitals.deviceId || 'SB-11111296')}</b></span>
          <span className={`status-badge ${historical ? 'pending' : 'online'}`}><span className="dot" />{localize(historical ? 'Historical data' : 'Online')}</span>
        </div>
      </div>

      <div className="status-strip">
        <div className="strip-info">
          <span>{localize("Last report ")}<b>{localize(vitals.lastReport)}</b>
          </span>
          <div className="divider" />
          <span>{localize("Page refreshed ")}<b>{localize(vitals.pageRefresh)}</b>
          </span>
        </div>
        <button type="button" className="btn refresh-button" onClick={onRefresh} aria-label={localize(zh ? '刷新实时数据流' : 'Refresh live stream')} title={localize(zh ? '刷新实时数据流' : 'Refresh live stream')}>
          ↻
        </button>
      </div>

      {liveSimulation && <p className="demo-data-notice">{localize('Live bedside simulation · new sample every 2 seconds · separate from historical sleep routines and reports.')}</p>}
      {historical && <p className="demo-data-notice">{localize('Historical sample snapshot; refreshing checks for new records and does not change capture times. All times are Beijing time (UTC+8).')}</p>}
      <div className="condition-card">
        <span className="condition-icon"><span className="dot" /></span>
        <div>
          <span className="eyebrow">{localize(historical ? 'Condition at sample time' : 'Current condition')}</span>
          <h3>{localize(vitals.inBed ? (zh ? '稳定' : 'Stable') : (zh ? '空床' : 'Vacant'))}</h3>
          <p>{localize(historical ? 'The readings below describe the recorded sample, not the resident’s current condition.' : conditionText)}</p>
        </div>
      </div>

      <div className="section-head">
        <div>
          <span className="eyebrow">{localize(historical ? 'Recorded sample status' : 'Real-time status')}</span>
          <h3>{localize(historical ? 'Sleep signals at sample time' : 'Sleep signals at this moment')}</h3>
        </div>
      </div>

      <div className="metric-grid">
        <MetricCard
          iconBg="#fdeceb"
          label="Heart rate"
          value={vitals.hr}
          unit="bpm"
          sub={historical ? 'Recorded device reading' : 'Live device reading'}
          icon={
            <svg viewBox="0 0 24 24" fill="none" stroke="#e11d48" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.6l-1-1a5.5 5.5 0 0 0-7.8 7.8l1 1L12 21l7.8-7.6 1-1a5.5 5.5 0 0 0 0-7.8z" />
            </svg>
          }
        />
        <MetricCard
          iconBg="#e7fbf8"
          label="Respiratory rate"
          value={vitals.rr}
          unit="br/min"
          sub={historical ? 'Recorded device reading' : 'Live device reading'}
          icon={
            <svg viewBox="0 0 24 24" fill="none" stroke="#0f9c8c" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M2 12c1.5 0 1.5-3 3-3s1.5 3 3 3 1.5-3 3-3 1.5 3 3 3 1.5-3 3-3 1.5 3 3 3" />
            </svg>
          }
        />
        <MetricCard
          iconBg="#eef1f6"
          label="In bed"
          value={vitals.inBed ? 'Occupied' : 'Vacant'}
          textValue
          sub="Judged from pressure signal stability"
          icon={
            <svg viewBox="0 0 24 24" fill="none" stroke="#475069" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <rect x="2" y="10" width="20" height="8" rx="2" />
              <path d="M4 10V7a2 2 0 0 1 2-2h4M9 18v2M17 18v2" />
            </svg>
          }
        />
        <MetricCard
          iconBg="#eef1f6"
          label="Sleep stage"
          value={vitals.stage}
          textValue
          sub="Protocol status value"
          icon={
            <svg viewBox="0 0 24 24" fill="none" stroke="#475069" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M20 12a8 8 0 1 1-8-8" />
              <path d="M20 4l-8 8" />
            </svg>
          }
        />
        <MetricCard
          iconBg="#f2edff"
          label={zh ? '身体活动' : 'Body movement'}
          value={moveLabel}
          textValue
          sub={moveSub}
          icon={
            <svg viewBox="0 0 24 24" fill="none" stroke="#475069" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <circle cx="12" cy="5" r="2" />
              <path d="M12 7v6l-3 7M12 13l3 7M9 10h6" />
            </svg>
          }
        />
        <MetricCard
          iconBg="#fef3e2"
          label="Sleep apnea"
          value={vitals.apnea}
          unit="sec"
          sub="Current episode duration"
          icon={
            <svg viewBox="0 0 24 24" fill="none" stroke="#b5710a" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
              <circle cx="12" cy="12" r="9" />
              <path d="M12 7v5l3 3" />
            </svg>
          }
        />
        <MetricCard
          iconBg="#e7fbf8"
          label="HRV status"
          value={vitals.hrv}
          sub={hrvSub}
          icon={
            <svg viewBox="0 0 24 24" fill="none" stroke="#0f9c8c" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M3 12h4l2-8 4 16 2-8h6" />
            </svg>
          }
        />
        <MetricCard
          iconBg="#eef1f6"
          label="Wi-Fi signal"
          value={vitals.wifi}
          unit="dBm"
          sub={wifiSub}
          icon={
            <svg viewBox="0 0 24 24" fill="none" stroke="#475069" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M5 12.5a10 10 0 0 1 14 0M8 15.5a6 6 0 0 1 8 0M11.5 18.5a1.8 1.8 0 0 1 1 0" />
            </svg>
          }
        />
      </div>

      <div className="trend-panel">
        <div className="trend-head">
          <div>
            <span className="eyebrow">{localize("The last 60 samples")}</span>
            <h4>{localize("Vital signs trajectory")}</h4>
          </div>
          <div className="legend">
            <span>
              <i style={{ background: 'var(--rose)' }} />{localize("Heart rate")}</span>
            <span>
              <i style={{ background: 'var(--teal-400)' }} />{localize("Respiratory rate")}</span>
          </div>
        </div>
        <div className="chart-wrap">
          <VitalChart
            hrSeries={vitals.hrSeries}
            rrSeries={vitals.rrSeries}
            timestamps={vitals.timestamps}
          />
        </div>
        <div className="chart-foot">
          <span>{localize(vitals.chartStart)}</span>
          <span className="refresh-tag">
            <span className="dot" />
            {localize(liveSimulation ? 'New simulated sample every 2 seconds' : 'Checks for new records every 2 seconds')}
          </span>
          <span>{localize(vitals.chartEnd)}</span>
        </div>
      </div>

      <div className="equip-info">
        <div className="ei-head">
          <span className="eyebrow">{localize("Equipment information")}</span>
          <h5>{localize("Data acquisition link")}</h5>
        </div>
        <div className="ei-fields">
          <div className="f">
            <div className="lbl">{localize("Product key")}</div>
            <div className="val">{localize("i0m7Bw2647o")}</div>
          </div>
          <div className="f">
            <div className="lbl">{localize("Firmware version")}</div>
            <div className="val">2.0.25+11.3.9</div>
          </div>
          <div className="f">
            <div className="lbl">{localize("Sample time (UTC+8)")}</div>
            <div className="val">{localize(vitals.eqTime)}</div>
          </div>
          <div className="f">
            <div className="lbl">{localize("Device reception time (UTC+8)")}</div>
            <div className="val">{vitals.rxTime || localize('Not provided')}</div>
          </div>
        </div>
      </div>
    </section>
  )
}
