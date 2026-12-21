// Thumb art presets ({id, name}), fetched once per page load and shared (v1.9.80).
import { getApiBase } from './apiBase'

export type ThumbPresetRef = { id: string; name?: string }
let load: Promise<ThumbPresetRef[]> | null = null

export function loadThumbPresets(): Promise<ThumbPresetRef[]> {
  if (!load) {
    load = fetch(`${getApiBase()}/api/presets?include_thumb=1`)
      .then(r => r.json())
      .then(d => (d?.thumbart?.presets || []) as ThumbPresetRef[])
      .catch(() => { load = null; return [] })
  }
  return load
}

// Title card presets (v1.9.91), from the same response.
let cardLoad: Promise<ThumbPresetRef[]> | null = null
export function loadCardPresets(): Promise<ThumbPresetRef[]> {
  if (!cardLoad) {
    cardLoad = fetch(`${getApiBase()}/api/presets?include_thumb=1`)
      .then(r => r.json())
      .then(d => (d?.titlecard?.presets || []) as ThumbPresetRef[])
      .catch(() => { cardLoad = null; return [] })
  }
  return cardLoad
}

// Backdrop presets (v1.9.161), from the same response.
let backdropLoad: Promise<ThumbPresetRef[]> | null = null
export function loadBackdropPresets(): Promise<ThumbPresetRef[]> {
  if (!backdropLoad) {
    backdropLoad = fetch(`${getApiBase()}/api/presets?include_thumb=1`)
      .then(r => r.json())
      .then(d => (d?.backdrop?.presets || []) as ThumbPresetRef[])
      .catch(() => { backdropLoad = null; return [] })
  }
  return backdropLoad
}

// Poster presets as "template:preset" ids (not cached: the setup wizard
// imports presets while it runs). Collection art, thumb art and title card
// templates aren't posters.
export async function loadPosterPresets(): Promise<ThumbPresetRef[]> {
  try {
    const d = await (await fetch(`${getApiBase()}/api/presets`)).json()
    const out: ThumbPresetRef[] = []
    for (const [tid, t] of Object.entries(d || {})) {
      if (tid === 'kometa' || tid === 'thumbart' || tid === 'titlecard' || tid === 'backdrop' || tid === 'collection') continue
      for (const p of ((t as any)?.presets || []) as { id: string; name?: string }[]) {
        out.push({ id: `${tid}:${p.id}`, name: tid === 'uniformlogo' ? (p.name || p.id) : `${tid} - ${p.name || p.id}` })
      }
    }
    return out
  } catch { return [] }
}
