// v2.3.0-beta.10: a title's poster plan is picked first (From, Overlays, If
// missing) and sent once with one button. Used by the title page and by the
// designer's plan card.
import { computed, ref } from 'vue'
import type { PlanValue } from '@/components/common/PlanBox.vue'
import type { PosterMode } from '@/services/posterModes'

export function modeOf(v: PlanValue): PosterMode | null {
  if (v.from === 'design') return 'full'
  if (v.from === 'leave') return 'leave_alone'
  if (v.from === 'server') return v.overlay ? 'overlay_only' : 'leave_alone'
  if (v.from === 'mediux') return v.overlay ? 'mediux_overlay' : 'mediux'
  return null // a followed set
}

/** The overlay design and If missing as POST /api/poster-modes/set takes them. */
export function picksOf(v: PlanValue): Record<string, string | null> {
  const out: Record<string, string | null> = {}
  if ((v.from === 'mediux' || v.from === 'server') && v.overlay && v.overlay !== 'plan' && v.overlay !== 'inherit') {
    const [template = 'uniformlogo', ...rest] = v.overlay.split(':')
    out.overlay_template_id = template
    out.overlay_preset_id = rest.join(':')
  }
  if (v.from === 'mediux') out.if_missing = !v.missing ? null : v.missing === 'server' ? 'server' : `preset:${v.missing}`
  return out
}

/** stored: the saved plan. start: the overlay design to begin with when a
 *  source that can have overlays is picked ('' = none known; `named` when the
 *  title, its rule or its library names it). */
export function usePlanDraft(stored: () => PlanValue, start: () => { id: string; named: boolean }) {
  const draft = ref<PlanValue | null>(null)
  const value = computed(() => draft.value || stored())
  function edit(v: PlanValue) {
    const was = value.value
    const next = { ...v }
    if (next.from !== was.from && (next.from === 'mediux' || next.from === 'server')) {
      // Back on the saved source: the saved overlays. Else the library's.
      const s = start()
      const saved = stored()
      next.overlay = next.from === saved.from ? saved.overlay
        : was.overlay && was.overlay !== 'plan' ? was.overlay
          : s.named || next.from === 'server' ? s.id : ''
    }
    const s = stored()
    const same = next.from === s.from && ((next.from !== 'mediux' && next.from !== 'server') || next.overlay === s.overlay)
      && (next.from !== 'mediux' || next.missing === s.missing)
    draft.value = same ? null : next
  }
  // The server's poster without overlays is Don't touch, so it needs a design.
  const ready = computed(() => !!draft.value && !(draft.value.from === 'server' && (!draft.value.overlay || draft.value.overlay === 'plan')))
  const sends = computed(() => !!draft.value && draft.value.from !== 'leave')
  return { draft, value, edit, ready, sends, clear: () => { draft.value = null } }
}
