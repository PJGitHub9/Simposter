<script setup lang="ts">
// v1.9.160: full copies of every library's artwork on its server (posters,
// season posters, logos, backdrops, square art, thumb art, title cards), made
// by the setup wizard before Simposter changes anything or from here. A copy is
// never overwritten. Restore one title, one library or the whole copy.
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import { titleYear } from '@/utils/titleYear'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { getApiBase } from '@/services/apiBase'
import { confirmDialog } from '@/composables/useConfirm'
import { useNotification } from '@/composables/useNotification'

const apiBase = getApiBase()

type LibRow = { key: string; name: string; server: string; media_type: string; folder: string; titles: number; files: number; bytes: number; failed: number; no_poster?: number }
type Copy = { id: string; kind: string; created_at: string; finished_at: string | null; state: string; title_cards: boolean; libraries: LibRow[]; files: number; bytes: number; failed: number; error?: string }
type TitleRow = { key: string; title: string; year: number | null; poster: string | null; art: Record<string, number> }

const ART: { value: string; label: string }[] = [
  { value: 'poster', label: 'Posters' },
  { value: 'season', label: 'Season posters' },
  { value: 'logo', label: 'Logos' },
  { value: 'backdrop', label: 'Backdrops' },
  { value: 'square_art', label: 'Square art' },
  { value: 'thumb_art', label: 'Thumb art' },
  { value: 'title_card', label: 'Title cards' },
]

const copies = ref<Copy[]>([])
const loading = ref(false)
const busy = ref(false)
const withTitleCards = ref(true)
const estimateMb = ref<number | null>(null)
const freeMb = ref<number | null>(null)

const openId = ref('')
const libKey = ref('')
const arts = ref<Set<string>>(new Set(ART.map(a => a.value)))
const titles = ref<TitleRow[]>([])
const titlesLoading = ref(false)
const search = ref('')
const picked = ref<Set<string>>(new Set())

const openCopy = computed(() => copies.value.find(c => c.id === openId.value) || null)
const lib = computed(() => openCopy.value?.libraries.find(l => l.key === libKey.value) || null)
const shownTitles = computed(() => {
  const q = search.value.trim().toLowerCase()
  return q ? titles.value.filter(t => (t.title || '').toLowerCase().includes(q)) : titles.value
})

const size = (bytes: number) => bytes >= 1073741824 ? `${(bytes / 1073741824).toFixed(1)} GB` : `${Math.max(1, Math.round(bytes / 1048576))} MB`
const sizeMb = (mb: number) => mb >= 1024 ? `${(mb / 1024).toFixed(1)} GB` : `${mb} MB`
const when = (iso: string) => {
  const d = new Date(iso)
  return isNaN(d.getTime()) ? iso : d.toLocaleString()
}
const { error: notifyError, info } = useNotification()

const copyName = (c: Copy) => c.kind === 'setup' ? 'Before Simposter' : 'Full backup'
const fileUrl = (rel: string) =>
  `${apiBase}/api/backup/full-copies/${encodeURIComponent(openId.value)}/file?library=${encodeURIComponent(libKey.value)}&path=${encodeURIComponent(rel)}`

const load = async () => {
  loading.value = true
  try {
    const res = await fetch(`${apiBase}/api/backup/full-copies`)
    if (res.ok) copies.value = (await res.json()).copies || []
  } catch { /* list stays as it was */ } finally {
    loading.value = false
  }
}

const loadEstimate = async () => {
  try {
    const res = await fetch(`${apiBase}/api/backup/full-copy/estimate?title_cards=${withTitleCards.value}`)
    if (!res.ok) return
    const d = await res.json()
    estimateMb.value = d.scanned ? d.mb : null
    freeMb.value = d.free_mb ?? null
  } catch { /* the estimate is only a hint */ }
}
watch(withTitleCards, loadEstimate)

let poll: ReturnType<typeof setInterval> | null = null
const watchProgress = () => {
  ;(window as any).startBackupPolling?.()
  if (poll) clearInterval(poll)
  poll = setInterval(async () => {
    try {
      const res = await fetch(`${apiBase}/api/backup/progress`)
      if (res.ok && (await res.json()).state !== 'running') {
        if (poll) clearInterval(poll)
        poll = null
        busy.value = false
        await load()
        void loadEstimate() // measured from the newest copy
      }
    } catch { /* keep checking */ }
  }, 1500)
}
onBeforeUnmount(() => { if (poll) clearInterval(poll) })

const startCopy = async () => {
  busy.value = true
  try {
    const res = await fetch(`${apiBase}/api/backup/full-copy/start`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ title_cards: withTitleCards.value }),
    })
    if (!res.ok) {
      notifyError((await res.json().catch(() => ({}))).detail || "Couldn't start the backup.")
      busy.value = false
      return
    }
    await load()
    watchProgress()
  } catch {
    notifyError("Couldn't start the backup.")
    busy.value = false
  }
}

const toggleOpen = (c: Copy) => {
  openId.value = openId.value === c.id ? '' : c.id
  libKey.value = openId.value ? (c.libraries[0]?.key || '') : ''
}

const loadTitles = async () => {
  titles.value = []
  picked.value = new Set()
  if (!openId.value || !libKey.value) return
  titlesLoading.value = true
  try {
    const res = await fetch(`${apiBase}/api/backup/full-copies/${encodeURIComponent(openId.value)}/titles?library=${encodeURIComponent(libKey.value)}`)
    if (res.ok) titles.value = (await res.json()).titles || []
  } catch { /* empty list */ } finally {
    titlesLoading.value = false
  }
}
watch([openId, libKey], loadTitles)

const toggleArt = (v: string) => {
  const s = new Set(arts.value)
  if (s.has(v)) s.delete(v); else s.add(v)
  arts.value = s
}
const togglePick = (k: string) => {
  const s = new Set(picked.value)
  if (s.has(k)) s.delete(k); else s.add(k)
  picked.value = s
}
const pickAllShown = () => { picked.value = new Set(shownTitles.value.map(t => t.key)) }

const restore = async (scope: 'titles' | 'library' | 'all') => {
  const c = openCopy.value
  if (!c || !arts.value.size) return
  const body: Record<string, unknown> = { art_types: Array.from(arts.value) }
  if (scope !== 'all') body.library_keys = [libKey.value]
  if (scope === 'titles') body.title_keys = Array.from(picked.value)
  // Worded from the same selection as the request.
  const what = scope === 'titles' ? `${picked.value.size} title${picked.value.size === 1 ? '' : 's'}`
    : scope === 'library' ? `the whole ${lib.value?.name || 'library'} library` : 'every library in this backup'
  let files = 0
  try {
    const res = await fetch(`${apiBase}/api/backup/full-copies/${encodeURIComponent(c.id)}/count`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    })
    if (res.ok) files = (await res.json()).files || 0
  } catch { /* asked below anyway */ }
  if (!files) {
    info('Nothing in this backup matches what you picked.')
    return
  }
  const ok = await confirmDialog({
    title: `Put back ${files} file${files === 1 ? '' : 's'}?`,
    message: `From ${copyName(c)} (${when(c.created_at)}) for ${what}.\n\nThey replace what the media server shows now. Restored posters stop being tracked by Overlay check. Your library settings still apply, so a title that gets Simposter posters can get one again on its next send.`,
    confirmLabel: 'Put back',
    danger: true,
  })
  if (!ok) return
  busy.value = true
  try {
    const res = await fetch(`${apiBase}/api/backup/full-copies/${encodeURIComponent(c.id)}/restore`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    })
    if (!res.ok) {
      notifyError((await res.json().catch(() => ({}))).detail || "Couldn't start the restore.")
      busy.value = false
      return
    }
    watchProgress()
  } catch {
    notifyError("Couldn't start the restore.")
    busy.value = false
  }
}

const remove = async (c: Copy) => {
  const ok = await confirmDialog({
    title: 'Delete this backup?',
    message: `${copyName(c)} from ${when(c.created_at)} (${size(c.bytes)}).`,
    confirmLabel: 'Delete',
    danger: true,
    impact: { undoable: false },
  })
  if (!ok) return
  try {
    const res = await fetch(`${apiBase}/api/backup/full-copies/${encodeURIComponent(c.id)}`, { method: 'DELETE' })
    if (!res.ok) notifyError((await res.json().catch(() => ({}))).detail || "Couldn't delete the backup.")
  } catch { notifyError("Couldn't delete the backup.") }
  if (openId.value === c.id) openId.value = ''
  await load()
}

onMounted(async () => {
  await load()
  void loadEstimate()
  try {
    const res = await fetch(`${apiBase}/api/backup/progress`)
    if (res.ok && (await res.json()).state === 'running') { busy.value = true; watchProgress() }
  } catch { /* nothing running */ }
})
</script>

<template>
  <div class="fb-card">
    <div class="fb-head">
      <div>
        <h2>Full backups</h2>
        <p class="fb-desc">
          A copy of every library's artwork on its media server: posters, season posters, logos, backdrops,
          title cards and any other artwork it has. Each copy is kept as it was made; later backups never change it.
        </p>
      </div>
      <div class="fb-make">
        <label class="fb-check"><input type="checkbox" v-model="withTitleCards" /> Include title cards</label>
        <button class="fb-btn-primary" :disabled="busy" @click="startCopy">Back up everything now</button>
        <span v-if="estimateMb !== null" class="fb-muted">
          About {{ sizeMb(estimateMb) }}<template v-if="freeMb !== null">, {{ sizeMb(freeMb) }} free</template>
        </span>
      </div>
    </div>

    <LoadingBlock v-if="loading && !copies.length" label="Loading backups" :count="2" />
    <div v-else-if="!copies.length" class="fb-muted">No full backups yet.</div>

    <div v-for="c in copies" :key="c.id" class="fb-copy">
      <div class="fb-copy-row">
        <button class="fb-copy-name" @click="toggleOpen(c)">
          <span class="fb-caret">{{ openId === c.id ? '▾' : '▸' }}</span>
          <strong>{{ copyName(c) }}</strong>
          <span class="fb-muted">{{ when(c.created_at) }}</span>
        </button>
        <span class="fb-muted">
          <template v-if="c.state === 'running'">Being made…</template>
          <template v-else-if="c.state === 'error'">Stopped early: {{ c.error }}</template>
          <template v-else>{{ c.files }} files · {{ size(c.bytes) }} · {{ c.libraries.length }} librar{{ c.libraries.length === 1 ? 'y' : 'ies' }}<template v-if="!c.title_cards"> · no title cards</template></template>
        </span>
        <button class="fb-btn-danger" :disabled="busy || c.state === 'running'" @click="remove(c)">Delete</button>
      </div>

      <div v-if="openId === c.id" class="fb-body">
        <div class="fb-row">
          <label class="fb-label">Library</label>
          <select v-model="libKey" class="fb-select">
            <option v-for="l in c.libraries" :key="l.key" :value="l.key">
              {{ l.name }} ({{ l.server }}): {{ l.titles }} titles, {{ l.files }} files{{ l.failed && l.no_poster !== undefined ? `, ${l.failed} not saved in full` : '' }}
            </option>
          </select>
        </div>
        <div class="fb-row fb-arts">
          <label class="fb-label">Restore</label>
          <label v-for="a in ART" :key="a.value" class="fb-check">
            <input type="checkbox" :checked="arts.has(a.value)" @change="toggleArt(a.value)" /> {{ a.label }}
          </label>
        </div>
        <div class="fb-row">
          <input v-model="search" class="fb-search" placeholder="Search titles" />
          <button class="fb-btn" :disabled="!shownTitles.length" @click="pickAllShown">Select shown</button>
          <button class="fb-btn" :disabled="!picked.size" @click="picked = new Set()">Clear</button>
        </div>
        <div class="fb-titles">
          <div v-if="titlesLoading" class="fb-muted">Loading…</div>
          <div v-else-if="!shownTitles.length" class="fb-muted">No titles.</div>
          <label v-for="t in shownTitles" :key="t.key" class="fb-title" :class="{ picked: picked.has(t.key) }">
            <input type="checkbox" :checked="picked.has(t.key)" @change="togglePick(t.key)" />
            <img v-if="t.poster" :src="fileUrl(t.poster)" loading="lazy" alt="" class="fb-thumb" />
            <span class="fb-title-text">
              {{ titleYear(t.title, t.year) }}
              <span class="fb-muted fb-small">{{ ART.filter(a => t.art[a.value]).map(a => a.value === 'title_card' || a.value === 'season' ? `${t.art[a.value]} ${a.label.toLowerCase()}` : a.label.toLowerCase().replace(/s$/, '')).join(', ') }}</span>
            </span>
          </label>
        </div>
        <div class="fb-actions">
          <button class="fb-btn-primary" :disabled="busy || !picked.size || !arts.size" @click="restore('titles')">
            Restore {{ picked.size || '' }} selected
          </button>
          <button class="fb-btn" :disabled="busy || !libKey || !arts.size" @click="restore('library')">Restore this library</button>
          <button class="fb-btn" :disabled="busy || !arts.size" @click="restore('all')">Restore everything</button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.fb-card {
  background: var(--surface, #141821);
  border: 1px solid var(--border, rgba(255, 255, 255, 0.08));
  border-radius: 12px;
  padding: 1.25rem;
  margin-bottom: 1.25rem;
}
.fb-head { display: flex; justify-content: space-between; gap: 1rem; flex-wrap: wrap; margin-bottom: 0.75rem; }
.fb-head h2 { margin: 0 0 0.25rem; font-size: var(--fs-title, 1.1rem); }
.fb-desc { margin: 0; color: var(--text-secondary, #9aa3b2); font-size: var(--fs-small, 0.85rem); max-width: 46rem; }
.fb-make { display: flex; align-items: center; gap: 0.75rem; flex-wrap: wrap; }
.fb-muted { color: var(--text-secondary, #9aa3b2); font-size: var(--fs-small, 0.85rem); }
.fb-small { display: block; font-size: 0.75rem; }
.fb-check { display: inline-flex; align-items: center; gap: 0.35rem; font-size: var(--fs-small, 0.85rem); cursor: pointer; }
.fb-copy { border-top: 1px solid var(--border, rgba(255, 255, 255, 0.08)); padding: 0.6rem 0; }
.fb-copy-row { display: flex; align-items: center; gap: 0.75rem; flex-wrap: wrap; }
.fb-copy-name { display: inline-flex; gap: 0.5rem; align-items: baseline; background: none; border: none; color: inherit; cursor: pointer; padding: 0; font: inherit; }
.fb-caret { width: 1rem; color: var(--text-secondary, #9aa3b2); }
.fb-copy-row .fb-btn-danger { margin-left: auto; }
.fb-body { padding: 0.75rem 0 0.25rem 1.5rem; display: flex; flex-direction: column; gap: 0.6rem; }
.fb-row { display: flex; align-items: center; gap: 0.6rem; flex-wrap: wrap; }
.fb-label { font-size: var(--fs-small, 0.85rem); color: var(--text-secondary, #9aa3b2); min-width: 4.5rem; }
.fb-select, .fb-search {
  background: var(--input-bg, rgba(255, 255, 255, 0.04));
  border: 1px solid var(--border, rgba(255, 255, 255, 0.12));
  color: inherit; border-radius: 8px; padding: 0.4rem 0.6rem; font: inherit;
}
.fb-search { flex: 1; min-width: 12rem; }
.fb-titles { max-height: 22rem; overflow-y: auto; display: grid; grid-template-columns: repeat(auto-fill, minmax(16rem, 1fr)); gap: 0.4rem; }
.fb-title { display: flex; align-items: center; gap: 0.5rem; padding: 0.35rem; border-radius: 8px; cursor: pointer; border: 1px solid transparent; }
.fb-title.picked { border-color: var(--accent, #3dd6b7); }
.fb-thumb { width: 34px; height: 51px; object-fit: cover; border-radius: 4px; flex-shrink: 0; }
.fb-title-text { font-size: var(--fs-small, 0.85rem); line-height: 1.3; }
.fb-actions { display: flex; gap: 0.6rem; flex-wrap: wrap; }
.fb-btn, .fb-btn-primary, .fb-btn-danger {
  border-radius: 8px; padding: 0.45rem 0.9rem; font: inherit; font-size: var(--fs-small, 0.85rem); cursor: pointer;
  border: 1px solid var(--border, rgba(255, 255, 255, 0.15)); background: transparent; color: inherit;
}
.fb-btn-primary { background: var(--accent, #3dd6b7); border-color: var(--accent, #3dd6b7); color: var(--accent-contrast); font-weight: 600; }
.fb-btn-danger { color: #f87171; border-color: rgba(248, 113, 113, 0.4); }
.fb-btn:disabled, .fb-btn-primary:disabled, .fb-btn-danger:disabled { opacity: 0.5; cursor: default; }
</style>
