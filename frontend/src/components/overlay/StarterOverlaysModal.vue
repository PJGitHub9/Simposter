<script setup lang="ts">
// Ready-made overlays, listed from the simposter-assets repo (bundled copies as
// the fallback; backend/api/overlay_starters.py). Adding one downloads
// its images from the creator's repo into "Your images" (backend/api/overlay_starters.py).
import { computed, onMounted, ref } from 'vue'
import { getApiBase } from '@/services/apiBase'

interface Starter {
  id: string
  name: string
  description: string
  credit: { author?: string; url?: string }
  layers: number
  installed: boolean
  needs_version: string | null
  source: string | null
  group?: string
}
interface Group { id: string; name: string }

const emit = defineEmits<{ close: []; added: [configId: string] }>()
const apiBase = getApiBase()
const starters = ref<Starter[]>([])
// v2.1.1-beta.7: starters come in groups (Ratings, Awards...), with a filter.
const groups = ref<Group[]>([])
const groupFilter = ref<string>('all')
const shownGroups = computed(() => groups.value
  .map(g => ({ ...g, items: starters.value.filter(s => (s.group || 'other') === g.id) }))
  .filter(g => g.items.length && (groupFilter.value === 'all' || groupFilter.value === g.id)))
const loading = ref(true)
const busy = ref<string | null>(null)
const message = ref<{ id: string; ok: boolean; text: string } | null>(null)

const load = async (refresh = false) => {
  loading.value = true
  try {
    const res = await fetch(`${apiBase}/api/overlay-starters${refresh ? '?refresh=true' : ''}`)
    if (res.ok) {
      const data = await res.json()
      starters.value = data.starters || []
      groups.value = data.groups?.length ? data.groups : [{ id: 'other', name: 'Other' }]
      if (groupFilter.value !== 'all' && !starters.value.some(s => (s.group || 'other') === groupFilter.value)) groupFilter.value = 'all'
    }
  } finally {
    loading.value = false
  }
}

const add = async (s: Starter) => {
  if (s.installed && !confirm(`Replace "${s.name}" with the latest shipped version? Any changes you made to it (layers, rules, notes) are lost. Presets that use it stay linked.`)) return
  busy.value = s.id
  message.value = null
  try {
    const res = await fetch(`${apiBase}/api/overlay-starters/${encodeURIComponent(s.id)}/install${s.installed ? '?replace=true' : ''}`, { method: 'POST' })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`)
    const missing = (data.missing || []).length
    message.value = {
      id: s.id, ok: missing === 0,
      text: missing ? `Added, but ${missing} image(s) couldn't be downloaded.` : `Added with ${data.images} image(s).`,
    }
    s.installed = true
    emit('added', data.config_id)
  } catch (e: any) {
    message.value = { id: s.id, ok: false, text: e.message || String(e) }
  } finally {
    busy.value = null
  }
}

onMounted(() => load())
</script>

<template>
  <Teleport to="body">
    <div class="so-backdrop" @click.self="emit('close')">
      <div class="so-modal" role="dialog" aria-label="Starter overlays">
        <div class="so-head">
          <h3>Starter overlays</h3>
          <span class="so-head-actions">
            <button type="button" class="so-link" :disabled="loading" title="Look for new or updated starter overlays" @click="load(true)">Check for new</button>
            <button type="button" class="so-close" title="Close" @click="emit('close')">✕</button>
          </span>
        </div>
        <p class="so-intro">
          Ready-made overlays shared by their creators. Adding one downloads its images into Your images.
          After adding, tick it in a preset (poster editor → Extras → Overlays) to use it.
        </p>
        <div v-if="loading" class="so-empty">Loading...</div>
        <div v-else-if="!starters.length" class="so-empty">No starter overlays available.</div>
        <div v-if="!loading && shownGroups.length" class="so-chips" role="tablist" aria-label="Starter overlay groups">
          <button type="button" class="so-chip" :class="{ on: groupFilter === 'all' }" @click="groupFilter = 'all'">All</button>
          <button v-for="g in groups.filter(g => starters.some(s => (s.group || 'other') === g.id))" :key="g.id" type="button"
            class="so-chip" :class="{ on: groupFilter === g.id }" @click="groupFilter = g.id">{{ g.name }}</button>
        </div>
        <template v-for="g in shownGroups" :key="g.id">
        <div v-if="!loading" class="so-group">{{ g.name }}</div>
        <div v-for="s in g.items" :key="s.id" class="so-item">
          <div class="so-info">
            <div class="so-name">{{ s.name }} <span v-if="s.installed" class="so-added">Added</span></div>
            <div class="so-desc">{{ s.description }}</div>
            <div class="so-meta">
              {{ s.layers }} layer{{ s.layers === 1 ? '' : 's' }}
              <template v-if="s.credit.author"> · by
                <a v-if="s.credit.url" :href="s.credit.url" target="_blank" rel="noopener noreferrer">{{ s.credit.author }}</a>
                <template v-else>{{ s.credit.author }}</template>
              </template>
            </div>
            <div v-if="s.needs_version" class="so-msg bad">Needs Simposter {{ s.needs_version }} or newer.</div>
            <div v-if="message?.id === s.id" class="so-msg" :class="{ bad: !message.ok }">{{ message.text }}</div>
          </div>
          <button type="button" class="so-btn" :disabled="busy !== null || !!s.needs_version" @click="add(s)">
            {{ busy === s.id ? 'Adding...' : s.installed ? 'Replace' : 'Add' }}
          </button>
        </div>
        </template>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.so-backdrop { position: fixed; inset: 0; background: rgba(0, 0, 0, 0.6); display: flex; align-items: center; justify-content: center; z-index: 1100; padding: 1rem; }
.so-modal { width: min(620px, 100%); max-height: 85vh; overflow-y: auto; background: var(--surface, #1a1f2e); border: 1px solid var(--border, #2a2f3e); border-radius: 12px; padding: 1.1rem 1.25rem; }
.so-head { display: flex; justify-content: space-between; align-items: center; }
.so-head h3 { margin: 0; font-size: var(--fs-lead); color: var(--text-primary, #fff); }
.so-head-actions { display: inline-flex; align-items: center; gap: 0.75rem; }
.so-link { background: none; border: none; padding: 0; color: var(--accent, #3dd6b7); font-size: var(--fs-meta); cursor: pointer; }
.so-link:disabled { opacity: 0.5; cursor: default; }
.so-close { background: none; border: none; color: var(--text-secondary, #8b95a7); font-size: var(--fs-lead); cursor: pointer; }
.so-intro { margin: 0.5rem 0 0.9rem; font-size: var(--fs-small); color: var(--text-secondary, #9aa4b2); line-height: 1.45; }
.so-empty { padding: 1rem 0; font-size: var(--fs-body); color: var(--text-secondary, #8b95a7); }
.so-chips { display: flex; flex-wrap: wrap; gap: 0.4rem; margin-bottom: 0.4rem; }
.so-chip { padding: 0.2rem 0.65rem; border-radius: 999px; border: 1px solid var(--border, #2a2f3e); background: transparent; color: var(--text-secondary, #9aa4b2); font-size: var(--fs-meta); cursor: pointer; }
.so-chip.on { border-color: rgba(61, 214, 183, 0.55); background: rgba(61, 214, 183, 0.12); color: var(--accent, #3dd6b7); }
.so-group { margin-top: 0.9rem; font-size: var(--fs-caption); font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase; color: var(--text-secondary, #8b95a7); }
.so-item { display: flex; gap: 1rem; align-items: flex-start; padding: 0.8rem 0; border-top: 1px solid var(--border, #2a2f3e); }
.so-info { flex: 1; min-width: 0; }
.so-name { font-weight: 600; color: var(--text-primary, #fff); font-size: var(--fs-body); }
.so-added { margin-left: 0.35rem; padding: 0.05rem 0.45rem; border-radius: 999px; font-size: var(--fs-caption); font-weight: 700; text-transform: uppercase; color: var(--accent, #3dd6b7); background: rgba(61, 214, 183, 0.12); }
.so-desc { margin-top: 0.2rem; font-size: var(--fs-small); color: var(--text-secondary, #9aa4b2); }
.so-meta { margin-top: 0.25rem; font-size: var(--fs-meta); color: var(--text-secondary, #8b95a7); }
.so-meta a { color: var(--accent, #3dd6b7); }
.so-msg { margin-top: 0.35rem; font-size: var(--fs-meta); color: var(--accent, #3dd6b7); }
.so-msg.bad { color: #f87171; }
.so-btn { flex-shrink: 0; padding: 0.4rem 0.95rem; border-radius: 6px; border: 1px solid rgba(61, 214, 183, 0.45); background: rgba(61, 214, 183, 0.12); color: var(--accent, #3dd6b7); font-weight: 600; cursor: pointer; }
.so-btn:disabled { opacity: 0.5; cursor: default; }
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .so-link { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .so-added { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .so-meta a { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .so-msg { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .so-msg.bad { color: color-mix(in srgb, #f87171 55%, black); }
:root[data-theme='light'] .so-chip.on { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .so-btn { color: color-mix(in srgb, var(--accent) 75%, black); }
</style>
