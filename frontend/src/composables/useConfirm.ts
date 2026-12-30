import { shallowRef } from 'vue'

// Replaces window.confirm / alert / prompt. ConfirmDialog.vue (mounted once in
// App.vue) shows the first request; others wait their turn.
export interface ConfirmImpact {
  titles?: number
  servers?: string[]
  undoable?: boolean
}

export interface ConfirmOptions {
  title: string
  // Line breaks are kept.
  message?: string
  confirmLabel?: string
  cancelLabel?: string
  // Deletes or overwrites something: red button, and Cancel has the focus.
  danger?: boolean
  impact?: ConfirmImpact
}

export interface PromptOptions extends ConfirmOptions {
  label?: string
  value?: string
  placeholder?: string
}

export interface DialogRequest {
  kind: 'confirm' | 'prompt'
  options: PromptOptions
  // confirm: '' for yes. prompt: the text. Both: null for cancel.
  resolve: (answer: string | null) => void
}

export const dialogQueue = shallowRef<DialogRequest[]>([])

function ask(kind: DialogRequest['kind'], options: PromptOptions): Promise<string | null> {
  return new Promise((resolve) => {
    dialogQueue.value = [...dialogQueue.value, { kind, options, resolve }]
  })
}

export function answerDialog(answer: string | null) {
  const [current, ...rest] = dialogQueue.value
  if (!current) return
  dialogQueue.value = rest
  current.resolve(answer)
}

/** True when the user confirms, false when they cancel or press Escape. */
export async function confirmDialog(options: ConfirmOptions): Promise<boolean> {
  return (await ask('confirm', options)) !== null
}

/** The trimmed text, or null when cancelled. Empty text can't be submitted. */
export function promptDialog(options: PromptOptions): Promise<string | null> {
  return ask('prompt', options)
}
