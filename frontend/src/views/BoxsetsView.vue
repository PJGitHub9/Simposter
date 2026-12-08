<script setup lang="ts">
// Boxsets page (Simposter v2 Phase 3): one per library. MediUX has no boxset
// search, so boxsets are found from a pasted link (a boxset, or a collection
// whose sets belong to boxsets). Boxsets applied here are listed below.
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import BoxsetWindow from '@/components/boxsets/BoxsetWindow.vue'
import {
  appliedBoxsets, findBoxsets,
  type AppliedBoxset, type CollectionFind, type LibraryRef,
} from '@/services/boxsets'

const route = useRoute()
const router = useRouter()

const library = computed<LibraryRef>(() => ({
  server_id: String(route.query.server || 'plex-1'),
  library_id: String(route.query.library || ''),
  media_type: route.name === 'tv-boxsets' ? 'tv' : 'movie',
}))

const link = ref('')
const finding = ref(false)
const findError = ref('')
const found = ref<CollectionFind | null>(null)
const applied = ref<AppliedBoxset[]>([])
const loadError = ref('')
const openId = ref<string | null>(null)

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

function appliedDate(iso: string) {
  const d = new Date(iso)
  return isNaN(d.getTime()) ? '' : d.toLocaleDateString()
}

watch(() => [route.query.library, route.query.server, route.name], () => { found.value = null; loadApplied() })

onMounted(() => {
  loadApplied()
  if (route.query.open) openId.value = String(route.query.open)
})
</script>

<template>
  <div class="view boxsets">
    <header class="bx-header">
      <h2 class="page-title">Boxsets</h2>
      <p class="bx-lead">A boxset is one MediUX creator's artwork for a whole series of titles, such as every Marvel film. Apply one and each title in this library gets its artwork and keeps it up to date.</p>
    </header>

    <form class="bx-find" @submit.prevent="find">
      <label for="bx-link" class="bx-label">Find a boxset</label>
      <div class="bx-find-row">
        <input id="bx-link" v-model="link" type="text" placeholder="Paste a MediUX boxset or collection link" autocomplete="off" />
        <button type="submit" class="bx-btn" :disabled="finding || !link.trim()">{{ finding ? 'Looking…' : 'Find' }}</button>
      </div>
      <p class="bx-hint">MediUX has no boxset search yet, so start from a link: a boxset (mediux.io/boxsets/…) or a collection (mediux.io/collections/…), which lists the boxsets its sets belong to.</p>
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

    <section class="bx-section">
      <h3>Applied to this library</h3>
      <p v-if="loadError" class="bx-hint bx-warn">{{ loadError }}</p>
      <p v-else-if="!applied.length" class="bx-hint">None yet. Find a boxset above and apply it.</p>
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

    <BoxsetWindow v-if="openId" :boxset-id="openId" :library="library" @close="closeWindow" @changed="loadApplied" />
  </div>
</template>

<style scoped>
.boxsets { display: flex; flex-direction: column; gap: 28px; max-width: 880px; }
.bx-lead { margin: 4px 0 0; color: var(--text-secondary); font-size: var(--fs-body); line-height: 1.5; max-width: 65ch; }
.bx-find { display: flex; flex-direction: column; gap: 8px; }
.bx-label { font-size: var(--fs-body); color: var(--text-primary); font-weight: 500; }
.bx-find-row { display: flex; gap: 8px; }
.bx-find-row input {
  flex: 1; min-width: 0; height: 36px; padding: 0 12px; border-radius: 6px;
  border: 1px solid var(--border); background: var(--surface-soft); color: var(--text-primary); font: inherit; font-size: var(--fs-body);
}
.bx-hint { margin: 0; color: var(--text-secondary); font-size: var(--fs-small); line-height: 1.5; max-width: 70ch; }
.bx-warn { color: #ff8a8a; }
.bx-btn {
  height: 36px; padding: 0 14px; border-radius: 6px; border: 1px solid var(--border);
  background: transparent; color: var(--text-primary); font: inherit; font-size: var(--fs-small); cursor: pointer; flex-shrink: 0;
}
.bx-btn:hover:not(:disabled) { border-color: var(--text-secondary); }
.bx-btn:disabled { opacity: 0.5; cursor: not-allowed; }
.bx-section h3 { margin: 0 0 10px; font-size: var(--fs-lead); font-weight: 600; color: var(--text-primary); }
.bx-list { list-style: none; margin: 0; padding: 0; }
.bx-list li {
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  padding: 10px 0; border-top: 1px solid var(--border);
}
.bx-list li:last-child { border-bottom: 1px solid var(--border); }
.bx-row-main { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.bx-row-title { color: var(--text-primary); font-size: var(--fs-body); }
.bx-row-meta { color: var(--text-secondary); font-size: var(--fs-small); }
</style>
