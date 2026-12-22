// v1.9.165: when a library gets its own webhook, the backend copies the older
// webhook's preset to it if it has no design preset (backend/hook_presets.py).
// The settings store (and the Settings page's own copies, which listen for the
// event) take the same change, so a later save doesn't undo it.
import { useSettingsStore, type ArtPlan, type LibraryGroup } from '@/stores/settings'

export interface CopiedPreset {
  group_id: string
  name: string
  template_id: string
  preset_id: string
  preset_name: string
  art_plan?: ArtPlan
}

export const PRESETS_COPIED_EVENT = 'simposter-library-presets-copied'

type Mapping = { id?: string; autoGeneratePresetId?: string | null; autoGenerateTemplateId?: string | null }

/** The groups with the copied presets. One that has a preset picked meanwhile keeps it. */
export function groupsWithCopied(groups: LibraryGroup[], list: CopiedPreset[]): LibraryGroup[] {
  return groups.map(g => {
    const c = list.find(x => x.group_id === String(g.id))
    if (!c) return g
    const next = { ...g }
    if (!g.members.some(m => m.serverId === 'plex-1') && !g.autoGeneratePresetId) {
      next.autoGenerateTemplateId = c.template_id
      next.autoGeneratePresetId = c.preset_id
    }
    if (g.artPlan && !g.artPlan.poster.presetId) {
      next.artPlan = { ...g.artPlan, poster: { ...g.artPlan.poster, templateId: c.template_id, presetId: c.preset_id } }
    }
    return next
  })
}

/** The Plex library mappings with the copied presets (a Plex library keeps its preset there). */
export function mappingsWithCopied<T extends Mapping>(maps: T[], groups: LibraryGroup[], list: CopiedPreset[]): T[] {
  return maps.map(m => {
    const c = list.find(x => groups.some(g => String(g.id) === x.group_id
      && g.members.some(s => s.serverId === 'plex-1' && String(s.libraryId) === String(m.id))))
    return c && !m.autoGeneratePresetId ? { ...m, autoGenerateTemplateId: c.template_id, autoGeneratePresetId: c.preset_id } : m
  })
}

export function applyCopiedPresets(list: CopiedPreset[] | undefined): void {
  if (!list?.length) return
  const settings = useSettingsStore()
  const groups = settings.libraryGroups.value
  settings.plex.value = {
    ...settings.plex.value,
    libraryMappings: mappingsWithCopied(settings.plex.value.libraryMappings || [], groups, list),
    tvShowLibraryMappings: mappingsWithCopied(settings.plex.value.tvShowLibraryMappings || [], groups, list),
  }
  settings.libraryGroups.value = groupsWithCopied(groups, list)
  try { window.dispatchEvent(new CustomEvent(PRESETS_COPIED_EVENT, { detail: list })) } catch { /* no window */ }
}
