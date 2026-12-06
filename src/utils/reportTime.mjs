// Report days use Beijing time; persisted timestamps remain UTC instants.
export const REPORT_TIME_ZONE = 'Asia/Shanghai'
export const REPORT_OFFSET_MS = 8 * 60 * 60 * 1000
export function reportDateKey(value = new Date()) {
 return new Date(new Date(value).getTime() + REPORT_OFFSET_MS).toISOString().slice(0,10)
}
export function reportMinuteOfDay(value) {
 const local = new Date(new Date(value).getTime() + REPORT_OFFSET_MS)
 return local.getUTCHours() * 60 + local.getUTCMinutes()
}
export function reportMonthBounds(monthKey) {
 const [year,month] = monthKey.split('-').map(Number)
 return {startDate:new Date(Date.UTC(year,month-1,1)-REPORT_OFFSET_MS).toISOString(),endDate:new Date(Date.UTC(year,month,1)-REPORT_OFFSET_MS).toISOString()}
}
export function formatReportClock(value) {
 if(value===null||value===undefined||value==='')return '—'
 const date=new Date(new Date(value).getTime()+REPORT_OFFSET_MS)
 if(Number.isNaN(date.getTime()))return '—'
 return [date.getUTCHours(),date.getUTCMinutes(),date.getUTCSeconds()].map(n=>String(n).padStart(2,'0')).join(':')
}
export function formatReportDateTime(value) {
 if(formatReportClock(value)==='—')return '—'
 return `${reportDateKey(value)} ${formatReportClock(value)}`
}
export function isHistoricalSample(value, now=new Date(), thresholdMs=5*60000) {
 const stamp=new Date(value).getTime(),current=new Date(now).getTime()
 return !Number.isFinite(stamp)||current-stamp>thresholdMs
}
