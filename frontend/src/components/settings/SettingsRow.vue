<script setup lang="ts">
// One setting: label, help and control. The search box is built from these rows.
import { computed, inject, onBeforeUnmount, ref, useId, watchEffect } from 'vue'
import SettingRow from '@/components/ui/SettingRow.vue'
import { CARD_KEY, REVEAL_EVENT, showAdvanced } from './rows'

const props = defineProps<{
  label: string
  help?: string
  /** Long explanation, folded under "More about this" (or use the `more` slot). */
  more?: string
  /** Only shown with "Show advanced" on, unless changed from the default. */
  advanced?: boolean
  changed?: boolean
  /** The control takes the full width under the text. */
  wide?: boolean
  /** Set when the control is not one labellable field. */
  group?: boolean
}>()

// A row says one sentence; the rest is a click away.
const parts = computed(() => {
  const h = props.help || ''
  const m = h.length > 90 ? /^.{25,}?[.!?](?=\s+[A-Z"'])/.exec(h) : null
  return m ? { first: m[0], rest: h.slice(m[0].length).trim() } : { first: h, rest: '' }
})

const uid = useId()
const revealed = ref(false)
const hidden = computed(() => !!props.advanced && !showAdvanced.value && !props.changed && !revealed.value)

const card = inject(CARD_KEY, null)
watchEffect(() => card?.set(uid, hidden.value))
onBeforeUnmount(() => card?.drop(uid))

const root = ref<HTMLElement | null>(null)
const onReveal = () => { revealed.value = true }
watchEffect(() => root.value?.addEventListener(REVEAL_EVENT, onReveal))
</script>

<template>
  <div v-show="!hidden" ref="root" class="sr" :class="{ 'sr-wide': wide }" :data-setting="label">
    <SettingRow :label="label" :for-id="group ? undefined : `${uid}-c`">
      <template v-if="advanced" #tag>
        <span class="sr-tag" :class="{ changed }">{{ changed ? 'Advanced · changed' : 'Advanced' }}</span>
      </template>
      <template v-if="help || $slots.help || more || $slots.more" #help>
        <span class="sr-help"><slot name="help">{{ parts.first }}</slot></span>
        <details v-if="more || $slots.more || parts.rest" class="sr-more">
          <summary>More</summary>
          <span v-if="parts.rest">{{ parts.rest }}</span>
          <span v-if="more || $slots.more"><slot name="more">{{ more }}</slot></span>
        </details>
      </template>
      <slot :id="`${uid}-c`" />
    </SettingRow>
    <div v-if="$slots.below" class="sr-below"><slot name="below" :id="`${uid}-c`" /></div>
  </div>
</template>

<style scoped>
.sr + .sr { border-top: 1px solid var(--border); }
.sr :deep(.ui-setting-text) { flex: 1 1 260px; }
.sr :deep(.ui-setting-label) { flex-wrap: wrap; margin: 0; }
.sr :deep(.ui-setting-control) { flex: 0 1 320px; min-width: 0; display: flex; flex-wrap: wrap; align-items: center; justify-content: flex-end; gap: var(--space-2); }
.sr-wide :deep(.ui-setting) { flex-direction: column; align-items: stretch; gap: var(--space-3); }
.sr-wide :deep(.ui-setting-text) { flex: none; }
.sr-wide :deep(.ui-setting-control) { flex: none; justify-content: flex-start; }
.sr-tag { font-size: var(--fs-caption); font-weight: 500; padding: 1px 8px; border-radius: 999px; color: var(--text-tertiary); border: 1px solid var(--border); }
.sr-tag.changed { color: var(--info); border-color: color-mix(in srgb, var(--info) 45%, transparent); }
.sr-more { margin-top: 2px; }
.sr-more summary { cursor: pointer; color: var(--text-tertiary); width: fit-content; }
.sr-more span { display: block; margin-top: 4px; }
.sr-below { padding: 0 0 var(--space-3); display: flex; flex-direction: column; gap: var(--space-2); }
.sr-below:empty { display: none; }
@media (max-width: 640px) {
  .sr :deep(.ui-setting-text), .sr :deep(.ui-setting-control) { flex: none; }
  .sr :deep(.ui-setting-control) { justify-content: flex-start; }
  /* A lone switch stays beside its label. */
  .sr:not(.sr-wide) :deep(.ui-setting:has(> .ui-setting-control > input[type='checkbox']:only-child)) { flex-direction: row; align-items: center; gap: var(--space-4); }
  .sr:not(.sr-wide) :deep(.ui-setting:has(> .ui-setting-control > input[type='checkbox']:only-child) > .ui-setting-text) { flex: 1 1 0; }
}
</style>
