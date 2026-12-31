<script setup lang="ts">
// The clean-up tools, then what Simposter keeps on disk, folded.
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import PageHeader from '@/components/ui/PageHeader.vue'
import UiButton from '@/components/ui/UiButton.vue'
import CleanupTab from '@/views/settings/CleanupTab.vue'
import { formatBytes } from '@/components/system/schedule'
import { call } from '@/components/system/taskActions'

interface Folder { folder: string; bytes: number; files: number }
const folders = ref<Folder[]>([])
const total = ref(0)
const ready = ref(false)
const loadError = ref('')
let timer: ReturnType<typeof setTimeout> | null = null
let gone = false

// What each folder is, and which of three kinds: a cache comes back by itself.
type Kind = 'cache' | 'finished' | 'keep'
const NAMES: Record<string, [Kind, string, string?]> = {
  'cache/posters': ['cache', 'Library posters', 'Small copies to show here.'],
  'cache/backdrops': ['cache', 'Backdrops', 'Small copies to show here.'],
  'cache/logos': ['cache', 'Logos', 'Small copies to show here.'],
  'cache/square_art': ['cache', 'Square art', 'Small copies to show here.'],
  'cache/thumb_art': ['cache', 'Thumb art', 'Small copies to show here.'],
  'cache/title_cards': ['cache', 'Title cards', 'Small copies to show here.'],
  'cache/design_pictures': ['cache', 'Pictures of designs'],
  'cache/starter_overlays': ['cache', 'Pictures of ready-made overlays'],
  'cache/render_sources': ['cache', 'Downloaded artwork'],
  'cache/kometa_defaults': ['cache', "Kometa's default files"],
  'cache/kometa_creator': ['cache', "Kometa's images"],
  'cache/awards': ['cache', 'Awards lists'],
  'cache/masks': ['cache', 'Cut-outs of people'],
  'fonts_cache': ['cache', 'Downloaded fonts'],
  'url_badge_cache': ['cache', 'Overlay images from the web'],
  'overlays': ['cache', 'Prepared design effects'],
  'cache/poster_renders': ['finished', 'By title'],
  'cache/poster_renders_by_tmdb': ['finished', 'By TMDb id', 'The same files where the disk allows it.'],
  'posters:poster_renders': ['finished', 'By title', 'In your posters folder.'],
  'posters:poster_renders_by_tmdb': ['finished', 'By TMDb id', 'In your posters folder.'],
  'originals/posters': ['keep', 'Clean posters', 'Overlays are drawn on these.'],
  'originals/title_cards': ['keep', 'Clean title cards', 'Overlays are drawn on these.'],
  'originals/thumb_art': ['keep', 'Clean thumb art', 'Overlays are drawn on these.'],
  'originals/sent_art': ['keep', 'Sent logos and backdrops', 'For Put back.'],
  'originals/imported_posters': ['keep', 'Imported posters'],
  'settings': ['keep', 'Database and saved copies', 'Settings, designs, History and follows.'],
  'backups': ['keep', 'Artwork backups'],
  'assets': ['keep', 'Overlay images'],
  'fonts': ['keep', 'Your fonts'],
  'uploads': ['keep', 'Uploaded images'],
  'output': ['keep', 'Posters saved to disk'],
  'logs': ['keep', 'Logs'],
  'cache/poster_api': ['keep', 'Poster API posters', 'Pinned ones are in here.'],
  'cache/history_thumbnails': ['keep', 'History pictures'],
  'cache/_cleanup_trash': ['keep', 'Clean-up trash', 'Emptied by hand, above.'],
}
const KINDS: [Kind, string, string][] = [
  ['cache', 'Cache', 'Safe to delete. It comes back by itself.'],
  ['finished', 'Finished posters', 'Kept to send again. Can be on another share.'],
  ['keep', 'Yours to keep', "Can't be made again."],
]

const groups = computed(() => KINDS.map(([kind, name, note]) => {
  const rows = folders.value.map(f => {
    // A folder this page doesn't know is never called safe to delete.
    const [k, label, about] = NAMES[f.folder] || ['keep', f.folder]
    return { ...f, kind: k, name: label, note: about }
  }).filter(r => r.kind === kind)
  return { kind, name, note, rows, bytes: rows.reduce((n, r) => n + r.bytes, 0) }
}).filter(g => g.rows.length))

async function load(refresh = false) {
  if (timer) clearTimeout(timer)
  if (refresh) ready.value = false
  try {
    const data = await call(`/api/system/storage${refresh ? '?refresh=true' : ''}`, undefined, 'GET')
    loadError.value = ''
    if (data.ready) {
      folders.value = data.folders
      total.value = data.total_bytes
      ready.value = true
    } else if (!gone) {
      timer = setTimeout(() => load(), 2000)
    }
  } catch (e) {
    loadError.value = e instanceof Error ? e.message : "Couldn't measure the folders"
  }
}

onMounted(() => load())
onBeforeUnmount(() => { gone = true; if (timer) clearTimeout(timer) })
</script>

<template>
  <div class="page">
    <PageHeader title="Storage and cleanup" subtitle="Free up space. Files go to the trash first, so you can put them back." flush />

    <CleanupTab class="cleanup" />

    <details class="usage">
      <summary><span>What takes up space</span><b>{{ ready ? formatBytes(total) : loadError ? '' : 'Measuring…' }}</b></summary>
      <div class="usage-body">
        <p v-if="loadError" class="error" role="alert">{{ loadError }}</p>
        <p v-else-if="!ready" class="quiet" aria-live="polite">Measuring folders…</p>
        <template v-else>
        <section v-for="g in groups" :key="g.kind">
        <header><div class="what"><h3>{{ g.name }}</h3>
          <p>{{ g.note }} <router-link v-if="g.kind === 'finished'" :to="{ path: '/settings', query: { tab: 'output' } }">Change where</router-link></p></div>
          <b>{{ formatBytes(g.bytes) }}</b></header>
        <ul>
          <li v-for="row in g.rows" :key="row.folder">
            <div class="what">
              <strong>{{ row.name }}</strong>
              <p v-if="row.note">{{ row.note }}</p>
            </div>
            <span class="files">{{ row.files.toLocaleString() }} {{ row.files === 1 ? 'file' : 'files' }}</span>
            <span class="size">{{ formatBytes(row.bytes) }}</span>
          </li>
        </ul>
        </section>
        </template>
        <UiButton size="sm" :disabled="!ready" @click="load(true)">Measure again</UiButton>
      </div>
    </details>
  </div>
</template>

<style scoped>
.page { display: flex; flex-direction: column; gap: var(--space-4); }
.cleanup { padding: 0; max-width: none; }
.cleanup :deep(.tab-content) { padding: 0; }
.cleanup :deep(h2) { display: none; }
.usage { border: 1px solid var(--border); border-radius: var(--radius-md); background: var(--surface); }
summary { display: flex; align-items: center; justify-content: space-between; gap: var(--space-3); padding: var(--space-4); cursor: pointer; list-style: none; color: var(--text-primary); }
summary::-webkit-details-marker { display: none; }
summary::before { content: '›'; font-size: 1.2em; line-height: 1; transition: transform 0.15s; }
.usage[open] > summary::before { transform: rotate(90deg); }
summary span { flex: 1; font-weight: 500; }
summary b { font-weight: 500; font-size: var(--fs-small); color: var(--text-secondary); }
summary:focus-visible { outline: 2px solid var(--accent); outline-offset: -2px; border-radius: var(--radius-md); }
.usage-body { padding: 0 var(--space-4) var(--space-4); }
.usage-body > button { margin-top: var(--space-3); }
section + section { margin-top: var(--space-5, 28px); }
header { display: flex; align-items: center; justify-content: space-between; gap: var(--space-3); padding-bottom: var(--space-2); border-bottom: 1px solid var(--border); }
h3 { margin: 0; font-size: var(--fs-lead); font-weight: 600; color: var(--text-primary); }
header b { font-weight: 600; font-variant-numeric: tabular-nums; }
header a { color: var(--accent); }
ul { list-style: none; margin: 0; padding: 0; }
li { display: grid; grid-template-columns: minmax(0, 1fr) auto 90px; align-items: center; gap: var(--space-3); padding: var(--space-3) 0; }
li + li { border-top: 1px solid var(--border); }
.what { overflow-wrap: anywhere; }
strong { font-size: var(--fs-body); font-weight: 500; color: var(--text-primary); }
p { margin: 2px 0 0; font-size: var(--fs-small); color: var(--text-secondary); }
.files { font-size: var(--fs-small); color: var(--text-tertiary); }
.size { text-align: right; font-size: var(--fs-small); color: var(--text-primary); font-variant-numeric: tabular-nums; }
.error { color: var(--danger); }
.quiet { margin: 0; }
@media (max-width: 640px) {
  li { grid-template-columns: minmax(0, 1fr) auto; }
  .files { display: none; }
  .cleanup :deep(.preset-action-item) { flex-direction: column; align-items: flex-start; }
}
</style>
