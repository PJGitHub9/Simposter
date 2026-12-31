<script setup lang="ts">
// v2.3.0-beta.12: under a list of overlays, which of them cover each other and
// which show nothing on a title (GET /api/overlay-check). Says nothing when
// all is well.
import { computed, ref, watch } from 'vue'
import { getApiBase } from '@/services/apiBase'

const props = defineProps<{ ids: string[]
  /** The title to check on; none: the newest one, and only overlaps are said. */
  titleKey?: string
  /** The library is still being read: a title's values can still come in. */
  reading?: boolean }>()

type Check = { title: string; nothing: { id: string; name: string }[]; overlaps: { a: string; b: string; a_name: string; b_name: string; where: string }[] }
const out = ref<Check | null>(null)
let no = 0
watch(() => [props.ids.join(','), props.titleKey, props.reading] as const, async ([ids, key]) => {
  const n = ++no
  if (!ids) { out.value = null; return }
  try {
    const res = await fetch(`${getApiBase()}/api/overlay-check?ids=${encodeURIComponent(ids)}${key ? `&rating_key=${encodeURIComponent(key)}` : ''}`)
    const d = res.ok ? await res.json() : null
    if (n === no) out.value = d
  } catch { if (n === no) out.value = null }
}, { immediate: true })

const overlaps = computed(() => out.value?.overlaps || [])
const nothing = computed(() => (props.titleKey ? (out.value?.nothing || []).map(o => o.name) : []))
</script>

<template>
  <div v-if="overlaps.length || nothing.length" class="ocn" role="status">
    <p v-for="o in overlaps.slice(0, 3)" :key="o.a + o.b" class="warn"><strong>{{ o.a_name }}</strong> and <strong>{{ o.b_name }}</strong> cover each other ({{ o.where }}). Use one of them, or move one in Overlays.</p>
    <p v-if="overlaps.length > 3" class="warn">And {{ overlaps.length - 3 }} more pairs cover each other.</p>
    <p v-if="nothing.length"><strong>{{ nothing.join(', ') }}</strong> {{ nothing.length === 1 ? 'has' : 'have' }} nothing to show on {{ out!.title }}<template v-if="reading"> yet. Your library is still being read.</template><template v-else>. Other titles may get {{ nothing.length === 1 ? 'it' : 'them' }}.</template></p>
  </div>
</template>

<style scoped>
.ocn { display: flex; flex-direction: column; gap: var(--space-2); margin-top: var(--space-2); }
p { margin: 0; padding: var(--space-2) var(--space-3); border-radius: var(--radius-md); border: 1px solid var(--border); font-size: var(--fs-small); line-height: 1.45; color: var(--text-secondary); }
strong { color: var(--text-primary); font-weight: 600; }
.warn { border-color: color-mix(in srgb, var(--warning, #fbbf24) 45%, transparent); background: color-mix(in srgb, var(--warning, #fbbf24) 10%, transparent); color: var(--text-primary); }
</style>
