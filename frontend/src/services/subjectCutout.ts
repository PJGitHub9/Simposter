// Title behind the subject (v2.1.0-beta.4): whether the opt-in cut-out add-on
// (Settings > Advanced) is installed, for the editor's hints. Read once per page.
import { ref } from 'vue'
import { getApiBase } from '@/services/apiBase'

export const cutoutInstalled = ref<boolean | null>(null)
let asked = false

export function checkCutout(force = false): void {
  if (asked && !force) return
  asked = true
  fetch(`${getApiBase()}/api/subject-cutout`)
    .then((r) => (r.ok ? r.json() : null))
    .then((d) => { cutoutInstalled.value = d ? !!d.installed : null })
    .catch(() => { cutoutInstalled.value = null })
}
