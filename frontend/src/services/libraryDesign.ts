// The poster design a library uses for new titles, or '' when it has none.
import { useSettingsStore } from '@/stores/settings'

export function libraryDesign(serverId: string, libraryId: string): { template: string; preset: string } | null {
  const settings = useSettingsStore()
  const group = (settings.libraryGroups.value || []).find(g => (g.members || [])
    .some(m => m.serverId === serverId && String(m.libraryId) === String(libraryId)))
  const po = group?.artPlan?.poster
  const mappings = [...(settings.plex.value.libraryMappings || []), ...(settings.plex.value.tvShowLibraryMappings || [])] as any[]
  const mapping = serverId === 'plex-1' ? mappings.find(m => String(m.id) === String(libraryId)) : null
  const from = po?.presetId ? { t: po.templateId, p: po.presetId }
    : mapping?.autoGeneratePresetId ? { t: mapping.autoGenerateTemplateId, p: mapping.autoGeneratePresetId }
      : { t: group?.autoGenerateTemplateId, p: group?.autoGeneratePresetId }
  if (!from.p) return null
  const p = String(from.p)
  return p.includes(':') ? { template: p.split(':')[0]!, preset: p.slice(p.indexOf(':') + 1) } : { template: from.t || 'uniformlogo', preset: p }
}
