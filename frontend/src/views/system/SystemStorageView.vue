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

const NAMES: Record<string, [string, string]> = {
  'settings': ['Database and saved copies', 'Settings, designs, History and follows. Saved copies are listed under Backups.'],
  'backups': ['Artwork backups', "Copies of your libraries' artwork that you made."],
  'logs': ['Logs', ''],
  'fonts_cache': ['Font cache', ''],
  'url_badge_cache': ['Overlay badge images', 'Badges fetched from web addresses.'],
  'cache/starter_overlays': ['Starter overlay images', ''],
  'overlays': ['Overlay images', 'Badges and images your overlays use.'],
  'assets': ['Assets', ''],
  'fonts': ['Fonts', ''],
  'output': ['Saved posters', ''],
  'uploads': ['Uploaded images', ''],
  'cache/posters': ['Library posters', 'Display copies of the posters on your servers.'],
  'cache/backdrops': ['Backdrops', 'Display copies from your servers.'],
  'cache/logos': ['Logos', 'Display copies from your servers.'],
  'cache/square_art': ['Square art', 'Display copies from your servers.'],
  'cache/thumb_art': ['Thumb art', 'Display copies from your servers.'],
  'cache/poster_renders': ['Resend copies', 'Finished posters, kept to send again.'],
  'cache/poster_renders_by_tmdb': ['Resend copies by TMDb id', 'Identical copies are one file where the disk allows it.'],
  'cache/history_thumbnails': ['History previews', ''],
  'cache/_cleanup_trash': ['Clean-up trash', 'Emptied by hand, below.'],
  'cache/title_cards': ['Title cards', ''],
  'cache/title_card_base': ['Title card base images', ''],
  'cache/clean_base': ['Clean base posters', ''],
  'cache/poster_api': ['Poster API renders', ''],
  'cache/custom_posters': ['Imported posters', ''],
}

const rows = computed(() => folders.value.map(f => {
  const [name, note] = NAMES[f.folder] || [f.folder, '']
  return { ...f, name, note }
}))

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
        <ul v-else>
          <li v-for="row in rows" :key="row.folder">
            <div class="what">
              <strong>{{ row.name }}</strong>
              <p v-if="row.note">{{ row.note }}</p>
            </div>
            <span class="files">{{ row.files.toLocaleString() }} {{ row.files === 1 ? 'file' : 'files' }}</span>
            <span class="size">{{ formatBytes(row.bytes) }}</span>
          </li>
        </ul>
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
