<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { PosterModeRule } from '@/stores/settings'
import { fetchRuleCounts, ruleMatchCounts } from '@/services/posterModes'
import { getApiBase } from '@/services/apiBase'

const props = defineProps<{
  groupId: string
  rules: PosterModeRule[]
  availableLabels: string[]
  // The group has a Plex library (Plex label rules can match).
  hasPlex: boolean
  // 'Radarr' / 'Sonarr': which app a tag rule reads for this group's media type.
  arrLabel: string
  // The linked Radarr/Sonarr instance, if any (tag rules can match).
  arrInstanceId?: string | null
  // v1.9.43: the plan of every title no rule matches; null = Simposter design.
  defaultMode?: PosterModeRule['mode'] | null
  // Labels or tags can match here (a Plex library or a linked Radarr/Sonarr).
  canRule?: boolean
}>()

const emit = defineEmits<{
  (e: 'update:rules', rules: PosterModeRule[]): void
  (e: 'update:defaultMode', mode: PosterModeRule['mode'] | null): void
}>()

const labelListId = computed(() => `pm-labels-${props.groupId}`)
const tagListId = computed(() => `pm-tags-${props.groupId}`)
const counts = computed(() => ruleMatchCounts.value[props.groupId] || [])
const knownTags = ref<string[]>([])

async function loadTags() {
  knownTags.value = []
  if (!props.arrInstanceId) return
  try {
    const res = await fetch(`${getApiBase()}/api/arr/${encodeURIComponent(props.arrInstanceId)}/tags`)
    if (res.ok) knownTags.value = (await res.json()).tags || []
  } catch {
    /* suggestions only */
  }
}
watch(() => props.arrInstanceId, loadTags, { immediate: true })

// Counts as of now (a scan may have matched titles since the last Save).
async function loadCounts() {
  const id = props.groupId
  if (!id) return
  const perRule = await fetchRuleCounts(id)
  if (perRule && props.groupId === id) ruleMatchCounts.value = { ...ruleMatchCounts.value, [id]: perRule }
}
watch(() => props.groupId, loadCounts, { immediate: true })

function update(i: number, patch: Partial<PosterModeRule>) {
  emit('update:rules', props.rules.map((r, idx) => (idx === i ? { ...r, ...patch } : r)))
}
function remove(i: number) {
  emit('update:rules', props.rules.filter((_, idx) => idx !== i))
}
function add() {
  const source: PosterModeRule['source'] = props.hasPlex || !props.arrInstanceId ? 'plex_label' : 'arr_tag'
  emit('update:rules', [...props.rules, { source, value: '', mode: 'overlay_only' }])
}
function sourceOf(rule: PosterModeRule): PosterModeRule['source'] {
  return rule.source || 'plex_label'
}
/** Why a rule can't match anything right now, or ''. */
function inactiveNote(rule: PosterModeRule): string {
  if (sourceOf(rule) === 'arr_tag' && !props.arrInstanceId) return `no ${props.arrLabel} linked`
  if (sourceOf(rule) === 'plex_label' && !props.hasPlex) return 'no Plex library in this group'
  return ''
}
</script>

<template>
  <div class="mode-rules">
    <span class="rules-title">Poster plan</span>
    <label class="rule-row">
      <span class="rules-help default-label">Every title</span>
      <select
        :value="defaultMode || ''"
        class="rule-select"
        aria-label="Poster plan for every title"
        @change="emit('update:defaultMode', (($event.target as HTMLSelectElement).value || null) as PosterModeRule['mode'] | null)"
      >
        <option value="">Simposter design</option>
        <option value="mediux">MediUX (auto pick)</option>
        <option value="mediux_overlay">MediUX (auto pick) + overlays</option>
        <option value="leave_alone">Keep server poster</option>
        <option value="overlay_only">Server poster + overlays</option>
      </select>
    </label>
    <span class="rules-help">
      <template v-if="defaultMode === 'mediux' || defaultMode === 'mediux_overlay'">
        Each title gets the poster of your best-ranked MediUX creator (Settings, Sources) that has it. If none of them does, the auto-generate preset above is used (auto-generate must be on) until one posts.
      </template>
      Rules below and plans set by hand in the editor or Batch Edit win over this. Saving it applies it to every title in the library, so with MediUX their posters are sent.
    </span>
    <template v-if="canRule !== false || rules.length">
    <span class="rules-title">Rules</span>
    <span class="rules-help">
      A title with the Plex label, or with the tag in the linked {{ arrLabel }}, gets that poster plan instead.
      "Keep server poster" wins over the others; a plan set by hand in the editor or Batch Edit wins over every rule.
      "+ overlays" draws a preset's overlays on that poster: the one picked for the title, else the overlay preset from the poster setup guide, else this group's auto-generate preset, else the preset last used on it.
    </span>
    <div v-for="(rule, i) in rules" :key="i" class="rule-row">
      <select
        :value="sourceOf(rule)"
        class="rule-select"
        @change="update(i, { source: ($event.target as HTMLSelectElement).value as PosterModeRule['source'] })"
      >
        <option v-if="hasPlex || sourceOf(rule) === 'plex_label'" value="plex_label">Plex label</option>
        <option v-if="arrInstanceId || sourceOf(rule) === 'arr_tag'" value="arr_tag">{{ arrLabel }} tag</option>
      </select>
      <input
        :value="rule.value"
        type="text"
        class="rule-input"
        :placeholder="sourceOf(rule) === 'arr_tag' ? 'tag' : 'label text'"
        :list="sourceOf(rule) === 'arr_tag' ? tagListId : labelListId"
        @input="update(i, { value: ($event.target as HTMLInputElement).value })"
      />
      <select
        :value="rule.mode"
        class="rule-select"
        @change="update(i, { mode: ($event.target as HTMLSelectElement).value as PosterModeRule['mode'] })"
      >
        <option value="mediux">MediUX (auto pick)</option>
        <option value="mediux_overlay">MediUX (auto pick) + overlays</option>
        <option value="leave_alone">Keep server poster</option>
        <option value="overlay_only">Server poster + overlays</option>
      </select>
      <span v-if="inactiveNote(rule)" class="rule-inactive">{{ inactiveNote(rule) }}</span>
      <span v-else-if="counts[i] != null" class="rule-count">{{ counts[i] }} title{{ counts[i] === 1 ? '' : 's' }} matched</span>
      <button type="button" class="rule-remove" title="Remove rule" @click="remove(i)">✕</button>
    </div>
    <datalist :id="labelListId">
      <option v-for="l in availableLabels" :key="l" :value="l" />
    </datalist>
    <datalist :id="tagListId">
      <option v-for="t in knownTags" :key="t" :value="t" />
    </datalist>
    <button type="button" class="rule-add" @click="add">+ Add rule</button>
    </template>
  </div>
</template>

<style scoped>
.mode-rules {
  margin-top: 14px;
  padding-top: 14px;
  border-top: 1px solid rgba(255, 255, 255, 0.05);
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.rules-title {
  font-weight: 500;
  font-size: var(--fs-small);
  color: var(--text-primary);
}

.rules-help {
  font-size: var(--fs-caption);
  color: var(--text-muted);
  line-height: 1.3;
}

.default-label {
  min-width: 80px;
}

.rule-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.rule-input,
.rule-select {
  padding: 6px 10px;
  border-radius: 6px;
  border: 1px solid var(--border);
  background: rgba(255, 255, 255, 0.04);
  color: inherit;
  font-size: var(--fs-small);
}

.rule-input {
  flex: 1 1 140px;
  min-width: 0;
}

.rule-count {
  font-size: var(--fs-meta);
  color: var(--accent);
}

.rule-inactive {
  font-size: var(--fs-meta);
  color: #fbbf24;
}

.rule-remove {
  padding: 4px 8px;
  border: 1px solid var(--border);
  border-radius: 6px;
  background: transparent;
  color: var(--text-muted);
  cursor: pointer;
}

.rule-remove:hover {
  color: #ff6b6b;
  border-color: rgba(255, 107, 107, 0.5);
}

.rule-add {
  align-self: flex-start;
  padding: 6px 12px;
  border: 1px solid var(--border);
  border-radius: 6px;
  background: rgba(61, 214, 183, 0.1);
  color: var(--accent);
  font-size: var(--fs-meta);
  cursor: pointer;
}
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .rule-count { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .rule-inactive { color: color-mix(in srgb, #fbbf24 55%, black); }
:root[data-theme='light'] .rule-remove:hover { color: color-mix(in srgb, #ff6b6b 55%, black); }
:root[data-theme='light'] .rule-add { color: color-mix(in srgb, var(--accent) 75%, black); }
</style>
