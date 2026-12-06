'use client'


import { useTranslation, LocaleContext } from './LocaleContext'
import { useCallback, useEffect, useState } from 'react'
import { usePathname, useRouter } from 'next/navigation'
import { AccountContext } from './AccountContext'
import { Sidebar } from '@/components/Sidebar'
import { BlanketRealtime } from '@/components/BlanketRealtime'
import { BlanketReport } from '@/components/BlanketReport'
import { MotionRealtime } from '@/components/MotionRealtime'
import { MotionReport } from '@/components/MotionReport'
import {
  buildMotionLiveSnapshotFromRows,
  loadImuVitalsLive,
} from '@/data/motionData'
import {
  buildVitalsFromLiveSamples,
  loadSleepVitalsLive,
} from '@/data/sleepData'

const SLEEP_LIVE_POLL_MS = 2_000
const IMU_LIVE_POLL_MS = 2_000

function routeToState(pathname) {
  if (pathname.startsWith('/admin')) {
    return { device: 'blanket', view: 'admin' }
  }
  if (pathname.startsWith('/motion/report')) {
    return { device: 'motion', view: 'report' }
  }
  if (pathname.startsWith('/motion')) {
    return { device: 'motion', view: 'realtime' }
  }
  if (pathname.startsWith('/report')) {
    return { device: 'blanket', view: 'report' }
  }
  return { device: 'blanket', view: 'realtime' }
}

export function DashboardShell({
  children,
  identity,
  userEmail = null,
  userRole = null,
  showAdminNav = false,
}) {
  const localize = useTranslation()

  const pathname = usePathname()
  const router = useRouter()
  const { device, view } = routeToState(pathname)
  const [language, setLanguage] = useState('en')
  useEffect(() => { document.documentElement.lang = language === 'zh' ? 'zh-CN' : 'en' }, [language])
  const [channelStatus, setChannelStatus] = useState('checking')
  const [vitals, setVitals] = useState(null)
  const [sleepLoadError, setSleepLoadError] = useState(null)
  const [blanketReportPage, setBlanketReportPage] = useState('overview')
  const [motionReportPage, setMotionReportPage] = useState('overview')
  const [motion, setMotion] = useState(null)
  const [motionStatus, setMotionStatus] = useState('loading')
  const [motionLoadError, setMotionLoadError] = useState(null)

  useEffect(() => {
    let cancelled = false

    async function checkDatabase() {
      const response = await fetch('/api/health', { cache: 'no-store' })
      const error = response.ok ? null : new Error('Database unavailable')
      if (cancelled) return
      const reachable = !error
      setChannelStatus(reachable ? 'connected' : 'error')
    }

    checkDatabase().catch(() => { if (!cancelled) setChannelStatus('error') })
    return () => {
      cancelled = true
    }
  }, [])

  const loadSleepData = useCallback(async () => {
    try {
      const samples = await loadSleepVitalsLive({ deviceId: identity?.deviceId })
      const nextVitals = buildVitalsFromLiveSamples(samples)
      setVitals(nextVitals)
      setSleepLoadError(null)
    } catch (error) {
      const message = error?.message || 'Failed to load live sleep data'
      console.error('Failed to load sleep vitals live:', message)
      setVitals(null)
      setSleepLoadError(message)
    }
  }, [identity])

  useEffect(() => {
    if (device !== 'blanket' || view !== 'realtime') return undefined
    loadSleepData()
    const id = setInterval(loadSleepData, SLEEP_LIVE_POLL_MS)
    return () => clearInterval(id)
  }, [device, view, loadSleepData])

  const loadMotionData = useCallback(async () => {
    try {
      setMotionStatus((prev) => (prev === 'connected' ? prev : 'loading'))
      const rows = await loadImuVitalsLive({ subjectId: identity?.subjectId })
      const snapshot = buildMotionLiveSnapshotFromRows(rows)
      setMotion(snapshot ? { ...snapshot, fetchedAt: new Date().toISOString() } : null)
      setMotionLoadError(null)
      setMotionStatus(snapshot ? 'connected' : 'empty')
    } catch (error) {
      const message = error?.message || 'Failed to load live IMU data'
      console.error('Failed to load IMU vitals live:', message)
      setMotion(null)
      setMotionLoadError(message)
      setMotionStatus('error')
    }
  }, [identity])

  useEffect(() => {
    if (device !== 'motion' || view !== 'realtime') return undefined
    loadMotionData()
    const id = setInterval(loadMotionData, IMU_LIVE_POLL_MS)
    return () => clearInterval(id)
  }, [device, view, loadMotionData])

  const onDeviceChange = (nextDevice) => {
    if (nextDevice === 'motion') setMotionReportPage('overview')
    if (nextDevice === 'blanket') setBlanketReportPage('overview')
    if (nextDevice === 'blanket') {
      router.push(view === 'report' ? '/report' : '/')
    } else {
      router.push(view === 'report' ? '/motion/report' : '/motion')
    }
  }

  const onViewChange = (nextView) => {
    if (nextView === 'admin') {
      router.push('/admin/members')
      return
    }
    if (nextView === 'report') {
      if (device === 'motion') setMotionReportPage('overview')
      else setBlanketReportPage('overview')
    }
    if (device === 'motion') {
      router.push(nextView === 'report' ? '/motion/report' : '/motion')
    } else {
      router.push(nextView === 'report' ? '/report' : '/')
    }
  }

  return (
    <LocaleContext.Provider value={language}><AccountContext.Provider value={identity}><div className="app">
      <Sidebar
        device={device === 'admin' ? 'blanket' : device}
        view={view}
        onDeviceChange={onDeviceChange}
        onViewChange={onViewChange}
        reportPage={device === 'motion' ? motionReportPage : blanketReportPage}
        onReportPageChange={device === 'motion' ? setMotionReportPage : setBlanketReportPage}
        channelStatus={channelStatus}
        language={language}
        userEmail={userEmail}
        userRole={userRole}
        showAdminNav={showAdminNav}
      />
      <main className="main">
        <p role="note" className="demo-data-notice">{localize(language === 'zh' ? '模拟老年人数据 · 仅供演示，非真实测量或诊断 · 当前仅显示本账号数据' : 'Synthetic older-adult data · Demonstration only, not measurements or diagnosis · Your account data only')}</p>
        {localize(view === 'admin' ? (
          children
        ) : (
          <>
            {localize(device === 'blanket' && view === 'realtime' ? (
              <BlanketRealtime
                vitals={vitals}
                loadError={sleepLoadError}
                onRefresh={loadSleepData}
                language={language}
                onLanguageChange={setLanguage}
              />
            ) : null)}
            {localize(device === 'blanket' && view === 'report' ? (
              <BlanketReport
                activePage={blanketReportPage}
                language={language}
                onLanguageChange={setLanguage}
              />
            ) : null)}
            {localize(device === 'motion' && view === 'realtime' ? (
              <MotionRealtime
                motion={motion}
                status={motionStatus}
                loadError={motionLoadError}
                onRefresh={loadMotionData}
                language={language}
                onLanguageChange={setLanguage}
              />
            ) : null)}
            {localize(device === 'motion' && view === 'report' ? (
              <MotionReport
                activePage={motionReportPage}
                language={language}
                onLanguageChange={setLanguage}
              />
            ) : null)}
          </>
        ))}
      </main>
    </div></AccountContext.Provider></LocaleContext.Provider>
  )
}
