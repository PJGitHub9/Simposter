// Batch Edit's thumb art preview (v1.9.76): what "Send thumb art" will render for the
// title in the preview panel (POST /api/batch-thumb-preview, backend/batch_art.py),
// shown under the poster preview while the box is ticked.
import { ref, watch, onUnmounted, type Ref } from 'vue'

export function useBatchThumbPreview(opts: {
  apiBase: string
  enabled: Ref<boolean>
  ratingKey: Ref<string | null | undefined>
  templateId: Ref<string>
  presetId: Ref<string>
  thumbPresetId?: Ref<string>  // v1.9.77: a thumb art preset; '' = the poster preset fitted to 16:9
  isTv: boolean
}) {
  // The thumb art presets, for the picker next to "Send thumb art".
  const thumbPresets = ref<{ id: string; name?: string }[]>([])
  fetch(`${opts.apiBase}/api/presets?include_thumb=1`)
    .then(r => (r.ok ? r.json() : null))
    .then(d => { thumbPresets.value = d?.thumbart?.presets || [] })
    .catch(() => { /* none */ })
  const image = ref<string | null>(null)
  const loading = ref(false)
  const error = ref<string | null>(null)
  const cache: Record<string, string> = {}
  let abort: AbortController | null = null
  let timer: ReturnType<typeof setTimeout> | null = null

  async function load() {
    abort?.abort()
    abort = null
    error.value = null
    const key = opts.ratingKey.value
    if (!opts.enabled.value || !key || !opts.templateId.value) {
      image.value = null
      loading.value = false
      return
    }
    const thumbId = opts.thumbPresetId?.value || ''
    const cacheKey = `${key}|${opts.templateId.value}|${opts.presetId.value || ''}|${thumbId}`
    if (cache[cacheKey]) {
      image.value = cache[cacheKey]
      // The request this replaced was aborted, and an aborted request leaves
      // loading alone, so clear it here or the spinner never stops.
      loading.value = false
      return
    }
    abort = new AbortController()
    const signal = abort.signal
    loading.value = true
    image.value = null
    try {
      const res = await fetch(`${opts.apiBase}/api/batch-thumb-preview`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          rating_key: key,
          template_id: opts.templateId.value,
          preset_id: opts.presetId.value || null,
          is_tv: opts.isTv,
          options: {},
          thumb_preset_id: thumbId || null,
        }),
        signal,
      })
      if (signal.aborted) return
      if (res.ok) {
        const data = await res.json()
        const img = `data:image/jpeg;base64,${data.image_base64}`
        cache[cacheKey] = img
        image.value = img
      } else {
        let detail = ''
        try { detail = (await res.json())?.detail || '' } catch { /* not JSON */ }
        error.value = detail || 'No thumb art preview for this title'
      }
    } catch (e) {
      if (e instanceof Error && e.name === 'AbortError') return
      error.value = 'No thumb art preview for this title'
    } finally {
      if (!signal.aborted) loading.value = false
    }
  }

  watch([opts.enabled, opts.ratingKey, opts.templateId, opts.presetId, () => opts.thumbPresetId?.value], () => {
    if (timer) clearTimeout(timer)
    timer = setTimeout(load, 200)
  })
  onUnmounted(() => {
    abort?.abort()
    if (timer) clearTimeout(timer)
  })

  return { image, loading, error, thumbPresets }
}
