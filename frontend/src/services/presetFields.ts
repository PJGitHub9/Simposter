// The preset settings Template Manager's type-in form edits, per template.
// Keys, ranges and units mirror the poster editors (EditorPane.vue,
// TextOverlayPanel.vue, KometaCreatorPane.vue) so both places accept the same
// values. `percent` fields are stored 0-1 and shown/typed as 0-100.
// Overlay lists are edited separately (PresetOverlayList.vue). Keys a preset
// has that aren't listed here are kept as they are on save, and fields are
// only ever saved when changed (changedFieldPayload).

export type PresetFieldGroup = 'image' | 'logo' | 'text' | 'extras' | 'fallback'

type ValueOf = (key: string) => unknown

export type PresetField = {
  key: string
  label: string
  group: PresetFieldGroup
  /** Sub-heading the field sits under within its group. */
  section?: string
  type: 'number' | 'percent' | 'select' | 'bool' | 'color' | 'text' | 'font' | 'preset'
  min?: number
  max?: number
  step?: number
  options?: { value: string; label: string }[]
  help?: string
  /** Shown when the preset has no value (also what the renderer assumes). */
  default?: string
  /** Shown only when this returns true (values as the form shows them). Hidden fields keep their value. */
  showIf?: (v: ValueOf) => boolean
  /** Only in the series/movie view (settings that apply to the whole preset). */
  seriesOnly?: boolean
}

export const FIELD_GROUPS: { id: PresetFieldGroup; label: string }[] = [
  { id: 'image', label: 'Image' },
  { id: 'logo', label: 'Logo' },
  { id: 'text', label: 'Text' },
  { id: 'extras', label: 'Extras' },
  { id: 'fallback', label: 'Fallback' },
]

const H_ALIGN = [
  { value: 'left', label: 'Left' },
  { value: 'center', label: 'Center' },
  { value: 'right', label: 'Right' },
]
const V_ALIGN = [
  { value: 'top', label: 'Top' },
  { value: 'center', label: 'Center' },
  { value: 'bottom', label: 'Bottom' },
]
const FONT_WEIGHTS = ['100', '200', '300', '400', '500', '600', '700', '800', '900'].map(v => ({ value: v, label: v }))
const TEXT_TRANSFORMS = [
  { value: 'none', label: 'None' },
  { value: 'uppercase', label: 'UPPERCASE' },
  { value: 'lowercase', label: 'lowercase' },
  { value: 'capitalize', label: 'Capitalize' },
]

const on = (key: string) => (v: ValueOf) => !!v(key)
const textOn = on('text_overlay_enabled')
const hasLogo = (v: ValueOf) => v('logo_mode') !== 'none'
const logoShadowOn = (v: ValueOf) => hasLogo(v) && !!v('uniform_logo_shadow_enabled')
const logoExtrudeOn = (v: ValueOf) => hasLogo(v) && !!v('uniform_logo_extrude_enabled')
const lookIs = (t: string) => (v: ValueOf) => (v('look_type') || 'none') === t
const lookOn = (v: ValueOf) => (v('look_type') || 'none') !== 'none'
// Poster looks (v2.1.0, backend/poster_looks.py).
const LOOK_FIELDS: PresetField[] = [
  {
    key: 'look_type', label: 'Look', group: 'image', section: 'Look', type: 'select', default: 'none',
    options: [{ value: 'none', label: 'None' }, { value: 'duotone', label: 'Duotone' }, { value: 'halftone', label: 'Halftone' }, { value: 'retro', label: 'Retro film' }],
  },
  { key: 'look_strength', label: 'Strength %', group: 'image', section: 'Look', type: 'percent', min: 0, max: 100, default: '100', showIf: lookOn },
  { key: 'look_from_poster', label: 'Colours from the poster', group: 'image', section: 'Look', type: 'bool', showIf: lookIs('duotone') },
  { key: 'look_dark', label: 'Shadows / ink', group: 'image', section: 'Look', type: 'color', showIf: (v) => lookIs('halftone')(v) || (lookIs('duotone')(v) && !v('look_from_poster')) },
  { key: 'look_light', label: 'Highlights / paper', group: 'image', section: 'Look', type: 'color', showIf: (v) => lookIs('halftone')(v) || (lookIs('duotone')(v) && !v('look_from_poster')) },
  {
    key: 'look_halftone_mode', label: 'Dots', group: 'image', section: 'Look', type: 'select', default: 'mono', showIf: lookIs('halftone'),
    options: [{ value: 'mono', label: 'Ink on paper' }, { value: 'color', label: "In the poster's colours" }],
  },
  { key: 'look_dot_size', label: 'Dot size (px)', group: 'image', section: 'Look', type: 'number', min: 6, max: 60, default: '22', showIf: lookIs('halftone') },
  { key: 'look_leak', label: 'Light leak %', group: 'image', section: 'Look', type: 'percent', min: 0, max: 100, default: '50', showIf: lookIs('retro') },
  { key: 'look_dust', label: 'Dust %', group: 'image', section: 'Look', type: 'percent', min: 0, max: 100, default: '40', showIf: lookIs('retro') },
]
const EXTRUDE_FIELDS: PresetField[] = [
  { key: 'uniform_logo_extrude_enabled', label: '3D logo on', group: 'logo', section: '3D logo', type: 'bool', showIf: hasLogo },
  { key: 'uniform_logo_extrude_depth', label: 'Depth (px)', group: 'logo', section: '3D logo', type: 'number', min: 1, max: 60, default: '14', showIf: logoExtrudeOn },
  { key: 'uniform_logo_extrude_angle', label: 'Light angle', group: 'logo', section: '3D logo', type: 'number', min: -180, max: 180, default: '-45', showIf: logoExtrudeOn },
  { key: 'uniform_logo_extrude_color', label: 'Side colour (empty = darker logo)', group: 'logo', section: '3D logo', type: 'text', showIf: logoExtrudeOn },
  { key: 'uniform_logo_extrude_bevel', label: 'Light edge', group: 'logo', section: '3D logo', type: 'bool', showIf: logoExtrudeOn },
  { key: 'subject_behind_logo', label: 'Logo behind the subject', group: 'logo', section: '3D logo', type: 'bool', showIf: hasLogo },
]
const textShadowOn = (v: ValueOf) => textOn(v) && !!v('shadow_enabled')
const outlineOn = (v: ValueOf) => textOn(v) && !!v('stroke_enabled')

// Text and border settings shared by both templates.
const TEXT_COMMON: PresetField[] = [
  { key: 'text_overlay_enabled', label: 'Custom text on', group: 'text', section: 'Text', type: 'bool' },
  { key: 'custom_text', label: 'Text', group: 'text', section: 'Text', type: 'text', showIf: textOn, help: 'Values like {title}, {year}, {season}, {season number}' },
  { key: 'font_family', label: 'Font', group: 'text', section: 'Text', type: 'font', showIf: textOn },
  { key: 'font_size', label: 'Font size', group: 'text', section: 'Text', type: 'number', min: 20, max: 400, showIf: textOn },
  { key: 'text_color', label: 'Text color', group: 'text', section: 'Text', type: 'color', showIf: textOn },
]
const BORDER: PresetField[] = [
  { key: 'border_enabled', label: 'Border on', group: 'extras', section: 'Border', type: 'bool' },
  { key: 'border_px', label: 'Thickness (px)', group: 'extras', section: 'Border', type: 'number', min: 0, max: 60, showIf: on('border_enabled') },
  { key: 'border_color', label: 'Color', group: 'extras', section: 'Border', type: 'color', showIf: on('border_enabled') },
]
const FADES: PresetField[] = [
  { key: 'top_matte_height_ratio', label: 'Matte %', group: 'image', section: 'Top fade', type: 'percent', min: 0, max: 50 },
  { key: 'top_fade_height_ratio', label: 'Fade %', group: 'image', section: 'Top fade', type: 'percent', min: 0, max: 100 },
  { key: 'matte_height_ratio', label: 'Matte %', group: 'image', section: 'Bottom fade', type: 'percent', min: 0, max: 50 },
  { key: 'fade_height_ratio', label: 'Fade %', group: 'image', section: 'Bottom fade', type: 'percent', min: 0, max: 100 },
]
const fallbackActions = (continueLabel: string) => [
  { value: 'continue', label: continueLabel },
  { value: 'skip', label: 'Skip (no poster is made)' },
  { value: 'template', label: 'Use a different preset' },
]
const isTemplate = (key: string) => (v: ValueOf) => v(key) === 'template'

// Fallback rules: what batch, webhook and scheduled renders do when this preset's
// preferred poster or logo isn't found (the manual editor never falls back).
// They apply to the whole preset, so they're edited in the series/movie view.
const FALLBACK: PresetField[] = [
  {
    key: 'logoSource', label: 'Logo source', group: 'fallback', section: 'Logo source', type: 'select', seriesOnly: true, default: '', options: [
      { value: '', label: 'Use default setting' },
      { value: 'tmdb', label: 'TMDb only' },
      { value: 'fanart', label: 'Fanart.tv only' },
      { value: 'tmdb_fanart', label: 'TMDb first, Fanart fallback' },
      { value: 'fanart_tmdb', label: 'Fanart first, TMDb fallback' },
      { value: 'both', label: 'Both merged' },
    ],
  },
  { key: 'fallbackPosterAction', label: 'If the preferred poster isn’t found', group: 'fallback', section: 'Poster', type: 'select', seriesOnly: true, default: 'continue', options: fallbackActions('Use the first available poster') },
  { key: 'fallbackPosterPreset', label: 'Fallback preset', group: 'fallback', section: 'Poster', type: 'preset', seriesOnly: true, showIf: isTemplate('fallbackPosterAction') },
  { key: 'fallbackLogoAction', label: 'If the preferred logo isn’t found', group: 'fallback', section: 'Logo', type: 'select', seriesOnly: true, default: 'continue', options: fallbackActions('Render without a logo') },
  { key: 'fallbackLogoPreset', label: 'Fallback preset', group: 'fallback', section: 'Logo', type: 'preset', seriesOnly: true, showIf: isTemplate('fallbackLogoAction') },
  { key: 'fallbackKeepOverlays', label: 'Use current overlays on fallback poster', group: 'fallback', section: 'Overlays', type: 'bool', seriesOnly: true, default: 'true', help: 'Off: the fallback poster gets only the fallback preset’s own overlays', showIf: (v) => v('fallbackPosterAction') === 'template' || v('fallbackLogoAction') === 'template' },
]

export const UNIFORMLOGO_FIELDS: PresetField[] = [
  // Image
  {
    key: 'poster_filter', label: 'Poster filter', group: 'image', section: 'Poster', type: 'select', options: [
      { value: 'all', label: 'All posters' },
      { value: 'textless', label: 'Textless only' },
      { value: 'text', label: 'With text' },
    ],
  },
  { key: 'poster_shift_y', label: 'Poster shift Y %', group: 'image', section: 'Poster', type: 'percent', min: -50, max: 50 },
  ...FADES,
  { key: 'vignette_strength', label: 'Vignette %', group: 'image', section: 'Effects', type: 'percent', min: 0, max: 100 },
  { key: 'grain_amount', label: 'Grain %', group: 'image', section: 'Effects', type: 'percent', min: 0, max: 60 },
  ...LOOK_FIELDS,
  // Logo
  {
    key: 'logo_mode', label: 'Logo mode', group: 'logo', section: 'Logo', type: 'select', options: [
      { value: 'original', label: 'Keep original' },
      { value: 'match', label: 'Color match poster' },
      { value: 'hex', label: 'Custom hex' },
      { value: 'none', label: 'No logo' },
    ],
  },
  { key: 'logo_hex', label: 'Logo hex color', group: 'logo', section: 'Logo', type: 'color', showIf: v => v('logo_mode') === 'hex' },
  {
    key: 'logo_preference', label: 'Logo style', group: 'logo', section: 'Logo', type: 'select', showIf: hasLogo, options: [
      { value: 'first', label: 'First available' },
      { value: 'white', label: 'White logos' },
      { value: 'color', label: 'Colored logos' },
    ],
  },
  { key: 'uniform_logo_max_w', label: 'Width (px)', group: 'logo', section: 'Logo box', type: 'number', min: 50, max: 1800, showIf: hasLogo },
  { key: 'uniform_logo_max_h', label: 'Height (px)', group: 'logo', section: 'Logo box', type: 'number', min: 50, max: 2800, showIf: hasLogo },
  { key: 'uniform_logo_offset_x', label: 'X %', group: 'logo', section: 'Logo box', type: 'percent', min: 0, max: 100, showIf: hasLogo },
  { key: 'uniform_logo_offset_y', label: 'Y %', group: 'logo', section: 'Logo box', type: 'percent', min: 0, max: 100, showIf: hasLogo },
  { key: 'uniform_logo_h_align', label: 'Horizontal align', group: 'logo', section: 'Logo box', type: 'select', options: H_ALIGN, showIf: hasLogo },
  { key: 'uniform_logo_v_align', label: 'Vertical align', group: 'logo', section: 'Logo box', type: 'select', options: V_ALIGN, showIf: hasLogo },
  { key: 'uniform_logo_shadow_enabled', label: 'Drop shadow on', group: 'logo', section: 'Drop shadow', type: 'bool', showIf: hasLogo },
  { key: 'uniform_logo_shadow_opacity', label: 'Opacity', group: 'logo', section: 'Drop shadow', type: 'number', min: 0, max: 100, showIf: logoShadowOn },
  { key: 'uniform_logo_shadow_angle', label: 'Angle', group: 'logo', section: 'Drop shadow', type: 'number', min: -180, max: 180, showIf: logoShadowOn },
  { key: 'uniform_logo_shadow_distance', label: 'Distance', group: 'logo', section: 'Drop shadow', type: 'number', min: 0, max: 100, showIf: logoShadowOn },
  { key: 'uniform_logo_shadow_size', label: 'Size', group: 'logo', section: 'Drop shadow', type: 'number', min: 0, max: 250, showIf: logoShadowOn },
  { key: 'uniform_logo_shadow_color', label: 'Color', group: 'logo', section: 'Drop shadow', type: 'color', showIf: logoShadowOn },
  ...EXTRUDE_FIELDS,
  // Text
  ...TEXT_COMMON,
  { key: 'subject_behind_text', label: 'Text behind the subject', group: 'text', section: 'Text', type: 'bool', showIf: textOn },
  { key: 'font_weight', label: 'Font weight', group: 'text', section: 'Text', type: 'select', options: FONT_WEIGHTS, showIf: textOn },
  { key: 'text_align', label: 'Text align', group: 'text', section: 'Text', type: 'select', options: H_ALIGN, showIf: textOn },
  { key: 'text_transform', label: 'Text case', group: 'text', section: 'Text', type: 'select', options: TEXT_TRANSFORMS, showIf: textOn },
  { key: 'letter_spacing', label: 'Letter spacing', group: 'text', section: 'Text', type: 'number', min: -5, max: 20, showIf: textOn },
  { key: 'line_height', label: 'Line height %', group: 'text', section: 'Text', type: 'percent', min: 80, max: 200, showIf: textOn },
  { key: 'text_box_max_w', label: 'Width (px)', group: 'text', section: 'Text box', type: 'number', min: 50, max: 1800, showIf: textOn },
  { key: 'text_box_max_h', label: 'Height (px)', group: 'text', section: 'Text box', type: 'number', min: 50, max: 2800, showIf: textOn },
  { key: 'text_box_offset_x', label: 'X %', group: 'text', section: 'Text box', type: 'percent', min: 0, max: 100, showIf: textOn },
  { key: 'text_box_offset_y', label: 'Y %', group: 'text', section: 'Text box', type: 'percent', min: 0, max: 100, showIf: textOn },
  { key: 'text_box_h_align', label: 'Horizontal align', group: 'text', section: 'Text box', type: 'select', options: H_ALIGN, showIf: textOn },
  { key: 'text_box_v_align', label: 'Vertical align', group: 'text', section: 'Text box', type: 'select', options: V_ALIGN, showIf: textOn },
  { key: 'shadow_enabled', label: 'Shadow on', group: 'text', section: 'Shadow', type: 'bool', showIf: textOn },
  { key: 'shadow_blur', label: 'Blur', group: 'text', section: 'Shadow', type: 'number', min: 0, max: 50, showIf: textShadowOn },
  { key: 'shadow_offset_x', label: 'Offset X', group: 'text', section: 'Shadow', type: 'number', min: -30, max: 30, showIf: textShadowOn },
  { key: 'shadow_offset_y', label: 'Offset Y', group: 'text', section: 'Shadow', type: 'number', min: -30, max: 30, showIf: textShadowOn },
  { key: 'shadow_opacity', label: 'Opacity %', group: 'text', section: 'Shadow', type: 'percent', min: 0, max: 100, showIf: textShadowOn },
  { key: 'shadow_color', label: 'Color', group: 'text', section: 'Shadow', type: 'color', showIf: textShadowOn },
  { key: 'stroke_enabled', label: 'Outline on', group: 'text', section: 'Outline', type: 'bool', showIf: textOn },
  { key: 'stroke_width', label: 'Width', group: 'text', section: 'Outline', type: 'number', min: 1, max: 20, showIf: outlineOn },
  { key: 'stroke_color', label: 'Color', group: 'text', section: 'Outline', type: 'color', showIf: outlineOn },
  // Extras
  ...BORDER,
  ...FALLBACK,
]

export const KOMETA_FIELDS: PresetField[] = [
  { key: 'kometa_base_color', label: 'Base color', group: 'image', section: 'Background', type: 'color' },
  { key: 'kometa_white_wash', label: 'White wash', group: 'image', section: 'Background', type: 'bool' },
  { key: 'kometa_texture_url', label: 'Texture URL', group: 'image', section: 'Background', type: 'text', help: 'Leave empty for a flat color' },
  ...FADES,
  { key: 'kometa_center_fade_strength', label: 'Center fade %', group: 'image', section: 'Effects', type: 'percent', min: 0, max: 100 },
  { key: 'grain_amount', label: 'Grain %', group: 'image', section: 'Effects', type: 'percent', min: 0, max: 60 },
  ...LOOK_FIELDS,
  { key: 'kometa_logo_url', label: 'Logo URL', group: 'logo', section: 'Logo', type: 'text' },
  { key: 'kometa_logo_width', label: 'Logo width (px)', group: 'logo', section: 'Logo', type: 'number', min: 100, max: 2000 },
  { key: 'kometa_logo_offset_y', label: 'Logo offset Y (px)', group: 'logo', section: 'Logo', type: 'number', min: -1500, max: 1500 },
  ...TEXT_COMMON.map(f => (f.key === 'font_size' ? { ...f, min: 10, max: 500 } : f)),
  { key: 'position_y', label: 'Text position Y %', group: 'text', section: 'Text', type: 'percent', min: 0, max: 100, showIf: textOn },
  ...BORDER,
]

// Thumb art presets (v1.9.77): the poster fields on the 16:9 canvas. The poster
// filter and fallbacks are replaced by the backdrop's own (below).
const THUMB_BASE: PresetField[] = UNIFORMLOGO_FIELDS
  .filter(f => f.group !== 'fallback' && f.key !== 'poster_filter')
  .map(f => f.key === 'poster_shift_y' ? { ...f, label: 'Backdrop position %', section: 'Backdrop' } : f)

// v1.9.102: which backdrop a thumb art preset is drawn on, and what to do when
// there's none of that kind (backend/batch_art.py pick_thumb_backdrop). Unset is
// textless first, as every thumb art was before.
const THUMB_FIELDS: PresetField[] = [
  {
    key: 'backdrop_filter', label: 'Backdrop', group: 'image', section: 'Backdrop', type: 'select', default: 'textless', options: [
      { value: 'textless', label: 'Textless' },
      { value: 'text', label: 'With text' },
      { value: 'all', label: 'Any (first in your source order)' },
    ],
  },
  ...THUMB_BASE,
  {
    key: 'fallbackBackdropAction', label: 'If the preferred backdrop isn’t found', group: 'fallback', section: 'Backdrop', type: 'select', seriesOnly: true, default: 'continue',
    options: [
      { value: 'continue', label: 'Use the first available backdrop' },
      { value: 'skip', label: 'Skip (no thumb art is made)' },
      { value: 'template', label: 'Use a different thumb art preset' },
    ],
  },
  { key: 'fallbackBackdropPreset', label: 'Fallback preset', group: 'fallback', section: 'Backdrop', type: 'preset', seriesOnly: true, showIf: isTemplate('fallbackBackdropAction') },
]

// Second text box (v1.9.169, title cards only): its own text and look, e.g. the
// episode name big in the main text and the episode code small here. A style
// left empty follows the main text (backend/templates/universal.py
// second_text_options); shadow and outline are shared with the main text.
const SAME = { value: '', label: 'Same as main text' }
const text2On = (v: ValueOf) => textOn(v) && !!v('text2_enabled')
const TEXT2_SECTION = 'Second text box'
export const TEXT2_FIELDS: PresetField[] = [
  { key: 'text2_enabled', label: 'Second text box on', group: 'text', section: TEXT2_SECTION, type: 'bool', showIf: textOn, help: 'A second block of text with its own look and place, like the episode code under a big episode name. Shadow and outline are shared with the main text.' },
  { key: 'text2_custom_text', label: 'Text', group: 'text', section: TEXT2_SECTION, type: 'text', showIf: text2On, help: 'The same values as the main text, like {episode_code} or {episode_title}. Tip: set the main text to {episode_title} and this one to {episode_code}.' },
  { key: 'text2_font_family', label: 'Font', group: 'text', section: TEXT2_SECTION, type: 'font', showIf: text2On, help: 'Empty: the main text’s font' },
  { key: 'text2_font_size', label: 'Font size', group: 'text', section: TEXT2_SECTION, type: 'number', min: 12, max: 400, showIf: text2On },
  { key: 'text2_font_weight', label: 'Font weight', group: 'text', section: TEXT2_SECTION, type: 'select', default: '', options: [SAME, ...FONT_WEIGHTS], showIf: text2On },
  { key: 'text2_text_color', label: 'Text color', group: 'text', section: TEXT2_SECTION, type: 'color', showIf: text2On, help: 'Empty: the main text’s color' },
  { key: 'text2_text_align', label: 'Text align', group: 'text', section: TEXT2_SECTION, type: 'select', default: '', options: [SAME, ...H_ALIGN], showIf: text2On },
  { key: 'text2_text_transform', label: 'Text case', group: 'text', section: TEXT2_SECTION, type: 'select', default: '', options: [SAME, ...TEXT_TRANSFORMS], showIf: text2On },
  { key: 'text2_letter_spacing', label: 'Letter spacing', group: 'text', section: TEXT2_SECTION, type: 'number', min: -5, max: 20, showIf: text2On, help: 'Empty: the main text’s spacing' },
  { key: 'text2_box_max_w', label: 'Box width (px)', group: 'text', section: TEXT2_SECTION, type: 'number', min: 50, max: 1800, showIf: text2On },
  { key: 'text2_box_max_h', label: 'Box height (px)', group: 'text', section: TEXT2_SECTION, type: 'number', min: 30, max: 1125, showIf: text2On },
  { key: 'text2_box_offset_x', label: 'Box X %', group: 'text', section: TEXT2_SECTION, type: 'percent', min: 0, max: 100, showIf: text2On },
  { key: 'text2_box_offset_y', label: 'Box Y %', group: 'text', section: TEXT2_SECTION, type: 'percent', min: 0, max: 100, showIf: text2On },
  { key: 'text2_box_h_align', label: 'Box horizontal align', group: 'text', section: TEXT2_SECTION, type: 'select', options: H_ALIGN, showIf: text2On },
  { key: 'text2_box_v_align', label: 'Box vertical align', group: 'text', section: TEXT2_SECTION, type: 'select', options: V_ALIGN, showIf: text2On },
]

// What a preset made before v1.9.169 shows when its second box is turned on:
// the renderer's own defaults, as the form shows them (percents as 0-100).
const TEXT2_START: Record<string, unknown> = {
  text2_custom_text: '{episode_code}',
  text2_font_size: 48,
  text2_box_max_w: 1500,
  text2_box_max_h: 100,
  text2_box_offset_x: 50,
  text2_box_offset_y: 70,
  text2_box_h_align: 'center',
  text2_box_v_align: 'center',
}

/** Values to fill in when `key` is set to `value`: turning the second text box
 * on fills its empty box and text fields with the renderer's defaults, so the
 * sliders start where the box is drawn. Fields that have a value keep it. */
export function prefillFor(key: string, value: unknown, shown: Record<string, unknown>): Record<string, unknown> {
  if (key !== 'text2_enabled' || !value) return {}
  const out: Record<string, unknown> = {}
  for (const [k, v] of Object.entries(TEXT2_START)) {
    if (shown[k] == null || shown[k] === '') out[k] = v
  }
  return out
}

// Title card presets (v1.9.86): the same fields, over the episode's still, and
// the second text box (v1.9.169) after the main text's own settings.
const TITLECARD_FIELDS: PresetField[] = THUMB_BASE.flatMap(f => {
  if (f.key === 'poster_shift_y') return [{ ...f, label: 'Still position %', section: 'Episode still' }]
  if (f.key === 'custom_text') return [{ ...f, help: 'Values like {episode_title}, {episode_code} (S01E05), {episode}, {season number}, {title}. A new line starts a second line.' }]
  if (f.key === 'text_box_v_align') return [f, ...TEXT2_FIELDS]
  return [f]
})

// Backdrop presets (v1.9.161): the thumb art fields, for the title's backdrop.
const BACKDROP_FIELDS: PresetField[] = THUMB_FIELDS.map(f => {
  if (f.key === 'fallbackBackdropAction') {
    return {
      ...f, options: (f.options || []).map(o => o.value === 'skip' ? { ...o, label: 'Skip (no backdrop is sent)' }
        : o.value === 'template' ? { ...o, label: 'Use a different backdrop preset' } : o),
    }
  }
  return f
})

// Collection presets (v1.9.161): the poster fields, without fallbacks (collection
// posters are only made by hand, so nothing falls back).
const COLLECTION_FIELDS: PresetField[] = UNIFORMLOGO_FIELDS.filter(f => f.group !== 'fallback')

export function fieldsFor(templateId: string): PresetField[] {
  if (templateId === 'kometa') return KOMETA_FIELDS
  if (templateId === 'thumbart') return THUMB_FIELDS
  if (templateId === 'backdrop') return BACKDROP_FIELDS
  if (templateId === 'collection') return COLLECTION_FIELDS
  if (templateId === 'titlecard') return TITLECARD_FIELDS
  return UNIFORMLOGO_FIELDS
}

/** Whether a field is shown, given the values the form currently shows. */
export function isFieldVisible(field: PresetField, valueOf: ValueOf): boolean {
  return field.showIf ? field.showIf(valueOf) : true
}

/** Stored option value → what the form shows. */
export function toDisplay(field: PresetField, stored: unknown): unknown {
  if (field.type === 'percent') {
    const n = Number(stored)
    return stored == null || stored === '' || Number.isNaN(n) ? '' : Math.round(n * 1000) / 10
  }
  if (field.type === 'bool') return stored == null ? field.default === 'true' : !!stored
  if (field.type === 'number') return stored == null ? '' : stored
  if ((stored == null || stored === '') && field.default !== undefined) return field.default
  return stored == null ? '' : String(stored)
}

/** What the form holds → stored option value. Empty numbers become null (not saved). */
export function fromDisplay(field: PresetField, shown: unknown): unknown {
  if (field.type === 'percent' || field.type === 'number') {
    if (shown === '' || shown == null) return null
    const n = Number(shown)
    if (Number.isNaN(n)) return null
    return field.type === 'percent' ? Math.round(n * 10) / 1000 : n
  }
  if (field.type === 'bool') return !!shown
  return shown == null ? '' : String(shown)
}

/**
 * Only the fields whose shown value changed since the form loaded, converted
 * for storage. Untouched fields are never sent, so a save can't write ''/false
 * over keys the preset doesn't have (the renderer would read those instead of
 * its defaults) or re-round an untouched percentage.
 */
export function changedFieldPayload(
  fields: PresetField[],
  loaded: Record<string, unknown>,
  current: Record<string, unknown>,
): Record<string, unknown> {
  const out: Record<string, unknown> = {}
  for (const f of fields) {
    if (String(current[f.key] ?? '') === String(loaded[f.key] ?? '')) continue
    const v = fromDisplay(f, current[f.key])
    if (v !== null) out[f.key] = v
  }
  return out
}
