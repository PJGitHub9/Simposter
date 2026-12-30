<script setup lang="ts">
import { computed } from 'vue'

// What the preview shows for a MediUX first title (v1.9.33): the poster
// MediUX sends, or why it shows the editor's own render instead.
const props = defineProps<{
  info: {
    status: string; creator?: string; rank?: number; set_title?: string; reason?: string
    preset_name?: string; overlays?: boolean; kept_by_hand?: boolean; pending?: boolean
    overlay_preset?: { template_id: string; preset_id: string; preset_name: string; source: string; source_text?: string } | null
  } | null
  own: boolean
  busy: boolean
  season?: string
  // MediUX first with overlays: the preset picked in the editor, offered as the overlays to use.
  withOverlays?: boolean
  editorPreset?: { template_id: string; preset_id: string } | null
  choosing?: boolean
  applying?: boolean
}>()
const emit = defineEmits<{ (e: 'own', own: boolean): void; (e: 'use-overlays'): void; (e: 'apply'): void }>()
// Set in the editor, not applied yet. With a MediUX poster showing, the Send
// button is already "Apply MediUX first now"; otherwise the note offers it.
const offerApply = computed(() => !props.own && !!props.info?.pending && props.info?.status !== 'mediux')

const ov = computed(() => props.info?.overlay_preset || null)
// Offer the editor's preset when it isn't the one already used.
const offerEditor = computed(() => {
  const ep = props.editorPreset
  if (!props.withOverlays || props.own || !ep?.preset_id || props.info?.status !== 'mediux') return false
  return !(ov.value && ov.value.preset_id === ep.preset_id && ov.value.template_id === ep.template_id)
})

const piece = computed(() => props.season || 'this poster')

const text = computed(() => {
  const i = props.info
  if (props.own) {
    return 'Your own design. Sending it pauses MediUX for this title until you set its poster plan to MediUX again.'
  }
  if (!i) return props.busy ? 'Looking up your ranked MediUX creators...' : ''
  if (i.status === 'mediux') {
    const from = `${i.creator}${i.rank ? ` (#${i.rank} in your ranking)` : ''}`
    const set = i.set_title ? `, from the set "${i.set_title}"` : ''
    let t = `${i.pending ? 'Not sent yet. ' : ''}MediUX sends ${piece.value} from ${from}${set}`
    if (props.withOverlays) {
      t += ov.value
        ? `, with the overlays of the ${ov.value.preset_name} design (${ov.value.source_text || ov.value.source}).`
        : '. No overlays: none of this title\'s designs has any. Use the editor\'s design, or pick a design with overlays in Settings → Library groups.'
    } else {
      t += '.'
    }
    if (i.kept_by_hand) t += ' You sent this one by hand, so MediUX leaves it alone until you set its poster plan to MediUX again.'
    if (i.pending) t += ' Click Apply MediUX now to send it.'
    return t
  }
  if (i.status === 'template') {
    if (!i.preset_name) {
      return 'No MediUX poster yet, and no design to fall back on. Pick one in Settings → Library groups.'
    }
    return `${i.pending ? 'Not applied yet. ' : ''}No MediUX poster yet. Using ${i.preset_name} until one appears.`
  }
  if (i.status === 'off') return 'MediUX is off in Settings → Artwork sources, so this poster stays as it is.'
  if (i.status === 'unavailable') return "Can't reach MediUX right now."
  return i.reason || "Can't reach MediUX right now."
})
const canSwitch = computed(() => props.own || props.info?.status === 'mediux')
</script>

<template>
  <div v-if="text" class="mx-first-banner" :class="{ own, warn: withOverlays && !own && info?.status === 'mediux' && !ov }">
    <span>{{ text }}</span>
    <button v-if="offerEditor" type="button" class="banner-btn" :disabled="choosing"
      title="Draw the overlays saved in the editor's selected design on this title's MediUX posters, and send them again"
      @click="emit('use-overlays')">
      {{ choosing ? 'Saving...' : `Use ${editorPreset?.preset_id} overlays` }}
    </button>
    <button v-if="offerApply" type="button" class="banner-btn" :disabled="applying" @click="emit('apply')">
      {{ applying ? 'Starting...' : 'Apply MediUX now' }}
    </button>
    <button v-if="canSwitch" type="button" class="banner-btn" @click="emit('own', !own)">
      {{ own ? 'Show what MediUX sends' : 'Preview my own render' }}
    </button>
  </div>
</template>

<style scoped>
.mx-first-banner {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 12px;
  margin: 0 0 10px;
  padding: 8px 12px;
  border-radius: 8px;
  border: 1px solid color-mix(in srgb, #a78bfa 45%, transparent);
  background: color-mix(in srgb, #a78bfa 12%, transparent);
  color: var(--text);
  font-size: var(--fs-meta);
}
.mx-first-banner span { flex: 1 1 260px; }
.mx-first-banner.warn {
  border-color: color-mix(in srgb, #fbbf24 55%, transparent);
  background: color-mix(in srgb, #fbbf24 12%, transparent);
}
.mx-first-banner.own {
  border-color: var(--border);
  background: var(--surface-strong);
}
.banner-btn {
  padding: 4px 10px;
  border-radius: 6px;
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--text);
  font-size: inherit;
  cursor: pointer;
}
.banner-btn:hover { border-color: #a78bfa; }
</style>
