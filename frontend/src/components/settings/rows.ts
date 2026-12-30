// Shared state for the Settings page rows.
import { ref, watch, type InjectionKey, type Ref } from 'vue'

const KEY = 'simposter-settings-advanced'
function read(): boolean {
  try { return localStorage.getItem(KEY) === '1' } catch { return false }
}

/** The page's one "Show advanced" switch, remembered in this browser. */
export const showAdvanced = ref(read())
watch(showAdvanced, v => {
  try { localStorage.setItem(KEY, v ? '1' : '0') } catch { /* private window */ }
})

/** A card counts its hidden advanced rows, so none is hidden silently. */
export interface CardCounter { set: (id: string, hidden: boolean) => void; drop: (id: string) => void }
export const CARD_KEY: InjectionKey<CardCounter> = Symbol('settings-card')

/** Sent (and bubbling) from a search result, so anything folded or hidden around it opens. */
export const REVEAL_EVENT = 'settings-reveal'
export type Revealed = Ref<boolean>

/** Which section shows, for SettingsSection. */
export const SECTIONS_KEY: InjectionKey<{ active: Ref<string>; built: (id: string) => boolean }> = Symbol('settings-sections')
