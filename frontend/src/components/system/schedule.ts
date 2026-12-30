// Schedules as the System > Tasks page shows and edits them. Saved values stay
// what they were: a cron expression, or a number of hours.

export interface Task {
  id: string
  kind: string
  task: string
  detail: string | null
  library: { id: string; name: string } | null
  enabled: boolean
  schedule: { type: 'cron' | 'hours' | 'fixed' | 'none'; cron: string | null; hours: number | null; text: string | null }
  editable: boolean
  last_run: string | null
  took_seconds: number | null
  result: { text: string; level: 'ok' | 'warning' | 'error' } | null
  next_run: string | null
  running: boolean
  progress: { done: number; total: number } | null
  can_run: boolean
  sends: boolean
  link: string | null
  data: Record<string, any>
}

export type CronMode = 'hours' | 'daily' | 'weekly' | 'cron'
export interface CronForm { mode: CronMode; every: number; minute: number; time: string; day: number; cron: string }

export const DAYS = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday']

const two = (n: number) => String(n).padStart(2, '0')
const isNum = (s: string) => /^\d+$/.test(s)

export function parseCron(cron: string): CronForm {
  const form: CronForm = { mode: 'cron', every: 6, minute: 0, time: '03:00', day: 0, cron }
  const parts = cron.trim().split(/\s+/)
  if (parts.length !== 5) return form
  const [min, hour, dom, mon, dow] = parts as [string, string, string, string, string]
  if (!isNum(min) || dom !== '*' || mon !== '*') return form
  form.minute = Number(min)
  const step = /^\*\/(\d+)$/.exec(hour)
  if (dow === '*' && (hour === '*' || step)) return { ...form, mode: 'hours', every: step ? Number(step[1]) : 1 }
  if (!isNum(hour)) return form
  form.time = `${two(Number(hour))}:${two(Number(min))}`
  if (dow === '*') return { ...form, mode: 'daily' }
  if (/^[0-6]$/.test(dow)) return { ...form, mode: 'weekly', day: Number(dow) }
  return form
}

export function buildCron(f: CronForm): string {
  if (f.mode === 'cron') return f.cron.trim()
  if (f.mode === 'hours') return `${f.minute} ${f.every === 1 ? '*' : `*/${f.every}`} * * *`
  const [h, m] = f.time.split(':').map(Number)
  return `${m || 0} ${h || 0} * * ${f.mode === 'weekly' ? f.day : '*'}`
}

export function describeCron(cron: string): string {
  const f = parseCron(cron)
  if (f.mode === 'hours') return f.every === 1 ? 'Every hour' : `Every ${f.every} hours`
  if (f.mode === 'daily') return `Daily at ${f.time}`
  if (f.mode === 'weekly') return `${DAYS[f.day]}s at ${f.time}`
  return `Cron ${cron}`
}

export function describeSchedule(t: Task): string {
  const s = t.schedule
  if (s.type === 'fixed') return !t.enabled && t.kind === 'boxsets' ? 'Off' : s.text || ''
  if (!t.enabled) return 'Off'
  if (s.type === 'hours') return s.hours === 1 ? 'Every hour' : `Every ${s.hours} hours`
  return s.cron ? describeCron(s.cron) : ''
}

export function formatWhen(iso: string | null): string {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  const time = d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
  const days = Math.round((new Date(d).setHours(0, 0, 0, 0) - new Date().setHours(0, 0, 0, 0)) / 86400000)
  if (days === 0) return time
  if (days === 1) return `Tomorrow ${time}`
  if (days === -1) return `Yesterday ${time}`
  return `${d.toLocaleDateString([], { day: 'numeric', month: 'short' })} ${time}`
}

export function formatTook(seconds: number | null): string {
  if (seconds === null) return ''
  return seconds < 60 ? `${seconds} s` : `${Math.floor(seconds / 60)} min ${seconds % 60} s`
}

export function formatBytes(n: number): string {
  if (n < 1024) return `${n} B`
  if (n < 1048576) return `${(n / 1024).toFixed(1)} KB`
  if (n < 1073741824) return `${(n / 1048576).toFixed(1)} MB`
  return `${(n / 1073741824).toFixed(2)} GB`
}
