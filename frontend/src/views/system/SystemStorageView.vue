<script setup lang="ts">
// What Simposter keeps on disk, then the clean-up tools of Settings > Cleanup.
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import PageHeader from '@/components/ui/PageHeader.vue'
import SectionCard from '@/components/ui/SectionCard.vue'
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
  'settings': ['Database and saved copies', 'Settings, presets, History and follows. Saved copies are listed under Backups.'],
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
    <PageHeader title="Storage" subtitle="What Simposter keeps on disk, and how to clean it up." flush />

    <SectionCard title="On disk" :description="ready ? `${formatBytes(total)} in Simposter's config folder` : undefined">
      <template #actions><UiButton size="sm" variant="ghost" :disabled="!ready" @click="load(true)">Measure again</UiButton></template>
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
    </SectionCard>

    <CleanupTab class="cleanup" />
  </div>
</template>

<style scoped>
.page { display: flex; flex-direction: column; gap: var(--space-4); }
.cleanup { padding: 0; max-width: none; }
.cleanup :deep(.tab-content) { padding: 0; }
.cleanup :deep(h2) { font-size: var(--fs-heading); margin-bottom: var(--space-3); }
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
