<script setup lang="ts">
// Settings search. The index is read from the rows on the page (label and help),
// so it can't go stale.
import { computed, nextTick, ref } from 'vue'
import { REVEAL_EVENT } from './rows'

const props = defineProps<{ root: HTMLElement | null; sections: { id: string; label: string }[] }>()
const emit = defineEmits<{ (e: 'prepare'): void; (e: 'open', section: string): void }>()

type Hit = { el: HTMLElement; section: string; where: string; label: string; help: string }
const query = ref('')
const hits = ref<Hit[]>([])

const clean = (s?: string | null) => (s || '').replace(/\s+/g, ' ').trim()

function search() {
  const words = query.value.toLowerCase().split(/\s+/).filter(Boolean)
  if (!words.length || !props.root) { hits.value = []; return }
  const out: Hit[] = []
  for (const box of props.root.querySelectorAll<HTMLElement>('[data-section]')) {
    const section = box.dataset.section as string
    const name = props.sections.find(s => s.id === section)?.label
    if (!name) continue
    for (const el of box.querySelectorAll<HTMLElement>('[data-setting]')) {
      const label = clean(el.dataset.setting)
      const help = clean(el.dataset.help || el.querySelector('.ui-setting-text p')?.textContent)
      const card = clean(el.closest<HTMLElement>('[data-card]')?.dataset.card)
      const library = clean(el.closest<HTMLElement>('[data-library]')?.dataset.library)
      const hay = `${name} ${library} ${card} ${label} ${help}`.toLowerCase()
      if (words.every(w => hay.includes(w))) {
        out.push({ el, section, where: [name, library, card].filter(Boolean).join(' · '), label, help })
      }
    }
  }
  hits.value = out.slice(0, 30)
}

// The other sections mount on the first search; look again once they have.
async function onInput() {
  emit('prepare')
  await nextTick()
  search()
  setTimeout(search, 400)
}

const open = computed(() => query.value.trim().length > 0)

async function go(hit: Hit) {
  query.value = ''
  hits.value = []
  emit('open', hit.section)
  // The section's address first: opening a group in it changes the address too.
  await nextTick()
  hit.el.dispatchEvent(new CustomEvent(REVEAL_EVENT, { bubbles: true }))
  for (let p: HTMLElement | null = hit.el; p; p = p.parentElement) {
    if (p instanceof HTMLDetailsElement) p.open = true
  }
  await nextTick()
  await nextTick()
  hit.el.scrollIntoView({ block: 'center' })
  hit.el.classList.add('setting-flash')
  hit.el.querySelector<HTMLElement>('input, select, textarea, button')?.focus({ preventScroll: true })
  setTimeout(() => hit.el.classList.remove('setting-flash'), 2200)
}
</script>

<template>
  <div class="ss">
    <input v-model="query" type="search" aria-label="Search settings" placeholder="Search settings"
      @focus="emit('prepare')" @input="onInput" @keydown.enter.prevent="hits[0] && go(hits[0])" @keydown.esc="query = ''" />
    <div v-if="open" class="ss-results">
      <p v-if="!hits.length" class="ss-none" role="status">No setting matches.</p>
      <button v-for="(h, i) in hits" :key="i" type="button" class="ss-hit" @click="go(h)">
        <span class="ss-label">{{ h.label }}</span>
        <span class="ss-where">{{ h.where }}</span>
      </button>
    </div>
  </div>
</template>

<style scoped>
.ss { position: relative; margin-bottom: var(--space-2); }
.ss input { width: 100%; }
.ss-results { position: absolute; z-index: 30; top: calc(100% + 4px); left: 0; width: min(360px, calc(100vw - 32px)); max-height: 60vh; overflow-y: auto; background: var(--surface-soft); border: 1px solid var(--border); border-radius: var(--radius-md); box-shadow: 0 12px 30px rgba(0, 0, 0, 0.35); padding: 4px; }
.ss-hit { display: flex; flex-direction: column; align-items: flex-start; width: 100%; text-align: left; padding: 7px 10px; background: transparent; border: 0; border-radius: var(--radius-sm); color: var(--text-primary); cursor: pointer; }
.ss-hit:hover, .ss-hit:focus-visible { background: color-mix(in srgb, var(--text-primary) 8%, transparent); }
.ss-label { font-size: var(--fs-body); }
.ss-where { font-size: var(--fs-caption); color: var(--text-secondary); }
.ss-none { margin: 0; padding: 8px 10px; font-size: var(--fs-small); color: var(--text-secondary); }
</style>
