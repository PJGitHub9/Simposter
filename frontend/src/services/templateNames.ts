// What a template id is called in the UI (v1.9.77). The ids stay as they are in
// presets, History, settings and exports; only the words shown change.
// Naming rule (v1.9.123): a template is a kind of image (poster, thumb art,
// title card, collection) and a preset is a saved look for one template.
// Collections have a type: Kometa (the kometa template) or Simposter (the
// collection template, v1.9.161; poster presets still work for them).
const NAMES: Record<string, string> = {
  uniformlogo: 'Poster',
  kometa: 'Collection (Kometa)',
  thumbart: 'Thumb art',
  titlecard: 'Title card',
  // v1.9.161
  backdrop: 'Backdrop',
  collection: 'Collection (Simposter)',
}

export function templateLabel(id: string | null | undefined): string {
  if (!id) return ''
  return NAMES[id] || id
}
