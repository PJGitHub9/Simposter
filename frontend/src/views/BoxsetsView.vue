<script setup lang="ts">
// Boxsets page (Simposter v2 Phase 3): one per library. MediUX can't list or
// search boxsets, so "Boxsets for your library" comes from a scan of the
// library's titles (each MediUX set names its boxset). A pasted link still
// works, and boxsets applied here are listed at the end.
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import BoxsetWindow from '@/components/boxsets/BoxsetWindow.vue'
import {
  appliedBoxsets, availableBoxsets, findBoxsets, scanStatus, setAutoScan, startScan,
  type AppliedBoxset, type AvailableBoxsets, type BoxsetScan, type CollectionFind, type LibraryRef,
} from '@/services/boxsets'
import PageHeader from '@/components/ui/PageHeader.vue'

const route = useRoute()
const router = useRouter()

const library = computed<LibraryRef>(() => ({
  server_id: String(route.query.server || 'plex-1'),
  library_id: String(route.query.library || ''),
  media_type: route.name === 'tv-boxsets' ? 'tv' : 'movie',
}))
const kindWord = computed(() => (library.value.media_type === 'tv' ? 'shows' : 'movies'))

const link = ref('')
const finding = ref(false)
const findError = ref('')
const found = ref<CollectionFind | null>(null)
const applied = ref<AppliedBoxset[]>([])
const loadError = ref('')
const openId = ref<string | null>(null)

// --- Boxsets for your library (scan) ---
const avail = ref<AvailableBoxsets | null>(null)
// Weekly rescan (v1.9.22), off unless switched on for this library.
async function toggleAutoScan(e: Event) {
  const on = (e.target as HTMLInputElement).checked
  if (!avail.value) return
  try {
    await setAutoScan(library.value, on)
    avail.value = { ...avail.value, auto_scan: on }
  } catch {
    (e.target as HTMLInputElement).checked = !on
  }
}
const availError = ref('')
const scan = ref<BoxsetScan | null>(null)
const scanError = ref('')
const query = ref('')
const hideApplied = ref(false)
const showAll = ref(false)
const PAGE = 48
let poll: ReturnType<typeof setTimeout> | null = null
let polls = 0

const scanningHere = computed(() => !!scan.value?.running
  && scan.value.library_id === library.value.library_id && scan.value.media_type === library.value.media_type)
const scanningElsewhere = computed(() => !!scan.value?.running && !scanningHere.value)

const filtered = computed(() => {
  const q = query.value.trim().toLowerCase()
  return (avail.value?.boxsets || []).filter(b => {
    if (hideApplied.value && b.applied) return false
    if (!q) return true
    return b.title.toLowerCase().includes(q) || b.creator.toLowerCase().includes(q)
      || b.titles.some(t => t.toLowerCase().includes(q))
  })
})
const shown = computed(() => (showAll.value ? filtered.value : filtered.value.slice(0, PAGE)))

async function loadAvailable() {
  availError.value = ''
  if (!library.value.library_id) return
  try {
    avail.value = await availableBoxsets(library.value)
  } catch (e) {
    availError.value = `Couldn't load boxsets: ${(e as Error).message}`
  }
}

let unmounted = false
async function checkScan() {
  try {
    const was = scanningHere.value
    scan.value = await scanStatus()
    // A check still in flight when the page closed must not start another.
    if (unmounted) return
    if (scanningHere.value) {
      // Show boxsets as they're found, every few checks.
      if (++polls % 4 === 0) loadAvailable()
      poll = setTimeout(checkScan, 1500)
    } else if (was) {
      if (scan.value.error) scanError.value = scan.value.error
      loadAvailable()
    } else if (scanningElsewhere.value) {
      poll = setTimeout(checkScan, 4000)
    }
  } catch { /* the next action will show an error */ }
}

async function runScan(force = false) {
  scanError.value = ''
  try {
    await startScan(library.value, force)
    if (poll) clearTimeout(poll)
    await checkScan()
  } catch (e) {
    scanError.value = (e as Error).message
  }
}

function inLibraryText(b: { in_library: number; counts: { movie: number; tv: number } }) {
  const total = library.value.media_type === 'tv' ? b.counts.tv : b.counts.movie
  const word = library.value.media_type === 'tv' ? 'show' : 'movie'
  if (total >= b.in_library) return `You have ${b.in_library} of its ${total} ${word}${total === 1 ? '' : 's'}`
  return `${b.in_library} of your ${word}${b.in_library === 1 ? '' : 's'}`
}

function scanDate(iso: string | null) {
  if (!iso) return ''
  const d = new Date(iso)
  return isNaN(d.getTime()) ? '' : d.toLocaleDateString()
}

// --- Applied + link ---
async function loadApplied() {
  loadError.value = ''
  if (!library.value.library_id) return
  try {
    applied.value = (await appliedBoxsets(library.value)).boxsets
  } catch (e) {
    loadError.value = `Couldn't load your boxsets: ${(e as Error).message}`
  }
}

async function find() {
  const text = link.value.trim()
  if (!text || finding.value) return
  finding.value = true
  findError.value = ''
  found.value = null
  try {
    const r = await findBoxsets(text)
    if (r.kind === 'boxset') open(r.boxset.id)
    else found.value = r
  } catch (e) {
    findError.value = (e as Error).message
  } finally {
    finding.value = false
  }
}

function open(id: string) {
  openId.value = id
  router.replace({ query: { ...route.query, open: id } })
}

function closeWindow() {
  openId.value = null
  const { open: _drop, ...rest } = route.query
  router.replace({ query: rest })
}

function onChanged() {
  loadApplied()
  loadAvailable()
}

function appliedDate(iso: string) {
  const d = new Date(iso)
  return isNaN(d.getTime()) ? '' : d.toLocaleDateString()
}

watch(() => [route.query.library, route.query.server, route.name], () => {
  found.value = null
  avail.value = null
  showAll.value = false
  scanError.value = ''
  loadApplied()
  loadAvailable()
})

onMounted(() => {
  loadApplied()
  loadAvailable()
  checkScan()
  if (route.query.open) openId.value = String(route.query.open)
})
onBeforeUnmount(() => { unmounted = true; if (poll) clearTimeout(poll) })
</script>

<template>
  <div class="view boxsets">
    <PageHeader flush title="Import from MediUX">
      <template #subtitle>
        A boxset is one MediUX creator's artwork for a whole series of titles, such as every Marvel film. Apply one and each title in this library gets its artwork and keeps it up to date. For one title, open it and use its MediUX import tab; for many, this library's Batch Edit tab.
      </template>
    </PageHeader>

    <section class="bx-section" aria-label="Boxsets for your library">
      <div class="bx-head">
        <h3>Boxsets for your {{ kindWord }} <span v-if="avail?.boxsets.length" class="bx-count">{{ avail.boxsets.length }}</span></h3>
        <button type="button" class="bx-btn" :class="{ 'bx-btn-primary': !avail?.scanned }"
                :disabled="scanningHere || scanningElsewhere" @click="runScan(false)">
          {{ scanningHere ? 'Scanning…' : avail?.scanned ? 'Scan again' : 'Scan library' }}
        </button>
      </div>

      <div v-if="scanningHere && scan" class="bx-progress" role="status">
        <div class="bx-bar"><span :style="{ width: scan.total ? `${Math.round(100 * scan.done / scan.total)}%` : '0%' }" /></div>
        <span>Checked {{ scan.done }} of {{ scan.total || '…' }} {{ kindWord }}. {{ scan.found }} boxset{{ scan.found === 1 ? '' : 's' }} so far.</span>
      </div>
      <p v-else-if="scanningElsewhere" class="bx-hint">Another library is being scanned. Try again when it's done.</p>
      <p v-if="scanError" class="bx-hint bx-warn">{{ scanError }}</p>
      <p v-if="availError" class="bx-hint bx-warn">{{ availError }}</p>

      <p v-if="avail && !avail.scanned && !scanningHere" class="bx-hint">
        MediUX can't list boxsets, so Simposter checks each of your {{ kindWord }} for the boxsets its sets belong to.
        The first scan can take a while on a big library; later scans only check new {{ kindWord }}.
      </p>
      <template v-else-if="avail && avail.scanned">
        <p class="bx-hint">
          Checked {{ avail.scanned }} of {{ avail.library_total }} {{ kindWord }}<template v-if="avail.last_scan">, last on {{ scanDate(avail.last_scan) }}</template>.
          <template v-if="!avail.boxsets.length"> None of them are in a boxset.</template>
        </p>
        <label class="bx-check bx-auto">
          <input type="checkbox" :checked="!!avail.auto_scan" @change="toggleAutoScan" />
          Scan again every week, to find new boxsets and newly added {{ kindWord }}
        </label>
        <div v-if="avail.boxsets.length" class="bx-filters">
          <input v-model="query" type="search" class="bx-search" placeholder="Boxset, creator or title" aria-label="Filter boxsets" />
          <label class="bx-check"><input v-model="hideApplied" type="checkbox" /> Hide applied</label>
        </div>
        <ul v-if="shown.length" class="bx-grid">
          <li v-for="b in shown" :key="b.id">
            <button type="button" class="bx-card" :title="b.titles.join(', ')" @click="open(b.id)">
              <span class="bx-poster">
                <img v-if="b.poster" :src="b.poster.thumb" :alt="''" loading="lazy" />
                <span v-else class="bx-noposter">No poster</span>
                <span v-if="b.applied" class="bx-badge">Applied</span>
              </span>
              <span class="bx-card-title">{{ b.title || `Boxset ${b.id}` }}</span>
              <span class="bx-card-meta">By {{ b.creator || 'unknown creator' }}</span>
              <span class="bx-card-have">{{ inLibraryText(b) }}</span>
              <span class="bx-card-titles">{{ b.titles.join(', ') }}</span>
            </button>
          </li>
        </ul>
        <p v-else-if="avail.boxsets.length" class="bx-hint">No boxsets match.</p>
        <button v-if="!showAll && filtered.length > PAGE" type="button" class="bx-btn bx-more" @click="showAll = true">
          Show all {{ filtered.length }}
        </button>
      </template>
    </section>

    <section class="bx-section" aria-label="Applied to this library">
      <h3>Applied to this library</h3>
      <p v-if="loadError" class="bx-hint bx-warn">{{ loadError }}</p>
      <p v-else-if="!applied.length" class="bx-hint">None yet. Open a boxset above and apply it.</p>
      <ul v-else class="bx-list">
        <li v-for="b in applied" :key="b.id">
          <div class="bx-row-main">
            <span class="bx-row-title">{{ b.title || `Boxset ${b.id}` }}</span>
            <span class="bx-row-meta">By {{ b.creator || 'unknown creator' }}. Applied {{ appliedDate(b.applied_at) }}.</span>
          </div>
          <button type="button" class="bx-btn" @click="open(b.id)">Open</button>
        </li>
      </ul>
    </section>

    <form class="bx-find" @submit.prevent="find">
      <label for="bx-link" class="bx-label">Have a MediUX link?</label>
      <div class="bx-find-row">
        <input id="bx-link" v-model="link" type="text" placeholder="Paste a MediUX boxset or collection link" autocomplete="off" />
        <button type="submit" class="bx-btn" :disabled="finding || !link.trim()">{{ finding ? 'Looking…' : 'Find' }}</button>
      </div>
      <p class="bx-hint">For a boxset the scan didn't find: a boxset (mediux.io/boxsets/…) or a collection (mediux.io/collections/…), which lists the boxsets its sets belong to.</p>
      <p v-if="findError" class="bx-hint bx-warn">{{ findError }}</p>
    </form>

    <section v-if="found" class="bx-section">
      <h3>Boxsets with {{ found.collection.title }}</h3>
      <ul class="bx-list">
        <li v-for="s in found.sets" :key="s.set_id">
          <div class="bx-row-main">
            <span class="bx-row-title">{{ s.boxset ? (s.boxset.title || `Boxset ${s.boxset.id}`) : (s.title || `Set ${s.set_id}`) }}</span>
            <span class="bx-row-meta">By {{ s.creator || 'unknown creator' }}<template v-if="!s.boxset">. Not part of a boxset.</template></span>
          </div>
          <button v-if="s.boxset" type="button" class="bx-btn" @click="open(s.boxset.id)">Open</button>
        </li>
      </ul>
    </section>

    <BoxsetWindow v-if="openId" :boxset-id="openId" :library="library" @close="closeWindow" @changed="onChanged" />
  </div>
</template>

<style scoped>
.boxsets { display: flex; flex-direction: column; gap: var(--space-6); }
.bx-find { display: flex; flex-direction: column; gap: 8px; max-width: 880px; }
.bx-label { font-size: var(--fs-lead); color: var(--text-primary); font-weight: 600; }
.bx-find-row { display: flex; gap: 8px; }
.bx-find-row input, .bx-search {
  flex: 1; min-width: 0; height: 36px; padding: 0 12px; border-radius: 6px;
  border: 1px solid var(--border); background: var(--surface-soft); color: var(--text-primary); font: inherit; font-size: var(--fs-body);
}
.bx-auto { margin: 6px 0 4px; }
.bx-hint { margin: 0; color: var(--text-secondary); font-size: var(--fs-small); line-height: 1.5; max-width: 70ch; }
.bx-warn { color: #ff8a8a; }
.bx-btn {
  height: 36px; padding: 0 14px; border-radius: 6px; border: 1px solid var(--border);
  background: transparent; color: var(--text-primary); font: inherit; font-size: var(--fs-small); cursor: pointer; flex-shrink: 0;
}
.bx-btn:hover:not(:disabled) { border-color: var(--text-secondary); }
.bx-btn:disabled { opacity: 0.5; cursor: not-allowed; }
.bx-btn-primary { background: var(--accent); border-color: var(--accent); color: var(--accent-contrast); font-weight: 600; }
.bx-btn-primary:hover:not(:disabled) { border-color: var(--accent); filter: brightness(1.08); }
.bx-section { display: flex; flex-direction: column; gap: 10px; }
.bx-section h3 { margin: 0; font-size: var(--fs-lead); font-weight: 600; color: var(--text-primary); }
.bx-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.bx-count { margin-left: 6px; color: var(--text-tertiary); font-weight: 400; font-size: var(--fs-small); }

.bx-progress { display: flex; flex-direction: column; gap: 6px; color: var(--text-secondary); font-size: var(--fs-small); max-width: 520px; }
.bx-bar { height: 6px; border-radius: 3px; background: color-mix(in srgb, var(--text-primary) 10%, transparent); overflow: hidden; }
.bx-bar span { display: block; height: 100%; background: var(--accent); transition: width 0.4s ease; }

.bx-filters { display: flex; align-items: center; gap: 14px; max-width: 560px; }
.bx-check { display: flex; align-items: center; gap: 6px; color: var(--text-secondary); font-size: var(--fs-small); white-space: nowrap; cursor: pointer; }

.bx-grid { list-style: none; margin: 4px 0 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 18px 14px; }
.bx-card {
  display: flex; flex-direction: column; gap: 2px; width: 100%; padding: 0; border: 0; background: none;
  text-align: left; color: inherit; font: inherit; cursor: pointer;
}
.bx-poster {
  position: relative; display: block; aspect-ratio: 2 / 3; border-radius: 6px; overflow: hidden; margin-bottom: 6px;
  background: var(--surface-strong); border: 1px solid var(--border); transition: border-color 0.15s, transform 0.15s;
}
.bx-card:hover .bx-poster, .bx-card:focus-visible .bx-poster { border-color: var(--accent); transform: translateY(-2px); }
.bx-poster img { width: 100%; height: 100%; object-fit: cover; display: block; }
.bx-noposter { position: absolute; inset: 0; display: grid; place-items: center; color: var(--text-tertiary); font-size: var(--fs-small); }
.bx-badge {
  position: absolute; top: 6px; left: 6px; padding: 2px 7px; border-radius: 4px;
  background: var(--accent); color: var(--accent-contrast); font-size: var(--fs-caption); font-weight: 600;
}
.bx-card-title { color: var(--text-primary); font-size: var(--fs-small); font-weight: 600; line-height: 1.3;
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.bx-card-meta { color: var(--text-secondary); font-size: var(--fs-caption); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.bx-card-have { color: var(--accent); font-size: var(--fs-caption); }
.bx-card-titles { color: var(--text-tertiary); font-size: var(--fs-caption); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.bx-more { align-self: flex-start; }

.bx-list { list-style: none; margin: 0; padding: 0; max-width: 880px; }
.bx-list li {
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  padding: 10px 0; border-top: 1px solid var(--border);
}
.bx-list li:last-child { border-bottom: 1px solid var(--border); }
.bx-row-main { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.bx-row-title { color: var(--text-primary); font-size: var(--fs-body); }
.bx-row-meta { color: var(--text-secondary); font-size: var(--fs-small); }

@media (max-width: 640px) {
  .bx-grid { grid-template-columns: repeat(auto-fill, minmax(110px, 1fr)); gap: 14px 10px; }
  .bx-filters { flex-wrap: wrap; }
}
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .bx-warn { color: color-mix(in srgb, #ff8a8a 55%, black); }
:root[data-theme='light'] .bx-card-have { color: color-mix(in srgb, var(--accent) 75%, black); }
</style>
