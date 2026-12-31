<script setup lang="ts">
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import { computed, onMounted, ref, onUnmounted } from 'vue'
import { getApiBase } from '@/services/apiBase'
import { splitCategory } from '@/services/logCategories'
import { confirmDialog } from '@/composables/useConfirm'
import PageHeader from '@/components/ui/PageHeader.vue'

type LogLevel = 'all' | 'problems' | 'debug' | 'info' | 'warning' | 'error'

const apiBase = getApiBase()
const loading = ref(false)
const error = ref<string | null>(null)
const text = ref('')
const logLevel = ref<LogLevel>('all')
const categoryFilter = ref<string>('all')
const searchQuery = ref('')
const autoRefresh = ref(false)
const logSettings = ref({
  level: 'INFO',
  maxSize: 20,
  maxBackups: 7
})
const isCurrentView = computed(() => !selectedDate.value)
let refreshInterval: ReturnType<typeof setInterval> | null = null

type LogFile = {
  name: string
  size: number
  mtime: number
  current: boolean
}

const logFiles = ref<LogFile[]>([])
const selectedDate = ref<string | null>(null) // YYYYMMDD or null for current

const fetchLogFiles = async () => {
  try {
    const res = await fetch(`${apiBase}/api/log-files`)
    if (!res.ok) throw new Error(`API error ${res.status}`)
    const data = await res.json()
    logFiles.value = data.files || []
    // Ensure selected date is valid
    const hasSelected = selectedDate.value
      ? logFiles.value.some(f => !f.current && f.name.includes(selectedDate.value as string))
      : logFiles.value.some(f => f.current)
    if (!hasSelected) {
      selectedDate.value = null
    }
  } catch (err) {
    console.error('Failed to load log files:', err)
  }
}

// Problems: every warning/error in the whole log file, grouped by kind (backend/log_problems.py).
type ProblemGroup = { key: string; title: string; help: string; level: 'error' | 'warning'; count: number; first: string; last: string; samples: string[] }
const problems = ref<ProblemGroup[]>([])
const problemsTotal = ref(0)
// v2.2.0-beta.15: closed by default (the log is right below); the choice is kept in this browser.
const PROBLEMS_OPEN_KEY = 'simposter-logs-problems-open'
const problemsOpen = ref((() => { try { return localStorage.getItem(PROBLEMS_OPEN_KEY) === '1' } catch { return false } })())
const toggleProblems = () => {
  problemsOpen.value = !problemsOpen.value
  try { localStorage.setItem(PROBLEMS_OPEN_KEY, problemsOpen.value ? '1' : '0') } catch { /* private mode */ }
}
const openProblem = ref<string | null>(null)
const fetchProblems = async (date?: string | null) => {
  try {
    const res = await fetch(`${apiBase}/api/logs/problems${date ? `?date=${date}` : ''}`)
    if (!res.ok) { problems.value = []; problemsTotal.value = 0; return }
    const data = await res.json()
    problems.value = data.groups || []
    problemsTotal.value = data.total || 0
  } catch {
    problems.value = []
    problemsTotal.value = 0
  }
}
const problemTime = (t: string) => t.slice(11, 16)

const fetchLogs = async (date?: string | null) => {
  fetchProblems(date)
  loading.value = true
  error.value = null
  try {
    const params = date ? `?date=${date}` : ''
    const res = await fetch(`${apiBase}/api/logs${params}`)
    if (!res.ok) throw new Error(`API error ${res.status}`)
    const data = await res.json()
    text.value = data.text || ''
    // If current view is empty but API returned lines count, try refetching latest file list
    if (!text.value && (data.lines || 0) === 0) {
      await fetchLogFiles()
    }
  } catch (err: unknown) {
    error.value = err instanceof Error ? err.message : 'Failed to load logs'
  } finally {
    loading.value = false
  }
}

const parsedLogs = computed(() => {
  if (!text.value) return []

  // Lines without a time belong to the entry above (an error's trace).
  const lines: string[] = []
  for (const line of text.value.split('\n')) {
    if (!line.trim()) continue
    if (lines.length && !/^\d{4}-\d\d-\d\d \d\d:\d\d/.test(line)) lines[lines.length - 1] += `\n${line}`
    else lines.push(line)
  }
  return lines.map((line, index) => {
    // Try to parse timestamp, level, category, and message
    let level: LogLevel = 'info'
    let timestamp = ''
    let category = ''
    let message = line

    // Match pattern: YYYY-MM-DD HH:MM:SS,mmm [API] [LEVEL] message or YYYY-MM-DD HH:MM:SS,mmm [LEVEL] [CATEGORY] message
    const timestampMatch = line.match(/^(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2}(?:,\d{3})?)/)
    if (timestampMatch && timestampMatch[1]) {
      timestamp = timestampMatch[1]
      message = line.substring(timestampMatch[0].length).trim()
    }

    // Match [API] [LEVEL] pattern (API logs)
    const apiLevelMatch = message.match(/^\[API\]\s*\[(\w+)\]/)
    if (apiLevelMatch && apiLevelMatch[1]) {
      category = 'API'
      const detectedLevel = apiLevelMatch[1].toLowerCase()
      if (detectedLevel === 'error' || detectedLevel === 'err') level = 'error'
      else if (detectedLevel === 'warn' || detectedLevel === 'warning') level = 'warning'
      else if (detectedLevel === 'debug') level = 'debug'
      else if (detectedLevel === 'info') level = 'info'
      message = message.substring(apiLevelMatch[0].length).trim()
    } else {
      // Match old format [API LEVEL] for backwards compatibility
      const oldApiMatch = message.match(/^\[API\s+(\w+)\]/)
      if (oldApiMatch && oldApiMatch[1]) {
        category = 'API'
        const detectedLevel = oldApiMatch[1].toLowerCase()
        if (detectedLevel === 'error' || detectedLevel === 'err') level = 'error'
        else if (detectedLevel === 'warn' || detectedLevel === 'warning') level = 'warning'
        else if (detectedLevel === 'debug') level = 'debug'
        else if (detectedLevel === 'info') level = 'info'
        message = message.substring(oldApiMatch[0].length).trim()
      } else {
        // Match [LEVEL] [CATEGORY] pattern (normal logs)
        const levelMatch = message.match(/^\[(\w+)\]/)
        if (levelMatch && levelMatch[1]) {
          const detectedLevel = levelMatch[1].toLowerCase()
          if (detectedLevel === 'error' || detectedLevel === 'err') level = 'error'
          else if (detectedLevel === 'warn' || detectedLevel === 'warning') level = 'warning'
          else if (detectedLevel === 'debug') level = 'debug'
          else if (detectedLevel === 'info') level = 'info'

          message = message.substring(levelMatch[0].length).trim()

          // Category from the tag (e.g. [PLEX], [SILO_CLIENT:silo-1], [LIVE KOMETA]); v2.2.0-beta.32
          // gives every service one name, also for log files written by older versions.
          const split = splitCategory(message)
          if (split) {
            category = split.category
            message = split.rest.trim()
          }
        } else {
          // Fallback: detect by keywords
          const lowerLine = line.toLowerCase()
          if (lowerLine.includes('error') || lowerLine.includes('exception') || lowerLine.includes('failed')) {
            level = 'error'
          } else if (lowerLine.includes('warn')) {
            level = 'warning'
          } else if (lowerLine.includes('debug')) {
            level = 'debug'
          }
        }
      }
    }

    return { index, line, level, timestamp, category, message }
  })
})

const uniqueCategories = computed(() => {
  const cats = new Set<string>()
  parsedLogs.value.forEach(log => {
    if (log.category) cats.add(log.category)
  })
  return Array.from(cats).sort()
})

const filteredLogs = computed(() => {
  let logs = logLevel.value === 'all'
    ? parsedLogs.value
    : logLevel.value === 'problems'
      ? parsedLogs.value.filter(log => log.level === 'warning' || log.level === 'error')
      : parsedLogs.value.filter(log => log.level === logLevel.value)

  // Apply category filter
  if (categoryFilter.value !== 'all') {
    logs = logs.filter(log => log.category === categoryFilter.value)
  }

  // Apply search filter
  if (searchQuery.value.trim()) {
    const query = searchQuery.value.toLowerCase()
    logs = logs.filter(log => log.message.toLowerCase().includes(query) || log.line.toLowerCase().includes(query))
  }

  return logs.slice().reverse()
})

const toggleAutoRefresh = () => {
  if (!isCurrentView.value) {
    autoRefresh.value = false
    return
  }
  autoRefresh.value = !autoRefresh.value

  if (autoRefresh.value) {
    refreshInterval = setInterval(() => {
      fetchLogs(selectedDate.value)
    }, 5000)
  } else if (refreshInterval) {
    clearInterval(refreshInterval)
    refreshInterval = null
  }
}

const fetchLogConfig = async () => {
  try {
    const res = await fetch(`${apiBase}/api/log-config`)
    if (!res.ok) throw new Error(`API error ${res.status}`)
    const data = await res.json()
    logSettings.value = {
      level: data.level || 'INFO',
      maxSize: data.maxSize || 20,
      maxBackups: data.maxBackups || 7
    }
  } catch (err) {
    console.error('Failed to load log config:', err)
  }
}

const saveLogSettings = async () => {
  try {
    const res = await fetch(`${apiBase}/api/log-config`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(logSettings.value)
    })
    if (!res.ok) throw new Error(`API error ${res.status}`)
  } catch (err) {
    console.error('Failed to save log config:', err)
  }
}

onMounted(() => {
  fetchLogFiles().then(() => fetchLogs(selectedDate.value))
  fetchLogConfig()
})
onUnmounted(() => {
  if (refreshInterval) {
    clearInterval(refreshInterval)
  }
  if (packageTimer) clearTimeout(packageTimer)
})

const selectLog = (file: LogFile) => {
  selectedDate.value = file.current ? null : file.name.match(/(\d{8})/)?.[1] || null
  if (!file.current && refreshInterval) {
    clearInterval(refreshInterval)
    refreshInterval = null
    autoRefresh.value = false
  }
  fetchLogs(selectedDate.value)
}

// v2.2.0-beta.17: Download logs. Plain links, so they work on a phone too;
// the backend hides keys, tokens and passwords in the downloaded copy.
const downloadMenu = ref<HTMLDetailsElement | null>(null)
const downloadDayUrl = computed(() =>
  `${apiBase}/api/logs/download${selectedDate.value ? `?date=${selectedDate.value}` : ''}`)
const downloadAllUrl = `${apiBase}/api/logs/download?all=true`
const downloadDayLabel = computed(() => {
  const d = selectedDate.value
  return d ? `This day (${d.slice(0, 4)}-${d.slice(4, 6)}-${d.slice(6, 8)})` : 'Today'
})
// v2.2.0-beta.32: Debug package. A cleaned copy of the database and the newest
// logs in one .zip, made in the background (backend/debug_package.py).
type PackageState = { state: 'idle' | 'working' | 'ready' | 'failed'; step?: string; size?: number; error?: string; filename?: string }
const pkg = ref<PackageState>({ state: 'idle' })
const packageMenu = ref<HTMLDetailsElement | null>(null)
let packageTimer: ReturnType<typeof setTimeout> | null = null
const packageDownloadUrl = `${apiBase}/api/logs/debug-package/download`
const packageSize = computed(() => pkg.value.size ? `${(pkg.value.size / 1048576).toFixed(1)} MB` : '')
const pollPackage = async () => {
  try {
    const res = await fetch(`${apiBase}/api/logs/debug-package`)
    if (res.ok) pkg.value = await res.json()
  } catch { /* try again on the next tick */ }
  if (pkg.value.state === 'working') packageTimer = setTimeout(pollPackage, 1500)
}
const makePackage = async () => {
  try {
    const res = await fetch(`${apiBase}/api/logs/debug-package`, { method: 'POST' })
    if (!res.ok) throw new Error(`API error ${res.status}`)
    pkg.value = await res.json()
  } catch (err) {
    pkg.value = { state: 'failed', error: err instanceof Error ? err.message : String(err) }
    return
  }
  if (packageTimer) clearTimeout(packageTimer)
  pollPackage()
}
const openPackageMenu = () => { if (pkg.value.state === 'idle') pollPackage() }

const closeDownloadMenu = () => {
  if (downloadMenu.value) downloadMenu.value.open = false
}

const clearLogs = async () => {
  if (!(await confirmDialog({
    title: 'Clear all log files?',
    message: 'All backend log files are cleared.',
    confirmLabel: 'Clear',
    danger: true,
  }))) return
  try {
    const res = await fetch(`${apiBase}/api/logs/clear`, { method: 'POST' })
    if (!res.ok) throw new Error(`API error ${res.status}`)
    await fetchLogFiles()
    await fetchLogs(selectedDate.value)
  } catch (err) {
    error.value = err instanceof Error ? err.message : 'Failed to clear logs'
    setTimeout(() => (error.value = null), 3000)
  }
}
</script>

<template>
  <div class="view">
    <PageHeader title="Logs" subtitle="What Simposter did, day by day." flush />

    <!-- v1.9.110: the log file settings fold away below the logs. -->
    <details class="config-panel glass">
      <summary><h3>Log file settings</h3><span class="config-subtitle">Level, size and how many old files to keep. Doesn't change what's shown above.</span></summary>
      <div class="settings-grid">
        <div class="setting-item">
          <label for="log-level">Log Level</label>
          <select id="log-level" v-model="logSettings.level" class="setting-input">
            <option value="DEBUG">DEBUG</option>
            <option value="INFO">INFO</option>
            <option value="WARNING">WARNING</option>
            <option value="ERROR">ERROR</option>
          </select>
        </div>
        <div class="setting-item">
          <label for="max-size">Max Size (MB)</label>
          <input id="max-size" v-model.number="logSettings.maxSize" type="number" min="1" max="1000" class="setting-input" />
        </div>
        <div class="setting-item">
          <label for="max-backups">Max Backups</label>
          <input id="max-backups" v-model.number="logSettings.maxBackups" type="number" min="1" max="30" class="setting-input" />
        </div>
      </div>
      <div class="settings-actions">
        <button class="btn-save" @click="saveLogSettings">Save Settings</button>
      </div>
    </details>

    <div class="logs-panel glass">
      <div class="toolbar">
        <div class="log-tabs">
          <button
            v-for="file in logFiles"
            :key="file.name"
            :class="['log-tab', { active: file.current ? !selectedDate : selectedDate && file.name.includes(selectedDate) }]"
            @click="selectLog(file)"
          >
            {{ file.current ? 'Today' : file.name.replace(/\D/g, '') }}
          </button>
        </div>
        <div class="filters">
          <input v-model="searchQuery" aria-label="Search logs" type="text" placeholder="Search logs" class="log-search" />
          <select v-model="categoryFilter" class="log-filter" aria-label="Category">
            <option value="all">All categories</option>
            <option v-for="cat in uniqueCategories" :key="cat" :value="cat">{{ cat }}</option>
          </select>
          <select v-model="logLevel" class="log-filter" aria-label="Level">
            <option value="all">All levels</option>
            <option value="problems">Warnings and errors</option>
            <option value="debug">Debug</option>
            <option value="info">Info</option>
            <option value="warning">Warning</option>
            <option value="error">Error</option>
          </select>
        </div>
        <div class="tools">
          <button :class="['auto-refresh-btn', { active: autoRefresh }]" @click="toggleAutoRefresh">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <polyline points="23 4 23 10 17 10" />
              <polyline points="1 20 1 14 7 14" />
              <path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15" />
            </svg>
            Auto
          </button>
          <button class="ghost" @click="fetchLogs(selectedDate)">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <polyline points="23 4 23 10 17 10" />
              <polyline points="1 20 1 14 7 14" />
              <path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15" />
            </svg>
            Refresh
          </button>
          <details ref="downloadMenu" class="download-menu">
            <summary class="ghost" aria-label="Download logs">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
                <polyline points="7 10 12 15 17 10" />
                <line x1="12" y1="15" x2="12" y2="3" />
              </svg>
              Download
            </summary>
            <div class="download-pop">
              <a :href="downloadDayUrl" download @click="closeDownloadMenu">{{ downloadDayLabel }} <span>.log</span></a>
              <a :href="downloadAllUrl" download @click="closeDownloadMenu">All days <span>.zip</span></a>
              <p class="download-note">Keys, tokens and passwords are hidden in the download, so it's safe to send.</p>
            </div>
          </details>
          <details ref="packageMenu" class="download-menu" @toggle="openPackageMenu">
            <summary class="ghost" aria-label="Debug package">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M21 8l-9-5-9 5v8l9 5 9-5z" />
                <polyline points="3 8 12 13 21 8" />
                <line x1="12" y1="13" x2="12" y2="21" />
              </svg>
              Debug package
            </summary>
            <div class="download-pop package-pop">
              <p class="download-note package-lead">One .zip to send when you ask for help: a cleaned copy of the database, the last two days of logs and the size of each cache folder.</p>
              <p class="download-note">Taken out: API keys, tokens, passwords, server addresses, IP addresses, e-mail addresses, usernames and the folders of your files. Titles, designs and overlays stay.</p>
              <button v-if="pkg.state !== 'working'" class="primary package-make" @click="makePackage">
                {{ pkg.state === 'ready' ? 'Make it again' : 'Make debug package' }}
              </button>
              <p v-if="pkg.state === 'working'" class="download-note package-step">{{ pkg.step || 'Working' }}…</p>
              <a v-if="pkg.state === 'ready'" :href="packageDownloadUrl" download>Download {{ pkg.filename || 'debug package' }} <span>{{ packageSize }}</span></a>
              <p v-if="pkg.state === 'failed'" class="download-note package-error">Couldn't make it: {{ pkg.error }}</p>
            </div>
          </details>
          <button class="ghost danger" @click="clearLogs">
            Clear logs
          </button>
        </div>
      </div>

      <!-- Problems in this log: warnings and errors grouped by kind -->
      <div v-if="!error" class="problems" :class="{ clean: !problems.length }">
        <button type="button" class="problems-head" @click="toggleProblems">
          <span class="problems-caret" :class="{ open: problemsOpen }">▸</span>
          <strong>Problems</strong>
          <span v-if="problems.length" class="problems-count">{{ problemsTotal }} in {{ problems.length }} kind{{ problems.length === 1 ? '' : 's' }}</span>
          <span v-else class="problems-ok">No warnings or errors in this log</span>
        </button>
        <div v-if="problemsOpen && problems.length" class="problems-list">
          <div v-for="p in problems" :key="p.key" class="problem" :class="p.level">
            <button type="button" class="problem-row" @click="openProblem = openProblem === p.key ? null : p.key">
              <span class="problem-level">{{ p.level === 'error' ? 'ERROR' : 'WARN' }}</span>
              <span class="problem-title">{{ p.title }}</span>
              <span class="problem-count">{{ p.count }}×</span>
              <span class="problem-when">last {{ problemTime(p.last) }}</span>
            </button>
            <div v-if="openProblem === p.key" class="problem-detail">
              <p v-if="p.help" class="problem-help">{{ p.help }}</p>
              <div class="problem-samples">
                <div v-for="(line, i) in p.samples" :key="i">{{ line }}</div>
              </div>
              <small v-if="p.count > p.samples.length">Showing the last {{ p.samples.length }} of {{ p.count }}.</small>
            </div>
          </div>
        </div>
      </div>

      <div v-if="error" class="callout error">
        {{ error }}
      </div>
      <LoadingBlock v-else-if="loading" label="Loading logs" :count="8" />
      <div v-else class="log-container">
        <div v-if="!filteredLogs.length" class="empty-state">
          <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
            <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
            <polyline points="14 2 14 8 20 8" />
            <line x1="16" y1="13" x2="8" y2="13" />
            <line x1="16" y1="17" x2="8" y2="17" />
            <polyline points="10 9 9 9 8 9" />
          </svg>
          <p>No log entries yet.</p>
        </div>
        <div v-else class="log-output">
          <div v-for="log in filteredLogs" :key="log.index" :class="['log-line', log.level]">
            <span class="log-level-badge">{{ log.level.toUpperCase() }}</span>
            <span v-if="log.category" class="log-category-badge">{{ log.category }}</span>
            <span v-if="log.timestamp" class="log-timestamp">{{ log.timestamp }}</span>
            <span class="log-text">{{ log.message }}</span>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.view {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.config-panel {
  padding: 16px;
  background: rgba(255, 255, 255, 0.02);
}

.config-panel h3 {
  margin: 0 0 8px 0;
  font-size: var(--fs-lead);
  font-weight: 600;
  color: #eef2ff;
}

.config-subtitle {
  margin: 0 0 16px 0;
  font-size: var(--fs-meta);
  color: var(--muted);
  opacity: 0.8;
}

.logs-panel {
  padding: 16px;
  background: rgba(255, 255, 255, 0.02);
}

.toolbar { position: relative; display: flex; flex-wrap: wrap; align-items: center; gap: 10px; margin-bottom: 12px; }
.filters { display: flex; flex-wrap: wrap; gap: 8px; flex: 1 1 320px; min-width: 0; }
.filters .log-search { flex: 1 1 160px; min-width: 0; }
.filters .log-filter { min-width: 0; }
.tools { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-left: auto; }
.tools button, .tools summary { min-height: 34px; }
@media (max-width: 640px) {
  .logs-panel { padding: 12px; }
  .filters { flex-basis: 100%; }
  .filters .log-search { flex-basis: 100%; }
  .filters .log-filter { flex: 1 1 0; }
  .tools { margin-left: 0; }
  /* The menus open across the toolbar, not off the screen. */
  .download-menu { position: static; }
  .download-pop { left: 0; right: 0; width: auto; }
}

.config-panel { order: 2; }
.config-panel > summary { list-style: none; cursor: pointer; display: flex; align-items: baseline; flex-wrap: wrap; gap: 4px 12px; }
.config-panel > summary::-webkit-details-marker { display: none; }
.config-panel > summary::before { content: '▸'; color: var(--muted); transition: transform 0.15s; }
.config-panel[open] > summary::before { transform: rotate(90deg); }
.config-panel > summary h3 { margin: 0 !important; }
.config-panel > summary .config-subtitle { margin: 0; }
.config-panel[open] > summary { margin-bottom: 12px; }

.log-search {
  padding: 7px 10px;
  border-radius: 8px;
  border: 1px solid var(--border);
  background: rgba(255, 255, 255, 0.04);
  color: var(--text-primary);
  font-size: var(--fs-small);
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
}

.log-search:focus {
  outline: none;
  border-color: rgba(61, 214, 183, 0.5);
  background: rgba(255, 255, 255, 0.06);
}

.log-search::placeholder {
  color: var(--muted);
  opacity: 0.5;
}

.log-filter {
  padding: 7px 10px;
  border-radius: 8px;
  border: 1px solid var(--border);
  background: rgba(255, 255, 255, 0.04);
  color: #e6edff;
  font-size: var(--fs-small);
  cursor: pointer;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
}

.log-filter:focus {
  outline: none;
  border-color: rgba(61, 214, 183, 0.5);
}

.auto-refresh-btn {
  display: flex;
  align-items: center;
  gap: 6px;
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 7px 10px;
  background: rgba(255, 255, 255, 0.03);
  color: #dce6ff;
  cursor: pointer;
  font-size: var(--fs-small);
  font-weight: 500;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
}

.auto-refresh-btn:hover {
  background: rgba(255, 255, 255, 0.06);
}

.auto-refresh-btn.active {
  background: rgba(61, 214, 183, 0.15);
  border-color: rgba(61, 214, 183, 0.4);
  color: #3dd6b7;
}

.ghost {
  display: flex;
  align-items: center;
  gap: 6px;
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 7px 10px;
  background: rgba(255, 255, 255, 0.03);
  color: #dce6ff;
  cursor: pointer;
  font-size: var(--fs-small);
  font-weight: 500;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
}

.ghost:hover {
  background: rgba(255, 255, 255, 0.06);
  border-color: rgba(255, 255, 255, 0.1);
}

.callout {
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 12px;
  background: rgba(255, 255, 255, 0.02);
  color: #d8e3ff;
}

.callout.error {
  border-color: rgba(255, 126, 126, 0.4);
  background: rgba(255, 107, 107, 0.05);
}

.log-container {
  margin-top: 8px;
}

.problems { margin: 10px 0 4px; border: 1px solid var(--border, #2a2f3e); border-radius: 10px; background: rgba(255, 255, 255, 0.015); }
.problems-head { display: flex; align-items: center; gap: 8px; width: 100%; padding: 9px 12px; background: none; border: none; color: var(--text-primary, #fff); cursor: pointer; text-align: left; font-size: var(--fs-body); }
.problems-caret { color: var(--text-secondary, #8b95a7); transition: transform 0.15s; display: inline-block; }
.problems-caret.open { transform: rotate(90deg); }
.problems-count { font-size: var(--fs-meta); padding: 1px 8px; border-radius: 999px; background: rgba(248, 113, 113, 0.12); color: #f87171; }
.problems-ok { font-size: var(--fs-meta); color: var(--accent, #3dd6b7); }
.problems.clean .problems-caret { visibility: hidden; }
.problems-list { padding: 0 8px 8px; display: flex; flex-direction: column; gap: 4px; }
.problem { border-radius: 7px; background: rgba(255, 255, 255, 0.02); }
.problem-row { display: flex; align-items: center; gap: 10px; width: 100%; padding: 7px 10px; background: none; border: none; color: var(--text-primary, #e5e7eb); cursor: pointer; text-align: left; font-size: var(--fs-small); }
.problem-level { flex-shrink: 0; width: 46px; font-size: var(--fs-caption); font-weight: 700; letter-spacing: 0.04em; }
.problem.error .problem-level { color: #f87171; }
.problem.warning .problem-level { color: #fbbf24; }
.problem-title { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.problem-count { flex-shrink: 0; font-weight: 600; }
.problem-when { flex-shrink: 0; font-size: var(--fs-caption); color: var(--text-secondary, #8b95a7); }
.problem-detail { padding: 0 10px 10px 66px; }
.problem-help { margin: 0 0 6px; font-size: var(--fs-small); color: var(--text-secondary, #b6bdca); }
.problem-samples { font-family: var(--font-mono); font-size: var(--fs-caption); color: var(--text-secondary, #9aa4b2); background: rgba(0, 0, 0, 0.25); border-radius: 6px; padding: 6px 8px; overflow-x: auto; white-space: pre; }
.problem-detail small { display: block; margin-top: 4px; font-size: var(--fs-caption); color: var(--text-secondary, #8b95a7); }
@media (max-width: 600px) {
  .problem-when { display: none; }
  .problem-detail { padding-left: 10px; }
}

.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 12px;
  padding: 60px 20px;
  color: var(--muted);
}

.empty-state svg {
  opacity: 0.3;
}

.empty-state p {
  font-size: var(--fs-body);
}

.log-output {
  background: rgba(0, 0, 0, 0.25);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 0;
  max-height: 65vh;
  overflow-y: auto;
  overflow-x: hidden;
  font-family: var(--font-mono);
}

.log-output::-webkit-scrollbar {
  width: 8px;
}

.log-output::-webkit-scrollbar-track {
  background: rgba(0, 0, 0, 0.2);
  border-radius: 4px;
}

.log-output::-webkit-scrollbar-thumb {
  background: rgba(255, 255, 255, 0.1);
  border-radius: 4px;
}

.log-output::-webkit-scrollbar-thumb:hover {
  background: rgba(255, 255, 255, 0.15);
}

.log-tabs {
  /* It sits in the header's centered row; a bottom margin lifted it above
     the search box and filters, so "Today" looked off-center. */
  margin-bottom: 0;
  display: inline-flex;
  align-items: center;
  gap: 2px;
  padding: 3px;
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.04);
  border: 1px solid var(--border);
  max-width: 100%;
  overflow-x: auto;
}

.log-tab {
  padding: 6px 14px;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--text-secondary);
  font: inherit;
  font-size: var(--fs-small);
  font-weight: 500;
  text-decoration: none;
  white-space: nowrap;
  cursor: pointer;
  transition: background-color 0.12s, color 0.12s;
}

.log-tab:hover {
  color: var(--text-primary);
}

.log-tab.active {
  background: var(--surface-soft);
  color: var(--text-primary);
  font-weight: 600;
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.3);
}

.download-menu {
  position: relative;
}

.download-menu > summary {
  list-style: none;
}

.download-menu > summary::-webkit-details-marker {
  display: none;
}

.download-menu[open] > summary {
  border-color: rgba(61, 214, 183, 0.4);
}

.download-pop {
  position: absolute;
  right: 0;
  top: calc(100% + 6px);
  z-index: 20;
  min-width: 220px;
  max-width: calc(100vw - 32px);
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 8px;
  border: 1px solid var(--border);
  border-radius: 10px;
  background: var(--surface, #141a28);
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.35);
}

.download-pop a {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  padding: 8px 10px;
  border-radius: 8px;
  color: inherit;
  text-decoration: none;
  font-size: var(--fs-small);
}

.download-pop a span {
  opacity: 0.6;
}

.download-pop a:hover,
.download-pop a:focus-visible {
  background: rgba(255, 255, 255, 0.06);
}

.package-pop { width: min(320px, 86vw); }
.package-lead { color: var(--text-primary); }
.package-make { margin: 6px 0; width: 100%; }
.package-step { font-style: italic; }
.package-error { color: var(--danger, #e5484d); }
.download-note {
  margin: 4px 2px 0;
  font-size: var(--fs-caption);
  opacity: 0.7;
  line-height: 1.35;
}

.ghost.danger {
  color: #ff6b6b;
  border-color: rgba(255, 107, 107, 0.4);
}

.ghost.danger:hover {
  background: rgba(255, 107, 107, 0.1);
}

.log-line {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 8px 12px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.03);
  transition: background 0.15s;
  font-size: var(--fs-small);
  background: rgba(255, 255, 255, 0.02);
}

.log-line:nth-child(even) {
  background: rgba(255, 255, 255, 0.04);
}

.log-line:last-child {
  border-bottom: none;
}

.log-line:hover {
  background: rgba(255, 255, 255, 0.06);
}

.log-level-badge {
  flex-shrink: 0;
  padding: 2px 6px;
  border-radius: 4px;
  font-size: var(--fs-caption);
  font-weight: 700;
  min-width: 50px;
  text-align: center;
}

.log-category-badge {
  flex-shrink: 0;
  padding: 2px 6px;
  border-radius: 4px;
  font-size: var(--fs-caption);
  font-weight: 600;
  min-width: 45px;
  text-align: center;
  background: rgba(139, 92, 246, 0.12);
  color: #a78bfa;
  border: 1px solid rgba(139, 92, 246, 0.25);
}

.log-timestamp {
  flex-shrink: 0;
  font-size: var(--fs-caption);
  color: var(--muted);
  font-family: var(--font-mono);
  opacity: 0.7;
  min-width: 130px;
}

.log-line.debug .log-level-badge {
  background: rgba(139, 92, 246, 0.15);
  color: #a78bfa;
  border: 1px solid rgba(139, 92, 246, 0.3);
}

.log-line.info .log-level-badge {
  background: rgba(91, 141, 238, 0.15);
  color: #5b8dee;
  border: 1px solid rgba(91, 141, 238, 0.3);
}

.log-line.warning .log-level-badge {
  background: rgba(251, 191, 36, 0.15);
  color: #fbbf24;
  border: 1px solid rgba(251, 191, 36, 0.3);
}

.log-line.error .log-level-badge {
  background: rgba(255, 107, 107, 0.15);
  color: #ff6b6b;
  border: 1px solid rgba(255, 107, 107, 0.3);
}

.log-text {
  flex: 1 1 0;
  font-size: var(--fs-meta);
  color: #d4dde8;
  line-height: 1.5;
  word-break: break-word;
  font-family: var(--font-mono);
}

.log-line.error .log-text {
  color: #ffb3b3;
}

.log-line.warning .log-text {
  color: #ffe4a3;
}

.log-line.debug .log-text {
  color: #c4c8d8;
  opacity: 0.9;
}

@media (max-width: 640px) {
  .log-line { flex-wrap: wrap; gap: 6px; }
  .log-line .log-text { flex-basis: 100%; }
}

.settings-panel {
  padding: 16px;
  margin-bottom: 16px;
  border: 1px solid var(--border);
  background: rgba(255, 255, 255, 0.02);
}

.settings-panel h3 {
  margin: 0 0 16px 0;
  font-size: var(--fs-lead);
  font-weight: 600;
  color: #eef2ff;
}

.settings-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 16px;
  margin-bottom: 16px;
}

.setting-item {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.setting-item label {
  font-size: var(--fs-small);
  color: var(--muted);
  font-weight: 500;
}

.setting-input {
  padding: 8px 10px;
  border-radius: 8px;
  border: 1px solid var(--border);
  background: rgba(255, 255, 255, 0.04);
  color: #e6edff;
  font-size: var(--fs-small);
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
}

.setting-input:focus {
  outline: none;
  border-color: rgba(61, 214, 183, 0.5);
  background: rgba(255, 255, 255, 0.06);
}

.settings-actions {
  display: flex;
  gap: 10px;
}

.btn-save {
  padding: 8px 14px;
  border-radius: 8px;
  border: 1px solid rgba(61, 214, 183, 0.4);
  background: rgba(61, 214, 183, 0.1);
  color: #3dd6b7;
  font-size: var(--fs-small);
  font-weight: 500;
  cursor: pointer;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
}

.btn-save:hover {
  background: rgba(61, 214, 183, 0.2);
  border-color: rgba(61, 214, 183, 0.6);
}

.btn-cancel {
  padding: 8px 14px;
  border-radius: 8px;
  border: 1px solid var(--border);
  background: rgba(255, 255, 255, 0.03);
  color: #dce6ff;
  font-size: var(--fs-small);
  font-weight: 500;
  cursor: pointer;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
}

.btn-cancel:hover {
  background: rgba(255, 255, 255, 0.06);
}

/* Mobile responsive styles */
@media (max-width: 900px) {
  .view {
    padding: 12px;
    gap: 12px;
  }

  .config-panel,
  .logs-panel {
    padding: 12px;
  }

  .settings-grid {
    grid-template-columns: 1fr;
    gap: 12px;
  }

  .header {
    flex-direction: column;
    align-items: flex-start;
    gap: 12px;
  }

  .header-controls {
    flex-wrap: wrap;
    gap: 8px;
    width: 100%;
  }

  .filter-group {
    flex: 1;
    min-width: 45%;
  }

  .log-search {
    min-width: auto;
    width: 100%;
  }

  .log-filter {
    width: 100%;
  }

  .log-tabs {
    width: 100%;
    overflow-x: auto;
    -webkit-overflow-scrolling: touch;
  }

  .auto-refresh-btn,
  .ghost {
    padding: 6px 8px;
    font-size: var(--fs-meta);
  }

  .log-output {
    max-height: 50vh;
  }

  .log-line {
    padding: 6px 10px;
    flex-wrap: wrap;
    gap: 6px;
  }

  .log-timestamp {
    min-width: auto;
    font-size: var(--fs-caption);
  }

  .log-text {
    width: 100%;
    order: 3;
    font-size: var(--fs-caption);
  }

  .log-level-badge {
    min-width: 45px;
    font-size: 8px;
  }

  .log-category-badge {
    min-width: 40px;
    font-size: 8px;
  }
}

@media (max-width: 600px) {
  .view {
    padding: 8px;
    gap: 10px;
  }

  .config-panel,
  .logs-panel {
    padding: 10px;
  }

  .config-panel h3 {
    font-size: var(--fs-lead);
  }

  .config-subtitle {
    font-size: var(--fs-caption);
  }

  .settings-grid {
    gap: 10px;
  }

  .setting-item label {
    font-size: var(--fs-meta);
  }

  .setting-input {
    padding: 6px 8px;
    font-size: var(--fs-meta);
  }

  .btn-save {
    padding: 6px 12px;
    font-size: var(--fs-meta);
  }

  .header-controls {
    gap: 6px;
  }

  .filter-group {
    min-width: 100%;
  }

  .filter-label {
    font-size: var(--fs-caption);
  }

  .log-search,
  .log-filter {
    padding: 6px 8px;
    font-size: var(--fs-meta);
  }

  .log-tab {
    padding: 5px 8px;
    font-size: var(--fs-caption);
  }

  .auto-refresh-btn,
  .ghost {
    flex: 1;
    justify-content: center;
    padding: 8px;
    font-size: var(--fs-caption);
  }

  .download-menu {
    flex: 1;
    display: flex;
  }

  .download-menu > summary {
    flex: 1;
  }

  .log-output {
    max-height: 45vh;
    font-size: var(--fs-caption);
  }

  .log-line {
    padding: 6px 8px;
    font-size: var(--fs-caption);
  }

  .log-level-badge {
    padding: 2px 4px;
    font-size: var(--fs-caption);
    min-width: 40px;
  }

  .log-category-badge {
    padding: 2px 4px;
    font-size: var(--fs-caption);
    min-width: 35px;
  }

  .log-timestamp {
    font-size: var(--fs-caption);
  }

  .log-text {
    font-size: var(--fs-caption);
    line-height: 1.4;
  }

  .empty-state {
    padding: 40px 16px;
  }

  .empty-state svg {
    width: 40px;
    height: 40px;
  }

  .empty-state p {
    font-size: var(--fs-small);
  }
}
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .config-panel h3 { color: var(--text-primary); }
:root[data-theme='light'] .log-search { color: var(--text-primary); }
:root[data-theme='light'] .log-filter { color: var(--text-primary); }
:root[data-theme='light'] .auto-refresh-btn { color: var(--text-primary); }
:root[data-theme='light'] .auto-refresh-btn.active { color: color-mix(in srgb, #3dd6b7 55%, black); }
:root[data-theme='light'] .ghost { color: var(--text-primary); }
:root[data-theme='light'] .callout { color: var(--text-primary); }
:root[data-theme='light'] .problems-count { color: color-mix(in srgb, #f87171 55%, black); }
:root[data-theme='light'] .problems-ok { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .problem.error .problem-level { color: color-mix(in srgb, #f87171 55%, black); }
:root[data-theme='light'] .problem.warning .problem-level { color: color-mix(in srgb, #fbbf24 55%, black); }
:root[data-theme='light'] .download-pop { background: var(--surface, #fff); color: var(--text-primary); }
:root[data-theme='light'] .ghost.danger { color: color-mix(in srgb, #ff6b6b 55%, black); }
:root[data-theme='light'] .log-category-badge { color: var(--text-secondary); }
:root[data-theme='light'] .log-line.debug .log-level-badge { color: var(--text-secondary); }
:root[data-theme='light'] .log-line.info .log-level-badge { color: color-mix(in srgb, #5b8dee 55%, black); }
:root[data-theme='light'] .log-line.warning .log-level-badge { color: color-mix(in srgb, #fbbf24 55%, black); }
:root[data-theme='light'] .log-line.error .log-level-badge { color: color-mix(in srgb, #ff6b6b 55%, black); }
:root[data-theme='light'] .log-output { background: var(--surface); }
:root[data-theme='light'] .log-text { color: var(--text-primary); }
:root[data-theme='light'] .log-line.error .log-text { color: var(--text-secondary); }
:root[data-theme='light'] .log-line.warning .log-text { color: var(--text-primary); }
:root[data-theme='light'] .log-line.debug .log-text { color: var(--text-secondary); }
:root[data-theme='light'] .settings-panel h3 { color: var(--text-primary); }
:root[data-theme='light'] .setting-input { color: var(--text-primary); }
:root[data-theme='light'] .btn-save { color: color-mix(in srgb, #3dd6b7 55%, black); }
:root[data-theme='light'] .btn-cancel { color: var(--text-primary); }
</style>
