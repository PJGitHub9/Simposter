// The library map (v1.9.106): what each kind of title in a library gets, piece
// by piece, once the rules and the Library default are worked out. Mirrors the
// backend (art_plan.py, piece_plan.py, auto_extras.py, design_preset.py,
// mediux_first.py): the Library default (artPlan) for the library's own kind of
// title, the group's stored switches for the other kind (MediUX vs not), and a
// rule's Other pieces on top.
import type { ArtPlan, LibraryGroup, PosterModeRule, RulePosterMode } from '@/stores/settings'
import { MODE_LABELS } from '@/services/posterModes'

export type Ref = { id: string; name?: string }
export type Cell = { text: string; from: 'library' | 'rule' | 'off' | 'warn'; note?: string }
export type MapRow = {
  key: string
  title: string
  sub: string
  count?: number | null
  poster: Cell
  until: Cell | null
  season: Cell
  backdrop: Cell
  thumb: Cell
  cards: Cell
}

type Mode = RulePosterMode
const MEDIUX: Mode[] = ['mediux', 'mediux_overlay']

function nameOf(list: Ref[], id?: string | null, template?: string | null): string {
  if (!id) return ''
  const full = id.includes(':') ? id : `${template || 'uniformlogo'}:${id}`
  const hit = list.find(p => p.id === full) || list.find(p => p.id === id || p.id.endsWith(`:${id}`))
  return hit?.name || id
}

function libraryMode(plan: ArtPlan): Mode {
  const po = plan.poster
  if (po.source === 'mediux') return po.overlays ? 'mediux_overlay' : 'mediux'
  if (po.source === 'server') return po.overlays ? 'overlay_only' : 'leave_alone'
  return 'full'
}

export function buildMap(group: LibraryGroup, plan: ArtPlan, rules: PosterModeRule[], isTv: boolean,
  posterPresets: Ref[], thumbPresets: Ref[], cardPresets: Ref[], counts: (number | null)[] = []): MapRow[] {
  const libMode = libraryMode(plan)
  const libMediux = MEDIUX.includes(libMode)
  const designName = nameOf(posterPresets, plan.poster.presetId, plan.poster.templateId)
  const posterAuto = plan.poster.auto !== false
  // MediUX "Until then" of the library (design_preset.mediux_fallback).
  const libWaiting = plan.poster.waiting === 'design'
    ? `Make it with ${nameOf(posterPresets, plan.poster.waitingPresetId || plan.poster.presetId,
      plan.poster.waitingTemplateId || plan.poster.templateId) || 'the design'}`
    : "Keep the server's"
  // Title card preset: the library's design preset for cards, or MediUX's "Until then".
  const cardPreset = libMediux || plan.titlecard.source === 'mediux'
    ? (plan.titlecard.waiting === 'design' ? plan.titlecard.presetId : null)
    : plan.titlecard.presetId
  // v1.9.163: Simposter design draws the TMDb backdrop with a backdrop preset.
  const backSrc = plan.backdrop.source === 'mediux' ? 'MediUX' : plan.backdrop.source === 'design' ? 'Simposter design' : 'TMDb'
  // v1.9.128: the server's own title cards with a title card preset's overlays drawn on them.
  const cardOverlayPreset = !libMediux && plan.titlecard.source === 'server' && plan.titlecard.overlays
    ? plan.titlecard.overlayPresetId || null : null
  const cardOverlays = cardOverlayPreset ? `overlays from ${nameOf(cardPresets, cardOverlayPreset)}` : ''

  function row(key: string, title: string, sub: string, mode: Mode, rule: PosterModeRule | null,
    count?: number | null): MapRow {
    const pieces = rule?.pieces || {}
    // v1.9.121: a "Same as library" rule sets only its other pieces.
    const pr = rule && rule.mode !== 'library' ? rule : null
    const mediux = MEDIUX.includes(mode)
    const sameSide = mediux === libMediux
    const off = (text = 'Not sent'): Cell => ({ text, from: 'off' })

    // Poster
    let poster: Cell
    if (mode === 'full') {
      const rp = pr?.presetId ? nameOf(posterPresets, pr.presetId, pr.templateId) : ''
      poster = rp ? { text: `Simposter design: ${rp}`, from: 'rule' }
        : designName ? { text: `Simposter design: ${designName}`, from: 'library' }
        : { text: 'Simposter design, but no design is set', from: 'warn' }
    } else if (mediux) {
      poster = { text: mode === 'mediux_overlay' ? 'Top MediUX creator + overlays' : 'Top MediUX creator', from: pr ? 'rule' : 'library' }
    } else {
      poster = { text: mode === 'overlay_only' ? "Server's + overlays" : "Server's (untouched)", from: pr ? 'rule' : 'library' }
    }
    if (!posterAuto && mode !== 'leave_alone') poster = { ...poster, note: 'Auto-send is off for posters' }

    // Until then (MediUX only)
    let until: Cell | null = null
    if (mediux) {
      const w = pieces.poster
      if (w?.waiting === 'server') until = { text: "Keep the server's", from: 'rule' }
      else if (w?.waiting === 'design') {
        until = { text: `Make it with ${nameOf(posterPresets, w.presetId, w.templateId) || designName || 'the design'}`, from: 'rule' }
      } else until = { text: libWaiting, from: 'library' }
    }

    // Season posters
    let season: Cell = off('')
    if (isTv) {
      const s = pieces.season?.source ? pieces.season : (plan.season?.source && plan.season.source !== 'series' ? plan.season : null)
      const from = pieces.season?.source ? 'rule' : 'library'
      if (!s || s.source === 'series') {
        const like = mode === 'full' ? poster.text.replace('Simposter design: ', '') : mediux ? 'top MediUX creator'
          : "server's (untouched)"
        season = { text: mode === 'overlay_only' ? "Like the poster: server's + overlays" : `Like the poster: ${like}`, from }
      }
      else if (s.source === 'server') season = { text: "Server's (untouched)", from }
      else {
        const n = nameOf(posterPresets, s.presetId, s.templateId) || (mode === 'full' && pr?.presetId
          ? nameOf(posterPresets, pr.presetId, pr.templateId) : designName)
        season = n ? { text: `Simposter design: ${n}`, from } : { text: 'Like the poster (no design to draw with)', from: 'warn' }
      }
      if (season.from !== 'off' && !posterAuto) season = { ...season, note: 'Sent with the poster, whose Auto-send is off' }
    }

    // Backdrop (auto_extras.send_after)
    let backdrop: Cell
    if (pieces.backdrop?.send && pieces.backdrop.source === 'mediux') {
      // v1.9.128: the rule's From MediUX; the library's choice while no creator has one
      backdrop = { text: "MediUX creators; until then the library's choice", from: 'rule' }
    } else if (typeof pieces.backdrop?.send === 'boolean') {
      backdrop = pieces.backdrop.send ? { text: `Sent (${backSrc})`, from: 'rule' } : { text: 'Not sent', from: 'rule' }
    } else {
      const on = mode === 'leave_alone' ? false
        : sameSide ? !!plan.backdrop.auto && plan.backdrop.source !== 'server'
        : (mediux ? !!group.mediuxSendBackdrop : !!group.autoSendBackdrop) && plan.backdrop.source !== 'server'
      backdrop = on ? { text: `Sent (${backSrc})`, from: 'library' } : off()
      if (!sameSide && mode !== 'leave_alone' && rule) backdrop.note = "Change it in this rule's Other pieces"
    }

    // Thumb art
    let thumb: Cell
    const thumbName = (id?: string | null) => (id ? nameOf(thumbPresets, id) : 'poster design at 16:9')
    if (pieces.thumb?.send && pieces.thumb.source === 'mediux') {
      thumb = { text: "MediUX creators (Jellyfin and Emby); until then the library's choice", from: 'rule' }
    } else if (pieces.thumb?.send === false && pieces.thumb.overlayPresetId) {
      // v1.9.137: the server's own thumb art, with a thumb art preset's overlays
      thumb = { text: `Keep the server's, with overlays from ${nameOf(thumbPresets, pieces.thumb.overlayPresetId)} (Jellyfin and Emby)`, from: 'rule' }
    } else if (typeof pieces.thumb?.send === 'boolean') {
      thumb = pieces.thumb.send ? { text: `Sent: ${thumbName(pieces.thumb.presetId || plan.thumb.presetId)}`, from: 'rule' }
        : { text: 'Not sent', from: 'rule' }
    } else {
      const on = mode === 'leave_alone' ? false
        : sameSide ? !!plan.thumb.auto && plan.thumb.source === 'design'
        : (mediux ? !!group.mediuxSendThumbArt : !!group.autoSendThumbArt)
      thumb = on ? { text: `Sent: ${thumbName(plan.thumb.presetId)}`, from: 'library' }
        : (group.thumbOverlayPresetId && !(mode === 'leave_alone' && rule))
          ? { text: `Keep the server's, with overlays from ${nameOf(thumbPresets, group.thumbOverlayPresetId)} (Jellyfin and Emby)`, from: 'library' }
          : off()
      if (!sameSide && mode !== 'leave_alone' && rule) thumb.note = "Change it in this rule's Other pieces"
    }

    // Title cards (TV)
    let cards: Cell = off('')
    if (isTv) {
      const rc = pieces.titlecard
      const preset = (typeof rc?.send === 'boolean' && rc.send && rc.presetId) ? rc.presetId : cardPreset
      const pName = preset ? nameOf(cardPresets, preset) : ''
      const from = typeof rc?.send === 'boolean' ? 'rule' : 'library'
      if (rc?.send === false && rc.overlayPresetId && mode !== 'leave_alone' && !mediux) {
        cards = { text: `Keep the server's, with overlays from ${nameOf(cardPresets, rc.overlayPresetId)}`, from: 'rule' }
      } else if (rc?.send === false) cards = { text: 'Not sent', from: 'rule' }
      else if (rc?.send && rc.source === 'mediux') {
        // v1.9.128: the rule's From MediUX, with any poster choice
        const mxOv = rc.mediuxOverlayPresetId === 'none' ? null
          : rc.mediuxOverlayPresetId || ((group.titleCardSource === 'mediux' || libMediux)
            ? group.mediuxCardOverlayPresetId : null)
        cards = { text: "MediUX creators; until then the library's choice"
          + (mxOv ? `, with overlays from ${nameOf(cardPresets, mxOv)}` : ''), from: 'rule' }
      }
      else if (mediux) {
        cards = { text: `MediUX creators; until then ${pName ? `make it with ${pName}` : "keep the server's"}`, from }
      } else if (mode === 'full' && rc?.send === undefined
        && (sameSide ? plan.titlecard.source === 'mediux' : group.titleCardSource === 'mediux')) {
        // v1.9.128: MediUX title cards with any poster choice (Simposter design shows).
        const on = sameSide ? !!plan.titlecard.auto : !!group.autoSendTitleCards
        const mxOv = plan.titlecard.mediuxOverlayPresetId || group.mediuxCardOverlayPresetId
        cards = !on ? off()
          : { text: `MediUX creators; until then ${pName ? `make it with ${pName}` : "keep the server's"}`
              + (mxOv ? `, with overlays from ${nameOf(cardPresets, mxOv)}` : ''), from: 'library' }
      } else if (cardOverlays && !rc?.send && mode !== 'leave_alone') {
        cards = { text: `Keep the server's, with ${cardOverlays}`, from: 'library' }
      } else if (mode === 'full' || rc?.send) {
        const on = rc?.send === true || (sameSide ? !!plan.titlecard.auto && plan.titlecard.source === 'design' : !!group.autoSendTitleCards)
        cards = !on ? off()
          : pName ? { text: `Simposter design: ${pName}`, from }
          : { text: 'On, but no title card design is set', from: 'warn' }
        if (!sameSide && rc?.send === undefined && rule) cards.note = "Change it in this rule's Other pieces"
      } else cards = off()
    }

    return { key, title, sub, count, poster, until, season, backdrop, thumb, cards }
  }

  const rows: MapRow[] = []
  rules.forEach((r, i) => {
    if (!r.value?.trim()) return
    const src = r.source === 'arr_tag' ? `${isTv ? 'Sonarr' : 'Radarr'} tag` : 'Plex label'
    const own = r.mode === 'library' ? null : r.mode
    rows.push(row(`rule-${i}`, `${src} "${r.value}"`, own ? MODE_LABELS[own] : `Poster: same as library (${MODE_LABELS[libMode]})`,
      own || libMode, r, counts[i]))
  })
  rows.push(row('library', rows.length ? 'Every other title' : 'Every title', `Library default: ${MODE_LABELS[libMode]}`, libMode, null))
  return rows
}
