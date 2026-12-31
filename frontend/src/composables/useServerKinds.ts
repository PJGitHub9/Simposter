import { computed } from 'vue'
import { useSettingsStore } from '@/stores/settings'

/** v2.2.0-beta.12: which kinds of media server are set up, so help texts only
 *  talk about servers this install has. */
export function useServerKinds() {
  const settings = useSettingsStore()
  const on = (type: string) => settings.mediaServers.value.some(s => s.enabled && s.type === type)
  const hasPlex = computed(() => settings.plexActive.value)
  const hasSilo = computed(() => on('silo'))
  const hasJellyfin = computed(() => on('jellyfin'))
  // " Plex has none." where thumb art is explained.
  const thumbElsewhere = computed(() => (hasPlex.value ? ' Plex has none.' : '') + (hasSilo.value ? ' Silo shows its backdrop.' : ''))
  return { hasPlex, hasSilo, hasJellyfin, thumbElsewhere }
}
