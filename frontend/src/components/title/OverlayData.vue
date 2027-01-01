<script setup lang="ts">
// "What your overlays see": the values overlay rules check for this title, and
// what each overlay draws or why it doesn't (GET /api/title-overlay-data).
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import SectionCard from '@/components/ui/SectionCard.vue'
import UiButton from '@/components/ui/UiButton.vue'
import { getApiBase } from '@/services/apiBase'
import { mediaServerLabel } from '@/services/mediaServerLabel'
import { useSettingsStore } from '@/stores/settings'
import type { CopyFacts } from './titleFacts'
import type { MovieInput } from '@/services/types'

interface Value { field: string; label: string; group: string; value: string; used: boolean; raw?: string; note?: string; warn?: boolean }
interface Overlay { id: string; name: string; layers: number; drawn: { label: string; value: string }[]; skipped: { label: string; why: string }[] }
interface Data { planned: boolean; change: string; values: Value[]; overlays: Overlay[] }

const props = defineProps<{ movie: MovieInput; facts: CopyFacts[]; /** The server picked for the whole tab. */ server: string; design?: { template_id: string; preset_id: string } | null }>()
defineEmits<{ (e: 'update:server', id: string): void }>()

const settings = useSettingsStore()
const copy = computed(() => props.facts.find(f => f.server_id === props.server)
  || props.facts.find(f => f.rating_key === String(props.movie.key)) || props.facts[0] || null)
const servers = computed(() => [...new Set(props.facts.map(f => f.server_id))])

const data = ref<Data | null>(null)
const error = ref('')
const loading = ref(false)
let seq = 0
async function load() {
  const c = copy.value
  if (!c) return
  const mine = ++seq
  loading.value = true
  error.value = ''
  try {
    const q = new URLSearchParams({ server_id: c.server_id, rating_key: c.rating_key, is_tv: String(props.movie.mediaType === 'tv-show') })
    if (props.design) { q.set('template_id', props.design.template_id); q.set('preset_id', props.design.preset_id) }
    const res = await fetch(`${getApiBase()}/api/title-overlay-data?${q}`)
    if (!res.ok) throw new Error(res.statusText || String(res.status))
    const d = await res.json()
    if (mine === seq) data.value = d
  } catch (e) {
    if (mine === seq) { data.value = null; error.value = (e as Error).message }
  } finally {
    if (mine === seq) loading.value = false
  }
}
watch(() => props.movie.key, () => { data.value = null })
// Another copy, a send, a check or another plan: read it again.
watch(() => JSON.stringify([copy.value, props.design?.template_id, props.design?.preset_id]), load, { immediate: true })
onBeforeUnmount(() => { seq++ })

const groups = computed(() => {
  const out: { name: string; rows: Value[] }[] = []
  for (const v of data.value?.values || []) {
    if (!v.value) continue
    const g = out.find(x => x.name === v.group)
    if (g) g.rows.push(v)
    else out.push({ name: v.group, rows: [v] })
  }
  return out
})
const WIDE = ['filepath', 'label', 'lists']
const anyUsed = computed(() => groups.value.some(g => g.rows.some(v => v.used)))
const missing = computed(() => (data.value?.values || []).filter(v => !v.value))
const drew = computed(() => (data.value?.overlays || []).filter(o => o.drawn.length))
const idle = computed(() => (data.value?.overlays || []).filter(o => !o.drawn.length))
// One reason for a whole overlay is said once.
const shared = (o: Overlay) => (o.skipped.length > 1 && o.skipped.every(s => s.why === o.skipped[0]!.why) ? o.skipped[0]!.why : '')
const whole = (why: string) => why.replace(/^the overlay '.*?' doesn't apply: /, '')
const tip = (v: Value) => [v.raw && `A rule compares: ${v.raw}`, v.note, v.used && 'Your overlays use this'].filter(Boolean).join('\n')
</script>

<template>
  <SectionCard v-if="facts.length" title="What your overlays see">
    <template #actions>
      <div v-if="servers.length > 1" class="od-servers" role="group" aria-label="Server">
        <button v-for="s in servers" :key="s" type="button" :aria-pressed="copy?.server_id === s" :class="{ on: copy?.server_id === s }" @click="$emit('update:server', s)">{{ mediaServerLabel(s, settings.mediaServers.value) }}</button>
      </div>
    </template>
    <LoadingBlock v-if="!data && loading" label="Loading the overlay values" :count="4" />
    <p v-else-if="error" class="od-note">Couldn't load it: {{ error }} <UiButton size="sm" @click="load">Try again</UiButton></p>
    <div v-else-if="data" class="od" :class="{ busy: loading }" :aria-busy="loading">
      <p v-if="data.change" class="od-change" role="status"><strong>The next overlay check redraws it:</strong> {{ data.change }}</p>

      <section>
        <h3>{{ data.planned ? 'Overlays it would get' : 'Overlays' }}</h3>
        <p v-if="!data.overlays.length" class="od-note">No overlays on this poster.</p>
        <div v-else class="od-rows">
          <p v-if="!drew.length" class="od-note od-none">None of them {{ data.planned ? 'would draw' : 'draws' }} anything on this title.</p>
          <details v-for="o in drew" :key="o.id">
            <summary><span class="od-tick" aria-hidden="true">✓</span><strong>{{ o.name }}</strong>
              <span class="od-chips"><span v-for="(d, i) in o.drawn" :key="i" class="od-chip">{{ d.label }}<b v-if="d.value">{{ d.value }}</b></span></span></summary>
            <ul v-if="o.skipped.length"><li v-for="(s, i) in o.skipped" :key="i"><strong>{{ s.label }}</strong> not drawn: {{ s.why }}</li></ul>
            <p v-else class="od-note od-in">Every layer is drawn.</p>
          </details>
          <details v-if="idle.length">
            <summary><span class="od-dash" aria-hidden="true">–</span><span class="od-span">{{ idle.length }} {{ idle.length === 1 ? 'overlay draws' : 'overlays draw' }} nothing here, and why</span></summary>
            <div class="od-rows od-sub">
              <details v-for="o in idle" :key="o.id" :class="{ flat: !o.layers || shared(o) }">
                <summary><strong>{{ o.name }}</strong><span class="od-why">{{ !o.layers ? 'It has no layers' : shared(o) ? whole(shared(o)) : `${o.layers} ${o.layers === 1 ? 'layer' : 'layers'}, no rule matches` }}</span></summary>
                <ul v-if="!shared(o)"><li v-for="(s, i) in o.skipped" :key="i"><strong>{{ s.label }}</strong>: {{ s.why }}</li></ul>
              </details>
            </div>
          </details>
        </div>
      </section>

      <section v-for="(g, n) in groups" :key="g.name">
        <h3>{{ g.name }}<span v-if="n === 0 && anyUsed" class="od-legend"><i aria-hidden="true"></i>used by your overlays</span></h3>
        <dl class="od-grid">
          <div v-for="v in g.rows" :key="v.label" :class="{ used: v.used, wide: WIDE.includes(v.field) }" :title="tip(v)">
            <dt>{{ v.label }}<span v-if="v.used" class="sr-only"> (used by your overlays)</span></dt>
            <dd>{{ v.value }}<small v-if="v.warn">{{ v.note }}</small></dd>
          </div>
        </dl>
      </section>

      <div v-if="missing.length" class="od-rows">
        <details>
          <summary><span class="od-dash" aria-hidden="true">–</span><span class="od-span">Used, but this title has none: {{ missing.map(v => v.label).join(', ') }}</span></summary>
          <ul><li v-for="v in missing" :key="v.label"><strong>{{ v.label }}</strong>{{ v.note ? `: ${v.note}` : '' }}</li></ul>
        </details>
      </div>
    </div>
  </SectionCard>
</template>

<style scoped>
.od { container-type: inline-size; display: flex; flex-direction: column; gap: var(--space-4); transition: opacity 0.15s; }
.sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }
.od.busy { opacity: 0.6; }
.od h3 { display: flex; align-items: center; justify-content: space-between; margin: 0 0 var(--space-2); font-size: var(--fs-small); font-weight: 600; color: var(--text-secondary); }
.od-note { margin: 0; font-size: var(--fs-small); color: var(--text-secondary); line-height: 1.5; }
.od-change { margin: 0; padding: var(--space-2) var(--space-3); border-radius: var(--radius-md); font-size: var(--fs-small); line-height: 1.5; border: 1px solid color-mix(in srgb, var(--warning) 40%, var(--border)); background: color-mix(in srgb, var(--warning) 8%, var(--surface)); }

/* Values: same-size boxes on one grid, so every group's columns line up. */
.od-grid { margin: 0; display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: var(--space-2); }
.od-grid > div { position: relative; min-width: 0; padding: var(--space-2) var(--space-3); border: 1px solid var(--border); border-radius: var(--radius-md); background: var(--surface-soft); }
.od-grid > .wide { grid-column: 1 / -1; }
.od-grid dt { padding-right: 10px; font-size: var(--fs-meta); color: var(--text-secondary); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.od-grid dd { margin: 2px 0 0; font-size: var(--fs-small); font-weight: 600; color: var(--text-primary); overflow-wrap: anywhere; }
.od-grid .wide dd { font-weight: 400; }
.od-grid dd small { display: block; margin-top: 2px; font-size: var(--fs-meta); font-weight: 400; color: var(--warning); }
.od-grid .used { border-color: color-mix(in srgb, var(--accent) 45%, var(--border)); }
.od-grid .used::after, .od-legend i { content: ''; width: 6px; height: 6px; border-radius: 50%; background: var(--accent); }
.od-grid .used::after { position: absolute; top: 12px; right: 10px; }
.od-legend { display: inline-flex; align-items: center; gap: 6px; font-size: var(--fs-meta); font-weight: 400; }
@container (min-width: 380px) { .od-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); } }

@container (min-width: 700px) { .od-grid { grid-template-columns: repeat(6, minmax(0, 1fr)); } }

/* Overlays: mark, name, what it draws, arrow, in the same columns on every row. */
.od-rows { border: 1px solid var(--border); border-radius: var(--radius-md); overflow: hidden; }
.od-rows > * + * { border-top: 1px solid var(--border); }
.od-none { padding: var(--space-2) var(--space-3); }
.od summary { display: grid; grid-template-columns: 14px minmax(0, 150px) minmax(0, 1fr) 12px; align-items: center; gap: var(--space-2); min-height: 40px; padding: 6px var(--space-3); cursor: pointer; list-style: none; font-size: var(--fs-small); color: var(--text-primary); }
.od summary::-webkit-details-marker { display: none; }
.od summary:hover { background: var(--surface-soft); }
.od summary::after { content: ''; grid-column: -2; grid-row: 1; justify-self: end; width: 6px; height: 6px; border-right: 2px solid var(--text-secondary); border-bottom: 2px solid var(--text-secondary); transform: rotate(-45deg); transition: transform 0.15s; }
.od details[open] > summary::after { transform: rotate(45deg); }
.od summary strong { font-weight: 600; overflow-wrap: anywhere; }
.od-tick { color: var(--success); }
.od-dash { color: var(--text-secondary); text-align: center; }
.od-span { grid-column: 2 / 4; }
.od-chips { display: flex; flex-wrap: wrap; gap: 4px; min-width: 0; }
.od-chip { max-width: 100%; padding: 1px 8px; border-radius: 999px; background: var(--surface-strong); font-size: var(--fs-meta); color: var(--text-secondary); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.od-chip b { margin-left: 5px; color: var(--text-primary); }
.od-why { color: var(--text-secondary); overflow-wrap: anywhere; }
.od-sub { border-width: 1px 0 0; border-radius: 0; }
.od-sub summary { grid-template-columns: minmax(0, 150px) minmax(0, 1fr) 12px; padding-left: calc(var(--space-3) + 14px + var(--space-2)); }
.od-sub .flat > summary { cursor: default; }
.od-sub .flat > summary::after { visibility: hidden; }
.od ul, .od-in { margin: 0; padding: 0 var(--space-3) var(--space-3) calc(var(--space-3) + 14px + var(--space-2)); }
.od ul { list-style: none; display: flex; flex-direction: column; gap: 4px; max-height: 320px; overflow: auto; font-size: var(--fs-small); line-height: 1.5; color: var(--text-secondary); }
.od li { overflow-wrap: anywhere; }
.od li strong { color: var(--text-primary); font-weight: 600; }
@container (max-width: 419px) {
  .od summary { grid-template-columns: 14px minmax(0, 1fr) 12px; min-height: 44px; }
  .od-span { grid-column: 2; }
  .od-chips { grid-column: 2; }
  .od-sub summary { grid-template-columns: minmax(0, 1fr) 12px; }
  .od-sub .od-why { grid-column: 1; }
}
.od-servers { display: flex; border: 1px solid var(--border); border-radius: var(--radius-md); overflow: hidden; }
.od-servers button { min-height: 32px; padding: 0 var(--space-3); border: 0; background: transparent; color: var(--text-secondary); font: inherit; font-size: var(--fs-small); cursor: pointer; }
.od-servers button + button { border-left: 1px solid var(--border); }
.od-servers button.on { background: color-mix(in srgb, var(--accent) 16%, transparent); color: var(--text-primary); font-weight: 600; }
@media (max-width: 560px) { .od-servers button { min-height: 44px; } }
</style>
