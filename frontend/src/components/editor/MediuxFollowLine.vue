<script setup lang="ts">
// "Following <creator>'s set · Stop" under the current poster, and (movies)
// a button to send the picked MediUX poster's set and follow it. The full
// title window comes in Simposter v2 Phase 2.
import { computed, ref, watch } from 'vue'
import type { MovieInput } from '@/services/types'
import { getFollows, importAndFollow, importSummary, stopFollowing, type FollowRow, type FollowTitle } from '@/services/mediuxFollow'

const props = defineProps<{
  movie: MovieInput
  /** The MediUX poster picked in the editor, if any. */
  picked?: { mediux_set_id?: string; mediux_creator?: string } | null
  /** Bumped by the editor after a send: re-read (a hand-made send stops following). */
  refresh?: number
}>()
const emit = defineEmits<{ (e: 'imported'): void }>()

const rows = ref<FollowRow[]>([])
const busy = ref(false)
const message = ref('')
const failed = ref(false)
let seq = 0

const title = computed<FollowTitle | null>(() => {
  const m = props.movie
  if (m.apiMode || m.mediaType === 'collection' || m.library_id == null || (!m.tmdb_id && !m.tvdb_id)) return null
  return {
    server_id: m.server_id || 'plex-1',
    library_id: String(m.library_id),
    media_type: m.mediaType === 'tv-show' ? 'tv' : 'movie',
    tmdb_id: m.tmdb_id ? Number(m.tmdb_id) : null,
    tvdb_id: m.tvdb_id ? Number(m.tvdb_id) : null,
  }
})
const posterRow = computed(() => rows.value.find(r => r.piece === 'poster' && r.season_index === -1))
const following = computed(() => posterRow.value?.status === 'following')
const canImport = computed(() =>
  !!title.value && !!title.value.tmdb_id && title.value.media_type === 'movie' && !!props.picked?.mediux_set_id)
const pickedIsFollowed = computed(() =>
  following.value && String(posterRow.value?.set_id) === String(props.picked?.mediux_set_id))

async function load() {
  const s = ++seq
  rows.value = []
  if (!title.value) return
  try {
    const got = await getFollows(title.value)
    if (s === seq) rows.value = got
  } catch {
    /* no tag */
  }
}

async function stop() {
  if (!title.value || busy.value) return
  busy.value = true
  message.value = ''
  try {
    await stopFollowing(title.value, 'poster', null)
    await load()
  } catch (e) {
    failed.value = true
    message.value = `Couldn't stop following: ${(e as Error).message}`
  } finally {
    busy.value = false
  }
}

async function follow() {
  if (!title.value || !props.picked?.mediux_set_id || busy.value) return
  busy.value = true
  message.value = ''
  failed.value = false
  try {
    const r = await importAndFollow(title.value, props.picked.mediux_set_id, ['poster', 'logo', 'backdrop'])
    failed.value = r.status === 'error'
    message.value = importSummary(r)
    await load()
    if (r.sent.length) emit('imported')
  } catch (e) {
    failed.value = true
    message.value = `Couldn't use this set: ${(e as Error).message}`
  } finally {
    busy.value = false
  }
}

watch(() => props.movie.key, () => { message.value = ''; load() }, { immediate: true })
watch(() => props.refresh, () => { message.value = ''; load() })
</script>

<template>
  <div v-if="title && (following || canImport || message)" class="mediux-follow-line">
    <span v-if="following" class="mf-tag" :title="posterRow?.with_overlays ? 'With overlays from the auto-generate preset (Settings → Libraries) on top' : 'Sent as it is'">
      Following {{ posterRow?.creator || 'a creator' }}'s set
      <span class="mf-sep">·</span>
      <button type="button" class="mf-stop" :disabled="busy" @click="stop">Stop</button>
    </span>
    <button v-if="canImport && !pickedIsFollowed" type="button" class="mf-follow" :disabled="busy"
      :title="`Send ${picked?.mediux_creator || 'this creator'}'s poster, logo and backdrop to every server, then keep them up to date`"
      @click="follow">
      {{ busy ? 'Sending…' : 'Use this set and follow it' }}
    </button>
    <p v-if="message" class="mf-msg" :class="{ 'mf-err': failed }">{{ message }}</p>
  </div>
</template>

<style scoped>
.mediux-follow-line {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 6px;
  margin: 10px 0 4px;
  font-size: var(--fs-meta);
  color: var(--muted);
}

.mf-tag {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 3px 8px;
  border-radius: 999px;
  border: 1px solid var(--border);
  color: var(--text-primary);
}

.mf-sep {
  color: var(--muted);
}

.mf-stop {
  background: none;
  border: none;
  padding: 0;
  color: var(--accent);
  cursor: pointer;
  font-size: var(--fs-meta);
}

.mf-stop:disabled,
.mf-follow:disabled {
  opacity: 0.6;
  cursor: default;
}

.mf-follow {
  padding: 5px 10px;
  border-radius: 6px;
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--text-primary);
  cursor: pointer;
  font-size: var(--fs-meta);
}

.mf-msg {
  margin: 0;
  max-width: 260px;
}

.mf-err {
  color: #ff4757;
}
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .mf-stop { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .mf-err { color: color-mix(in srgb, #ff4757 55%, black); }
</style>
