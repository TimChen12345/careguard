
import { useTranslation } from './LocaleContext'
import { useState } from 'react'

function maxValue(rows, field) {
  return Math.max(...rows.map((row) => row[field]), 1)
}

function formatDate(date, language = 'en') {
  return new Date(`${date}T00:00:00Z`).toLocaleDateString(language === 'zh' ? 'zh-CN' : 'en-AU', { day: 'numeric', month: 'short', timeZone: 'UTC' })
}

function tooltipPosition(index, count) {
  const left = `${((index + 0.5) / Math.max(count, 1)) * 100}%`
  const transform = index <= 1 ? 'translateX(0)' : index >= count - 2 ? 'translateX(-100%)' : 'translateX(-50%)'
  return { left, transform }
}

function Tooltip({ row, values, position, language }) {
  const localize = useTranslation(language)

  return <div className="motion-chart-tooltip" style={position} role="status">
    <b>{localize(formatDate(row.date, language))}</b>
    {localize(values.map((value) => <span key={value.label}><i style={{ background: value.color }} />{localize(value.label)}<strong>{localize(value.value)}</strong></span>))}
  </div>
}

function BarChart({ rows, field, color, format, language }) {
  const localize = useTranslation(language)

  const [activeIndex, setActiveIndex] = useState(null)
  const max = maxValue(rows, field)
  const activeRow = activeIndex === null ? null : rows[activeIndex]
  return <div className="motion-bar-chart" role="img" aria-label={localize(language === 'zh' ? '每日步数' : 'Steps by day')} onMouseLeave={() => setActiveIndex(null)}>
    {localize(activeRow ? <Tooltip row={activeRow} language={language} position={tooltipPosition(activeIndex, rows.length)} values={[{ label: language === 'zh' ? '步数' : 'Steps', color, value: format(activeRow[field]) }]} /> : null)}
    {localize(rows.map((row, index) => <div className={`motion-bar-column${activeIndex === index ? ' active' : ''}`} key={row.date} onMouseEnter={() => setActiveIndex(index)} onFocus={() => setActiveIndex(index)} onBlur={() => setActiveIndex(null)} tabIndex="0" role="button" aria-label={localize(`${formatDate(row.date, language)}${language === 'zh' ? '：' : ': '}${format(row[field])}`)}>
      <div className="motion-bar" style={{ height: `${Math.max((row[field] / max) * 100, 2)}%`, background: color }} />
    </div>))}
  </div>
}

function TimeMixChart({ rows, language }) {
  const localize = useTranslation(language)

  const [activeIndex, setActiveIndex] = useState(null)
  const activeRow = activeIndex === null ? null : rows[activeIndex]
  const datasets = [
    { field: 'timeInBedMin', color: '#8b72e6', label: language === 'zh' ? '卧床' : 'Time in bed' },
    { field: 'restingTimeMin', color: '#14b8a6', label: language === 'zh' ? '休息' : 'Resting' },
    { field: 'workingTimeMin', color: '#f2a93b', label: language === 'zh' ? '工作' : 'Working' },
    { field: 'exerciseDurationMin', color: '#f06f8b', label: language === 'zh' ? '运动' : 'Exercise' },
  ]
  return <div className="motion-time-chart" onMouseLeave={() => setActiveIndex(null)}>
    <div className="motion-chart-scale"><span>{localize("24h")}</span><span>{localize("12h")}</span><span>0</span></div>
    <div className="motion-stack-chart" role="img" aria-label={localize(language === 'zh' ? '每日时间分布（分钟）' : 'Daily time mix in minutes')}>
      {localize(rows.map((row, index) => <div key={row.date} className={`motion-stack-column${activeIndex === index ? ' active' : ''}`} onMouseEnter={() => setActiveIndex(index)} onFocus={() => setActiveIndex(index)} tabIndex="0" role="button" aria-label={localize(`${formatDate(row.date, language)}${language === 'zh' ? ' 时间分布' : ' time mix'}`)}>
        <div className="motion-stack-track">
          {localize(datasets.map((dataset) => <div key={dataset.field} className="motion-stack-segment" style={{ height: `${(row[dataset.field] / 1440) * 100}%`, background: dataset.color }} />))}
        </div>
      </div>))}
    </div>
    {localize(activeRow ? <Tooltip row={activeRow} language={language} position={tooltipPosition(activeIndex, rows.length)} values={datasets.map((dataset) => ({ label: dataset.label, color: dataset.color, value: `${Math.round(activeRow[dataset.field])} ${language === 'zh' ? '分钟' : 'min'}` }))} /> : null)}
  </div>
}

function ChartCard({ title, detail, children, legend }) {
  const localize = useTranslation()

  return <article className="motion-chart-card"><div className="motion-chart-head"><div><h4>{localize(title)}</h4><p>{localize(detail)}</p></div>{localize(legend ? <div className="motion-chart-legend">{localize(legend)}</div> : null)}</div>{localize(children)}<div className="motion-chart-days"><span>{localize("1 Aug")}</span><span>{localize("Mid-month")}</span><span>{localize("31 Aug")}</span></div></article>
}

export function MotionCharts({ rows, language = 'en' }) {
  const localize = useTranslation(language)

  return <div className="motion-charts">
    <ChartCard title={localize("Steps per day")} detail={language === 'zh' ? '基于行走记录估算' : 'Estimated from walking records'}><BarChart rows={rows} language={language} field="steps" color="#14b8a6" format={(value) => `${value.toLocaleString()} ${language === 'zh' ? '步' : 'steps'}`} /></ChartCard>
    <ChartCard title={localize("Daily time mix")} detail={language === 'zh' ? '按活动类别统计的实际分钟数' : 'Actual minutes by activity category'} legend={<><span><i style={{ background: '#8b72e6' }} />{localize("Bed")}</span><span><i style={{ background: '#14b8a6' }} />{localize("Rest")}</span><span><i style={{ background: '#f2a93b' }} />{localize("Work")}</span><span><i style={{ background: '#f06f8b' }} />{localize("Exercise")}</span></>}><TimeMixChart rows={rows} language={language} /></ChartCard>
  </div>
}
