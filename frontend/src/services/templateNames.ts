// What a template id is called in the UI (v1.9.77). The ids stay as they are in
// presets, History, settings and exports; only the words shown change.
const NAMES: Record<string, string> = {
  uniformlogo: 'Poster',
  kometa: 'Collection art',
  thumbart: 'Thumb art',
  titlecard: 'Title card',
}

export function templateLabel(id: string | null | undefined): string {
  if (!id) return ''
  return NAMES[id] || id
}
