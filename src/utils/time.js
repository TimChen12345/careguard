import {formatReportClock,formatReportDateTime} from './reportTime.mjs'
export function pad(n) { return String(n).padStart(2,'0') }
export function fmt(dt) { return formatReportDateTime(dt).replaceAll('-','/') }
export function fmtClock(dt) { return formatReportClock(dt) }
