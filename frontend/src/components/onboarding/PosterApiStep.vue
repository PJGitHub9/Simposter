<script setup lang="ts">
// No-media-server path, last step: the Poster API other apps ask for posters.
import { computed, onMounted, ref } from 'vue'
import UiButton from '@/components/ui/UiButton.vue'
import { copyToClipboard } from '@/services/clipboard'
import type { SetupState } from './setupState'

const props = defineProps<{ s: SetupState; presetId: string }>()
const { apiBase, settings, isRerun } = props.s

const enabled = ref(true)
const key = ref('')          // plain only while newly made; masked when one already exists
const keyIsNew = ref(false)
const movie = ref('')
const tv = ref('')
const wait = ref(10)
const days = ref(90)
const presets = ref<{ id: string; name?: string }[]>([])
const error = ref('')
const loaded = ref(false)

onMounted(async () => {
  try {
    presets.value = (await (await fetch(`${apiBase}/api/presets`)).json())?.uniformlogo?.presets || []
  } catch { /* the lists keep the default */ }
  try {
    const d = await (await fetch(`${apiBase}/api/poster-api/settings`)).json()
    key.value = d.key || ''
    if (isRerun) enabled.value = !!d.enabled
    const starter = presets.value.some(p => p.id === 'simposter-main') ? 'simposter-main' : ''
    // A new install uses the design picked on the step before.
    const picked = !isRerun ? props.presetId : ''
    movie.value = picked || d.defaultMoviePreset || starter
    tv.value = picked || d.defaultTvPreset || starter
    wait.value = d.waitSeconds ?? 10
    days.value = d.retentionDays ?? 90
    loaded.value = true
  } catch {
    error.value = "Couldn't read the Poster API settings."
  }
})

const generate = async () => {
  try {
    const res = await fetch(`${apiBase}/api/poster-api/generate-key`, { method: 'POST' })
    if (!res.ok) throw new Error()
    key.value = (await res.json()).key
    keyIsNew.value = true
  } catch { error.value = "Couldn't make a key." }
}
const urls = computed(() => {
  const base = apiBase.replace(/\/$/, '') || window.location.origin
  const q = key.value ? `&key=${keyIsNew.value ? encodeURIComponent(key.value) : 'YOUR_KEY'}` : ''
  return [
    { label: 'Movies', value: `${base}/poster?tmdb_id={tmdb_id}&type=movie${q}` },
    { label: 'TV shows', value: `${base}/poster?tmdb_id={tmdb_id}&type=tv${q}` },
  ]
})

/** Saves the Poster API settings and the artwork keys. Servers aren't touched. */
const save = async (): Promise<boolean> => {
  error.value = ''
  if (!loaded.value) return false
  try {
    const res = await fetch(`${apiBase}/api/poster-api/settings`, {
      method: 'PUT', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ enabled: enabled.value, key: key.value, defaultMoviePreset: movie.value, defaultTvPreset: tv.value, waitSeconds: wait.value, retentionDays: days.value }),
    })
    if (!res.ok) {
      const j = await res.json().catch(() => ({}))
      error.value = typeof j.detail === 'string' ? j.detail : `Save failed (${res.status})`
      return false
    }
    // Keep the store in step so the settings save below doesn't send stale values.
    settings.posterApi.value = { ...(await res.json()) }
    props.s.applyKeys()
    // No server at all: audience ratings come from TMDb.
    if (!isRerun && ['server', 'plex', 'jellyfin'].includes(settings.mdblist.value.audienceRatingSource)) {
      settings.mdblist.value = { ...settings.mdblist.value, audienceRatingSource: 'tmdb' }
    }
    await settings.save()
    return !settings.error.value
  } catch (e) {
    error.value = e instanceof Error ? e.message : 'Save failed'
    return false
  }
}
defineExpose({ save })
</script>

<template>
  <div class="ob-form">
    <label class="ob-choice" :class="{ selected: enabled }">
      <input type="checkbox" v-model="enabled" /> <span>Turn on the Poster API</span>
    </label>
    <div>
      <label class="ob-label" for="pa-key">API key</label>
      <div class="ob-key-input-row">
        <input id="pa-key" class="ob-input" :value="key" readonly placeholder="No key yet" />
        <UiButton v-if="keyIsNew" @click="copyToClipboard(key)">Copy</UiButton>
        <UiButton @click="generate">Generate</UiButton>
      </div>
      <p v-if="!key" class="ob-hint-text">Anyone who can reach Simposter can use your TMDb quota through this, so set a key.</p>
      <p v-else-if="keyIsNew" class="ob-hint-text">Copy it now. It's hidden after setup.</p>
    </div>
    <div>
      <label class="ob-label" for="pa-movie">Design for movies</label>
      <select id="pa-movie" v-model="movie" class="ob-input">
        <option value="">simposter-main (default)</option>
        <option v-for="p in presets" :key="p.id" :value="p.id">{{ p.name || p.id }}</option>
      </select>
    </div>
    <div>
      <label class="ob-label" for="pa-tv">Design for TV shows</label>
      <select id="pa-tv" v-model="tv" class="ob-input">
        <option value="">simposter-main (default)</option>
        <option v-for="p in presets" :key="p.id" :value="p.id">{{ p.name || p.id }}</option>
      </select>
    </div>
    <div>
      <div class="ob-label">Addresses to paste into the other app</div>
      <div v-for="u in urls" :key="u.label" class="pa-url">
        <span>{{ u.label }}: <code>{{ u.value }}</code></span>
        <UiButton size="sm" @click="copyToClipboard(u.value)">Copy</UiButton>
      </div>
      <p class="ob-hint-text">{tmdb_id} is the TMDb id.<template v-if="key && !keyIsNew"> Replace YOUR_KEY with your key.</template></p>
    </div>
    <div v-if="error" class="ob-error" role="alert">{{ error }}</div>
  </div>
</template>

<style scoped src="./onboardingForm.css"></style>
<style scoped>
select.ob-input { appearance: auto; background: var(--surface-soft); }
.pa-url { display: flex; align-items: center; gap: var(--space-2); justify-content: space-between; font-size: var(--fs-small); color: var(--text-secondary); margin-bottom: 6px; }
.pa-url code { font-family: var(--font-mono); overflow-wrap: anywhere; }
</style>
