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
