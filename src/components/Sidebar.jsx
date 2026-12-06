'use client'


import { useTranslation } from './LocaleContext'
import { useAccount } from './AccountContext'
import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { useRouter } from 'next/navigation'
import { createClient } from '../../lib/data/client'

function useActiveIndicator(activeKey) {
  const ref = useRef(null)
  useLayoutEffect(() => {
    const container = ref.current
    if (!container) return
    const update = () => {
      const button = container.querySelector('button[aria-current="page"]')
      const slider = container.querySelector('[data-indicator]')
      if (!button || !slider) return
      slider.style.width = `${button.offsetWidth}px`
      slider.style.height = `${button.offsetHeight}px`
      slider.style.transform = `translate(${button.offsetLeft}px, ${button.offsetTop}px)`
    }
    update()
    const observer = new ResizeObserver(update)
    observer.observe(container)
    container.querySelectorAll('button').forEach(button => observer.observe(button))
    return () => observer.disconnect()
  }, [activeKey])
  return ref
}

function ActivityIcon({ className = '' }) {
  const localize = useTranslation()

  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M2 12h4l2 7 4-14 3 9 2-5h5" />
    </svg>
  )
}

function BlanketIcon({ className = '' }) {
  const localize = useTranslation()

  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M4 18V9.8A2.8 2.8 0 0 1 6.8 7h10.4A2.8 2.8 0 0 1 20 9.8V18" />
      <path d="M4 13h16M4 18h16M7 7V5.5A1.5 1.5 0 0 1 8.5 4h7A1.5 1.5 0 0 1 17 5.5V7" />
      <path d="M2.5 18h19" />
    </svg>
  )
}

function UsersIcon({ className = '' }) {
  const localize = useTranslation()

  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2" />
      <circle cx="9" cy="7" r="4" />
      <path d="M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75" />
    </svg>
  )
}

function ReportIcon({ className = '' }) {
  const localize = useTranslation()

  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <rect x="4" y="3" width="16" height="18" rx="2" />
      <path d="M8 8h8M8 12h8M8 16h5" />
    </svg>
  )
}

export function Sidebar({
  device,
  view,
  onDeviceChange,
  onViewChange,
  reportPage = 'overview',
  onReportPageChange,
  channelStatus = 'checking',
  language = 'en',
  userEmail = null,
  userRole = null,
  showAdminNav = false,
}) {
  const localize = useTranslation(language)

  const account = useAccount()

  const zh = language === 'zh'
  const router = useRouter()
  const [reportsExpanded, setReportsExpanded] = useState(false)
  const isReport = view === 'report'
  const isAdmin = view === 'admin'
  const moduleRef = useActiveIndicator(`${device}-${view}`)
  const menuRef = useActiveIndicator(`${view}-${language}`)
  const currentDeviceLabel = device === 'motion' ? (zh ? '六轴运动传感器' : '6-Axis Motion Sensor') : (zh ? '睡眠毯' : 'Sleep Blanket')
  const reportSubpages =
    device === 'motion'
      ? [
          ['overview', zh ? '概览' : 'Overview'],
          ['daily', zh ? '每日活动' : 'Daily records'],
          ['trends', zh ? '30 天趋势' : '30-day trends'],
          ['safety', zh ? '安全事件' : 'Safety events'],
        ]
      : [
          ['overview', zh ? '概览' : 'Overview'],
          ['trends', zh ? '睡眠趋势' : 'Sleep trends'],
          ['records', zh ? '夜间记录' : 'Nightly records'],
        ]

  useEffect(() => {
    setReportsExpanded(isReport)
  }, [device, isReport])

  async function handleLogout() {
    const database = createClient()
    await database.auth.signOut()
    router.push('/login')
    router.refresh()
  }

  const handleReportsClick = () => {
    if (view !== 'report') {
      onViewChange('report')
      onReportPageChange?.('overview')
      setReportsExpanded(true)
      return
    }
    setReportsExpanded((expanded) => !expanded)
  }

  const selectReportPage = (page) => {
    onReportPageChange?.(page)
    setReportsExpanded(true)
  }

  const statusLabel =
    channelStatus === 'connected'
      ? (zh ? '已连接' : 'Connected')
      : channelStatus === 'error'
        ? (zh ? '不可用' : 'Unavailable')
        : (zh ? '检查中' : 'Checking')

  return (
    <aside className="navigation-shell" aria-label={localize(zh ? '设备和页面导航' : 'Device and page navigation')}>
      <div className="icon-rail">
        <div className="rail-brand" aria-label={localize("CareGuard")}>
          <div className="brand-mark">
            <ActivityIcon />
          </div>
          <span className="rail-brand-status" aria-hidden="true" />
        </div>

        <div className="rail-divider" aria-hidden="true" />
        <span className="sr-only">{localize(zh ? '设备模块' : 'Device modules')}</span>
        <nav ref={moduleRef} className="module-rail measured-nav" aria-label={localize(zh ? '设备模块' : 'Device modules')}>
          <span
            data-indicator
            className={`rail-active-slider${device === 'motion' && !isAdmin ? ' motion' : ''}`}
            hidden={isAdmin}
            aria-hidden="true"
          />
          <button
            type="button"
            className={`rail-button${device === 'blanket' && !isAdmin ? ' active' : ''}`}
            onClick={() => onDeviceChange('blanket')}
            aria-label={localize(zh ? '睡眠毯' : 'Sleep Blanket')}
            aria-current={device === 'blanket' && !isAdmin ? 'page' : undefined}
            title={localize(zh ? '睡眠毯' : 'Sleep Blanket')}
          >
            <BlanketIcon />
            <span className="rail-tooltip">{localize(zh ? '睡眠毯' : 'Sleep Blanket')}</span>
          </button>
          <button
            type="button"
            className={`rail-button${device === 'motion' && !isAdmin ? ' active' : ''}`}
            onClick={() => onDeviceChange('motion')}
            aria-label={localize(zh ? '六轴运动传感器' : '6-Axis Motion Sensor')}
            aria-current={device === 'motion' && !isAdmin ? 'page' : undefined}
            title={localize(zh ? '六轴运动传感器' : '6-Axis Motion Sensor')}
          >
            <ActivityIcon />
            <span className="rail-tooltip">{localize(zh ? '六轴运动传感器' : '6-Axis Motion Sensor')}</span>
          </button>
        </nav>

        <div className="rail-spacer" />
        {localize(showAdminNav ? (
          <button
            type="button"
            className={`rail-button rail-button-admin${isAdmin ? ' active' : ''}`}
            onClick={() => onViewChange('admin')}
            aria-label={localize(zh ? '成员管理' : 'Members')}
            aria-current={isAdmin ? 'page' : undefined}
            title={localize(zh ? '成员管理' : 'Members')}
          >
            <UsersIcon />
            <span className="rail-tooltip">{localize(zh ? '成员管理' : 'Members')}</span>
          </button>
        ) : null)}
        <div className={`rail-service-dot${channelStatus === 'error' ? ' error' : ''}`} title={localize(`${zh ? '监测服务' : 'Monitoring service'}: ${statusLabel}`)} aria-label={localize(`${zh ? '监测服务' : 'Monitoring service'}: ${statusLabel}`)} />
      </div>

      <section className="secondary-sidebar">
        <header className="secondary-header">
          <span className="secondary-kicker">{localize(zh ? '当前模块' : 'Active module')}</span>
          <div className="secondary-title-row">
            <h1>{localize(currentDeviceLabel)}</h1>
            <span className="secondary-title-mark" aria-hidden="true">
              {localize(device === 'motion' ? <ActivityIcon /> : <BlanketIcon />)}
            </span>
          </div>
          <div className={`secondary-status${channelStatus === 'error' ? ' offline' : ''}`}>
            <span className={`pulse-dot${channelStatus === 'error' ? ' error' : ''}`} />
            <span>{localize(statusLabel)}</span>
          </div>
        </header>

        <div className="secondary-content">
          <span className="sidebar-group-label">{localize(zh ? '功能' : 'Workspace')}</span>
          <nav ref={menuRef} className="primary-nav measured-nav" aria-label={localize(`${currentDeviceLabel} ${zh ? '功能' : 'workspace'}`)}>
            <span
              data-indicator
              className={`nav-active-slider${view === 'report' ? ' report' : ''}`}
              hidden={isAdmin}
              aria-hidden="true"
            />
            <button
              type="button"
              className={`nav-item${view === 'realtime' ? ' active' : ''}`}
              onClick={() => onViewChange('realtime')}
              aria-current={view === 'realtime' ? 'page' : undefined}
            >
              <span className="nav-icon"><ActivityIcon /></span>
              <span className="nav-item-copy">
                <span className="nav-item-label">{localize(zh ? '实时监测' : 'Real-time monitoring')}</span>
                <span className="nav-item-description">{localize(zh ? '查看当前传感器状态' : 'Live sensor status')}</span>
              </span>
            </button>
            <button
              type="button"
              className={`nav-item${view === 'report' ? ' active' : ''}`}
              onClick={handleReportsClick}
              aria-current={view === 'report' ? 'page' : undefined}
              aria-expanded={isReport ? reportsExpanded : false}
            >
              <span className="nav-icon"><ReportIcon /></span>
              <span className="nav-item-copy">
                <span className="nav-item-label">{localize(zh ? '报告' : 'Reports')}</span>
                <span className="nav-item-description">{localize(zh ? '趋势、记录和事件' : 'Trends, records and events')}</span>
              </span>
              <span className={`nav-chevron${isReport && reportsExpanded ? ' expanded' : ''}`} aria-hidden="true" />
            </button>
          </nav>

          {localize(isReport && reportsExpanded ? (
            <nav
              className="report-subnav"
              aria-label={
                localize(device === 'motion'
                  ? zh
                    ? 'IMU 报告子页面'
                    : 'IMU report subpages'
                  : zh
                    ? '睡眠毯报告子页面'
                    : 'Sleep blanket report subpages')
              }
            >
              {localize(reportSubpages.map(([page, label]) => (
                <button
                  key={page}
                  type="button"
                  className={reportPage === page ? 'active' : ''}
                  onClick={() => selectReportPage(page)}
                  aria-current={reportPage === page ? 'page' : undefined}
                >
                  {localize(label)}
                </button>
              )))}
            </nav>
          ) : null)}
        </div>

        {localize(device === 'motion' ? (
          <div className="sidebar-resident">
            <span className="sidebar-resident-label">{localize(zh ? '当前居民' : 'Current resident')}</span>
            <strong>{account?.displayName || (zh ? '住户' : 'Resident')}</strong>
            <small>{localize(zh ? '胸部 IMU · 合成数据' : 'Chest IMU · Synthetic data')}</small>
          </div>
        ) : null)}

        <div className="sidebar-footer">
          {localize(userEmail ? (
            <div className="sidebar-user">
              <span className="chan-label">{localize(zh ? '已登录' : 'Signed in')}</span>
              <div className="sidebar-user-email">{userEmail}</div>
              {localize(userRole ? <div className="sidebar-user-role">{localize(userRole)}</div> : null)}
              <button type="button" className="btn sidebar-logout" onClick={handleLogout}>
                {localize(zh ? '退出登录' : 'Log out')}
              </button>
            </div>
          ) : null)}
          <span className="chan-label">{localize(zh ? '监测服务' : 'Monitoring service')}</span>
          <div className={`chan-status${channelStatus === 'error' ? ' offline' : ''}`}>
            <span className={`pulse-dot${channelStatus === 'error' ? ' error' : ''}`} />
            {localize(channelStatus === 'connected' && (zh ? '数据服务已连接' : 'Data service connected'))}
            {localize(channelStatus === 'checking' && (zh ? '正在检查数据服务...' : 'Data service checking...'))}
            {localize(channelStatus === 'error' && (zh ? '数据服务不可用' : 'Data service unavailable'))}
          </div>
        </div>
      </section>
    </aside>
  )
}
