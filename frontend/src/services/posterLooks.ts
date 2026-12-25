// Poster looks and the 3D logo (v2.1.0): editor fields <-> preset options.
// The renderer is backend/poster_looks.py; keep the option names in step.

export type LookType = 'none' | 'duotone' | 'halftone' | 'retro'

export const LOOK_TYPES: { value: LookType; label: string }[] = [
  { value: 'none', label: 'None' },
  { value: 'duotone', label: 'Duotone' },
  { value: 'halftone', label: 'Halftone' },
  { value: 'retro', label: 'Retro film' },
]

/** Editor fields (percent values shown 0-100). Spread into the editor's options. */
export const LOOK_DEFAULTS = {
  lookType: 'none' as LookType,
  lookStrength: 100,
  lookFromPoster: false,
  lookDark: '#181240',
  lookLight: '#ff8c5a',
  lookHalftoneMode: 'mono' as 'mono' | 'color',
  lookDotSize: 22,
  lookInk: '#141418',
  lookPaper: '#f0e8d6',
  lookLeak: 50,
  lookDust: 40,
  logoExtrudeEnabled: false,
  logoExtrudeDepth: 24,
  logoExtrudeAngle: -45,
  logoExtrudeAutoColor: true,
  logoExtrudeColor: '#3a2a10',
  logoExtrudeBevel: true,
  // v2.1.0-beta.4: title behind the subject (backend/subject_cutout.py, opt-in add-on).
  subjectBehindLogo: false,
  subjectBehindText: false,
}

export type LookFields = typeof LOOK_DEFAULTS

const num = (v: unknown): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : null)

/** Preset/render options from the editor fields. */
export function lookPayload(o: LookFields): Record<string, unknown> {
  const halftone = o.lookType === 'halftone'
  return {
    look_type: o.lookType,
    look_strength: o.lookStrength / 100,
    look_from_poster: o.lookFromPoster,
    look_dark: halftone ? o.lookInk : o.lookDark,
    look_light: halftone ? o.lookPaper : o.lookLight,
    look_halftone_mode: o.lookHalftoneMode,
    look_dot_size: o.lookDotSize,
    look_leak: o.lookLeak / 100,
    look_dust: o.lookDust / 100,
    uniform_logo_extrude_enabled: o.logoExtrudeEnabled,
    uniform_logo_extrude_depth: o.logoExtrudeDepth,
    uniform_logo_extrude_angle: o.logoExtrudeAngle,
    uniform_logo_extrude_color: o.logoExtrudeAutoColor ? '' : o.logoExtrudeColor,
    uniform_logo_extrude_bevel: o.logoExtrudeBevel,
    subject_behind_logo: o.subjectBehindLogo,
    subject_behind_text: o.subjectBehindText,
  }
}

/** Editor fields from a preset's options (missing keys go back to the defaults). */
export function applyLookFromPreset(p: Record<string, unknown>, o: LookFields): void {
  Object.assign(o, LOOK_DEFAULTS)
  const type = String(p.look_type || 'none') as LookType
  o.lookType = LOOK_TYPES.some(t => t.value === type) ? type : 'none'
  const strength = num(p.look_strength)
  if (strength !== null) o.lookStrength = Math.round(strength * 100)
  o.lookFromPoster = !!p.look_from_poster
  if (o.lookType === 'halftone') {
    if (p.look_dark) o.lookInk = String(p.look_dark)
    if (p.look_light) o.lookPaper = String(p.look_light)
  } else {
    if (p.look_dark) o.lookDark = String(p.look_dark)
    if (p.look_light) o.lookLight = String(p.look_light)
  }
  if (p.look_halftone_mode === 'color' || p.look_halftone_mode === 'mono') o.lookHalftoneMode = p.look_halftone_mode
  if (num(p.look_dot_size) !== null) o.lookDotSize = num(p.look_dot_size) as number
  if (num(p.look_leak) !== null) o.lookLeak = Math.round((num(p.look_leak) as number) * 100)
  if (num(p.look_dust) !== null) o.lookDust = Math.round((num(p.look_dust) as number) * 100)
  o.logoExtrudeEnabled = !!p.uniform_logo_extrude_enabled
  if (num(p.uniform_logo_extrude_depth) !== null) o.logoExtrudeDepth = num(p.uniform_logo_extrude_depth) as number
  if (num(p.uniform_logo_extrude_angle) !== null) o.logoExtrudeAngle = num(p.uniform_logo_extrude_angle) as number
  const side = String(p.uniform_logo_extrude_color || '')
  o.logoExtrudeAutoColor = !side
  if (side) o.logoExtrudeColor = side
  if (typeof p.uniform_logo_extrude_bevel === 'boolean') o.logoExtrudeBevel = p.uniform_logo_extrude_bevel
  o.subjectBehindLogo = !!p.subject_behind_logo
  o.subjectBehindText = !!p.subject_behind_text
}

export const lookSummary = (o: LookFields): string =>
  o.lookType === 'none' ? 'None' : `${LOOK_TYPES.find(t => t.value === o.lookType)?.label} · ${o.lookStrength}%`
