<script setup lang="ts">
// Full database backup and restore (v1.9.58): the whole simposter.db file,
// with caches, History, follows and poster plans. GET/POST /api/database/*.
import { onMounted, ref } from 'vue'
import { getApiBase } from '@/services/apiBase'
import { confirmDialog } from '@/composables/useConfirm'

interface Saved { name: string; size: number; modified: string }

const apiBase = getApiBase()
const saved = ref<Saved[]>([])
const currentSize = ref(0)
const showAll = ref(false)
const busy = ref('')
const message = ref('')
const ok = ref(true)
const fileInput = ref<HTMLInputElement | null>(null)

const size = (n: number) => (n >= 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`)
const when = (iso: string) => new Date(iso).toLocaleString()
function label(name: string): string {
  const m = name.match(/^simposter_(.+?)\.db\.bak(?:\.(\d+))?$/)
  if (!m) return name
  const extra = m[2] ? ` (${m[2]})` : ''
  if (m[1]!.startsWith('before-restore-')) return `Before a restore${extra}`
  return `Before upgrading from ${m[1]}${extra}`
}

async function load() {
  try {
    const res = await fetch(`${apiBase}/api/database/files`)
    if (!res.ok) return
    const data = await res.json()
    saved.value = data.saved || []
    currentSize.value = data.current?.size || 0
  } catch { /* leave the list as it was */ }
}
onMounted(load)

const confirmRestore = () => confirmDialog({
  title: 'Replace your whole Simposter database?',
  message: 'Settings, designs, History, follows and poster plans go back to the backup.\n\n'
    + 'Your current database is saved first, so you can undo this from the list here.',
  confirmLabel: 'Restore',
  danger: true,
})

async function finish(res: Response) {
  const data = await res.json().catch(() => ({}))
  if (!res.ok) {
    ok.value = false
    message.value = (typeof data.detail === 'string' && data.detail) || `Restore failed (${res.status})`
    return
  }
  ok.value = true
  message.value = 'Restored. Reloading...'
  setTimeout(() => window.location.reload(), 1500)
}

async function restoreSaved(s: Saved) {
  if (!(await confirmRestore())) return
  busy.value = s.name
  message.value = ''
  try {
    const res = await fetch(`${apiBase}/api/database/restore-saved`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name: s.name }),
    })
    await finish(res)
  } catch {
    ok.value = false
    message.value = 'No answer from Simposter'
  } finally {
    busy.value = ''
    void load()
  }
}

async function restoreFile(e: Event) {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file || !(await confirmRestore())) return
  busy.value = 'upload'
  message.value = ''
  try {
    const body = new FormData()
    body.append('file', file)
    const res = await fetch(`${apiBase}/api/database/restore-upload`, { method: 'POST', body })
    await finish(res)
  } catch {
    ok.value = false
    message.value = 'No answer from Simposter'
  } finally {
    busy.value = ''
    void load()
  }
}
</script>

<template>
  <div class="section">
    <h3>Full database</h3>
    <p class="section-description">
      The whole database ({{ size(currentSize) }}): settings, designs, History, follows and poster plans. Image files aren't in it, and a restore never deletes them.
    </p>

    <div class="preset-actions">
      <div class="preset-action-item">
        <div class="preset-info">
          <p>Download a copy of the database as it is now. It includes your API keys: keep it safe.</p>
        </div>
        <a class="fdb-btn secondary" :href="`${apiBase}/api/database/download`" download>Download database</a>
      </div>

      <div class="preset-action-item">
        <div class="preset-info">
          <p>Restore a database file you downloaded earlier (.db or .db.bak).</p>
        </div>
        <input ref="fileInput" type="file" accept=".db,.bak,.sqlite" class="fdb-hidden" @change="restoreFile" />
        <button class="secondary" :disabled="!!busy" @click="fileInput?.click()">
          {{ busy === 'upload' ? 'Restoring...' : 'Restore from file' }}
        </button>
      </div>
    </div>

    <div v-if="saved.length" class="fdb-saved">
      <strong>Saved copies</strong>
      <p class="help-text">Simposter saves one before each upgrade and before each restore.</p>
      <div v-for="s in (showAll ? saved : saved.slice(0, 5))" :key="s.name" class="fdb-row">
        <span class="fdb-name">{{ label(s.name) }}</span>
        <span class="fdb-meta">{{ when(s.modified) }} · {{ size(s.size) }}</span>
        <a class="fdb-link" :href="`${apiBase}/api/database/download?name=${encodeURIComponent(s.name)}`" download>Download</a>
        <button class="secondary fdb-small" :disabled="!!busy" @click="restoreSaved(s)">
          {{ busy === s.name ? 'Restoring...' : 'Restore' }}
        </button>
      </div>
      <button v-if="saved.length > 5" class="fdb-link fdb-more" @click="showAll = !showAll">
        {{ showAll ? 'Show fewer' : `Show all ${saved.length}` }}
      </button>
    </div>

    <p v-if="message" class="fdb-msg" :class="ok ? 'fdb-ok' : 'fdb-err'">{{ message }}</p>
    <p class="help-text fdb-after">
      After restoring an older copy, scan your libraries so the caches catch up. Posters sent since that copy stay on your servers;
      Simposter just won't list them in History.
    </p>
  </div>
</template>

<style scoped>
/* Same look as the rest of Settings → Advanced (AdvancedTab.vue's scoped styles don't reach here). */
h3 { margin: 0 0 var(--space-1); color: var(--text-primary); font-size: var(--fs-lead); font-weight: 600; }
.section { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius-lg); padding: var(--space-5); margin-bottom: 20px; }
.section-description { color: var(--text-secondary); font-size: var(--fs-small); margin: 0 0 var(--space-4); line-height: 1.5; }
.preset-actions { display: flex; flex-direction: column; gap: 16px; }
.preset-action-item { display: flex; justify-content: space-between; align-items: center; gap: 12px; padding: 16px;
  background: rgba(255, 255, 255, 0.02); border: 1px solid var(--border); border-radius: 8px; }
.preset-info { flex: 1; }
.preset-info p { color: var(--text-muted); font-size: var(--fs-small); margin: 0; }
.help-text { color: var(--text-muted); font-size: var(--fs-small); margin: 0; }
@media (max-width: 600px) { .preset-action-item { flex-direction: column; align-items: stretch; } }
button, .fdb-btn { padding: 10px 20px; border: 1px solid var(--border); border-radius: 8px; background: rgba(255, 255, 255, 0.06);
  color: var(--text-primary); font-size: var(--fs-body); cursor: pointer; white-space: nowrap; font-family: inherit; }
button:hover:not(:disabled), .fdb-btn:hover { background: rgba(255, 255, 255, 0.08); border-color: var(--accent); }
button:disabled { opacity: 0.5; cursor: not-allowed; }
button.fdb-link { padding: 0; border: none; background: none; }
button.fdb-small { padding: 6px 14px; font-size: var(--fs-small); }
.fdb-hidden { display: none; }
.fdb-btn { text-decoration: none; display: inline-flex; align-items: center; }
.fdb-saved { margin-top: 14px; display: flex; flex-direction: column; gap: 6px; }
.fdb-row { display: grid; grid-template-columns: 1fr auto auto auto; gap: 14px; align-items: center; padding: 8px 0; border-top: 1px solid var(--border); }
.fdb-name { font-weight: 500; }
.fdb-meta { color: var(--text-secondary); font-size: var(--fs-small); }
.fdb-link { background: none; border: none; color: var(--accent); cursor: pointer; font-size: var(--fs-small); text-decoration: none; padding: 0; }
.fdb-more { align-self: flex-start; }
.fdb-small { padding: 4px 10px; }
@media (max-width: 600px) {
  .fdb-btn { justify-content: center; }
  .fdb-row { grid-template-columns: 1fr auto auto; gap: 4px 14px; }
  .fdb-name { grid-column: 1 / -1; }
}
.fdb-msg { margin-top: 10px; }
.fdb-ok { color: var(--success, #3ecf8e); }
.fdb-err { color: var(--danger, #ef4444); }
.fdb-after { margin-top: 10px; }
</style>
