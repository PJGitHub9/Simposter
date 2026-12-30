// Home's "Finish setup" checklist is only for installs that went through the
// four-step setup: the setup writes this browser flag when a first run ends.
// Installs set up earlier never have it, so they never see the checklist.
const KEY = 'simposter-finish-setup'

export interface FinishSetupState {
  hidden: string[]   // lines marked "Not needed"
  off: boolean       // "Hide all"
}

export function readFinishSetup(): FinishSetupState | null {
  try {
    const v = JSON.parse(localStorage.getItem(KEY) || 'null')
    return v ? { hidden: Array.isArray(v.hidden) ? v.hidden : [], off: !!v.off } : null
  } catch { return null }
}

export function writeFinishSetup(v: FinishSetupState) {
  try { localStorage.setItem(KEY, JSON.stringify(v)) } catch { /* private mode */ }
}

export function markFinishSetup() {
  writeFinishSetup({ hidden: [], off: false })
}
