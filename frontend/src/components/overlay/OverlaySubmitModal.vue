<script setup lang="ts">
// v2.1.1-beta.18: Submit to simposter-assets (backend/overlay_submit.py).
// Packages one overlay as a starter (its images, a preview picture) for the
// person to upload on GitHub, where simposter-assets' upload page forks the
// repository and opens a pull request. Nothing is sent from here.
// v2.1.5: the package is one folder named after your GitHub account
// (starter_overlays/user_submitted/<you>/<overlay>/), and the picture can be
// the overlay on one of your own movies or shows.
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { getApiBase } from '@/services/apiBase'
import TitlePicker, { type PickedTitle } from './TitlePicker.vue'

const props = defineProps<{ id: string; name: string; notes?: string; shape?: string }>()
const emit = defineEmits<{ close: [] }>()
const apiBase = getApiBase()

const GROUP_NAMES: Record<string, string> = {
  ratings: 'Ratings', informative: 'Informative', awards: 'Awards', network: 'Networks & streaming',
  spoilers: 'Spoilers', third_party: 'Needs another app', other: 'Other',
}
const info = ref({ upload_url: 'https://github.com/PJGitHub9/simposter-assets/upload/main',
  guide_url: 'https://github.com/PJGitHub9/simposter-assets/blob/main/CONTRIBUTING.md',
  groups: Object.keys(GROUP_NAMES), max_description: 200, max_notes: 160 })

const name = ref(props.name)
const description = ref('')
const notes = ref((props.notes || '').length <= 160 ? props.notes || '' : '')
const group = ref('informative')
const github = ref(localStorage.getItem('simposter.submitGithub') || '')
const GITHUB_RE = /^[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}$/
const githubOk = computed(() => GITHUB_RE.test(github.value.trim().replace(/^@/, '')))
const author = ref(localStorage.getItem('simposter.submitAuthor') || '')
const authorUrl = ref(localStorage.getItem('simposter.submitAuthorUrl') || '')
const mine = ref(false)
const ownPreview = ref<string | null>(null)
const titlePick = ref<PickedTitle | null>(null)
const opened = Date.now()
const previewUrl = computed(() => `${apiBase}/api/overlay-configs/${encodeURIComponent(props.id)}/submission/preview?t=${opened}`
  + (titlePick.value ? `&rating_key=${encodeURIComponent(titlePick.value.rating_key)}` : ''))
const previewFailed = ref(false)
const pickTitle = (t: PickedTitle) => { titlePick.value = t; ownPreview.value = null; previewFailed.value = false }
const useSample = () => { titlePick.value = null; ownPreview.value = null; previewFailed.value = false }
const busy = ref(false)
const error = ref('')
const downloaded = ref(false)

const ready = computed(() => !!(name.value.trim() && description.value.trim() && githubOk.value && mine.value
  && description.value.length <= info.value.max_description && notes.value.length <= info.value.max_notes))

onMounted(async () => {
  window.addEventListener('keydown', onKey)
  try {
    const res = await fetch(`${apiBase}/api/overlay-configs/submission/info`)
    if (res.ok) info.value = await res.json()
  } catch { /* the defaults above */ }
})
onBeforeUnmount(() => window.removeEventListener('keydown', onKey))
const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') emit('close') }

const pickPicture = (e: Event) => {
  const file = (e.target as HTMLInputElement).files?.[0]
  if (!file) return
  if (file.size > 3 * 1024 * 1024) { error.value = 'The picture is larger than 3 MB.'; return }
  const reader = new FileReader()
  reader.onload = () => { ownPreview.value = String(reader.result); error.value = '' }
  reader.readAsDataURL(file)
}

async function download() {
  busy.value = true
  error.value = ''
  try {
    localStorage.setItem('simposter.submitGithub', github.value.trim().replace(/^@/, ''))
    localStorage.setItem('simposter.submitAuthor', author.value.trim())
    localStorage.setItem('simposter.submitAuthorUrl', authorUrl.value.trim())
    const res = await fetch(`${apiBase}/api/overlay-configs/${encodeURIComponent(props.id)}/submission`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        name: name.value.trim(), description: description.value.trim(), notes: notes.value.trim(), group: group.value,
        github: github.value.trim().replace(/^@/, ''), author: author.value.trim(), author_url: authorUrl.value.trim(),
        preview: ownPreview.value || undefined, preview_rating_key: (!ownPreview.value && titlePick.value?.rating_key) || undefined,
      }),
    })
    if (!res.ok) {
      let msg = `HTTP ${res.status}`
      try { msg = (await res.json()).detail || msg } catch { /* not JSON */ }
      throw new Error(msg)
    }
    const blob = await res.blob()
    const match = /filename="([^"]+)"/.exec(res.headers.get('Content-Disposition') || '')
    const a = document.createElement('a')
    a.href = URL.createObjectURL(blob)
    a.download = match?.[1] || 'simposter-assets-overlay.zip'
    a.click()
    setTimeout(() => URL.revokeObjectURL(a.href), 5000)
    downloaded.value = true
  } catch (e) {
    error.value = e instanceof Error ? e.message : String(e)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <Teleport to="body">
    <div class="sb-backdrop" @click.self="emit('close')">
      <div class="sb-modal" role="dialog" aria-modal="true" aria-labelledby="sb-title">
        <header class="sb-head">
          <div>
            <h3 id="sb-title">Submit to simposter-assets</h3>
            <p>Offer this overlay to everyone in Ready-made overlays. You download a package here and upload it on GitHub, which opens a pull request for review.</p>
          </div>
          <button type="button" class="sb-close" aria-label="Close" @click="emit('close')">✕</button>
        </header>

        <div class="sb-body">
          <div class="sb-pic">
            <img v-if="ownPreview" :src="ownPreview" alt="Your picture of the overlay" />
            <img v-else-if="!previewFailed" :src="previewUrl" :alt="titlePick ? `The overlay on ${titlePick.title}` : 'The overlay on a sample picture'" @error="previewFailed = true" />
            <span v-else class="sb-pic-empty">{{ titlePick ? `No picture of ${titlePick.title} to draw on` : 'No picture' }}</span>
            <p class="sb-hint" v-if="titlePick && !ownPreview">On {{ titlePick.title }}, with its own values.</p>
            <p class="sb-hint" v-else-if="!ownPreview">Drawn with example values. One of your titles often shows it better.</p>
            <TitlePicker :kind="shape === 'card' ? 'show' : ''" :placeholder="titlePick ? 'Another of your titles' : 'Show it on one of your titles'" @pick="pickTitle" />
            <label class="sb-link sb-file">
              {{ ownPreview ? 'Use another picture' : 'Upload a picture instead' }}
              <input type="file" accept="image/png,image/jpeg,image/webp" @change="pickPicture" />
            </label>
            <button v-if="ownPreview || titlePick" type="button" class="sb-link" @click="useSample">Use the sample picture</button>
          </div>

          <div class="sb-form">
            <label>Name<input v-model="name" type="text" maxlength="80" /></label>
            <label>
              <span>Short description <em>{{ description.length }}/{{ info.max_description }}</em></span>
              <textarea v-model="description" rows="2" :maxlength="info.max_description" placeholder="Where it sits and what it shows, in a sentence." />
            </label>
            <label>
              <span>Note <em>optional, {{ notes.length }}/{{ info.max_notes }}</em></span>
              <input v-model="notes" type="text" :maxlength="info.max_notes" placeholder="What it needs, like Maintainerr or an MDBList key." />
            </label>
            <div class="sb-row">
              <label>Group
                <select v-model="group"><option v-for="g in info.groups" :key="g" :value="g">{{ GROUP_NAMES[g] || g }}</option></select>
              </label>
              <label>
                <span>Your GitHub account <em v-if="github && !githubOk">letters, digits and dashes</em></span>
                <input v-model="github" type="text" maxlength="40" placeholder="the name you sign in to GitHub with" autocomplete="username" spellcheck="false" />
              </label>
            </div>
            <div class="sb-row">
              <label><span>Name for the credit <em>optional</em></span><input v-model="author" type="text" maxlength="60" :placeholder="github || 'your GitHub account'" /></label>
              <label><span>Link for the credit <em>optional</em></span><input v-model="authorUrl" type="url" :placeholder="github ? `https://github.com/${github}` : 'https://github.com/you'" /></label>
            </div>
            <p class="sb-hint">Your overlay goes in a folder with your GitHub account's name, and only you can change it there.</p>
            <label class="sb-check"><input v-model="mine" type="checkbox" /> The images and fonts in it are mine, or free to share.</label>
            <p v-if="error" class="sb-error" role="alert">{{ error }}</p>
          </div>
        </div>

        <ol class="sb-steps" :class="{ done: downloaded }">
          <li>
            <button type="button" class="sb-btn" :disabled="!ready || busy" @click="download">{{ busy ? 'Packaging…' : downloaded ? 'Download again' : 'Download the package' }}</button>
            <span>and unzip it.</span>
          </li>
          <li>
            <a class="sb-btn quiet" :href="info.upload_url" target="_blank" rel="noopener noreferrer">Open GitHub's upload page</a>
            <span>Sign in with that account, then drag the <code>starter_overlays</code> folder onto it. GitHub makes your own copy of simposter-assets.</span>
          </li>
          <li><span>Pick <strong>Create a new branch and start a pull request</strong>, then <strong>Propose changes</strong>. An automatic check looks over the files.</span></li>
        </ol>
        <footer class="sb-foot">
          <a :href="info.guide_url" target="_blank" rel="noopener noreferrer">How submissions work</a>
          <button type="button" class="sb-link" @click="emit('close')">Close</button>
        </footer>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.sb-backdrop { position: fixed; inset: 0; background: rgba(0, 0, 0, 0.6); display: flex; align-items: center; justify-content: center; z-index: 1100; padding: 1rem; }
.sb-modal { width: min(880px, 100%); max-height: 92vh; overflow-y: auto; display: flex; flex-direction: column; gap: 1rem; padding: 1.1rem 1.25rem; background: var(--surface, #1a1f2e); border: 1px solid var(--border, #2a2f3e); border-radius: 12px; }
.sb-head { display: flex; justify-content: space-between; gap: 1rem; }
.sb-head h3 { margin: 0; font-size: var(--fs-lead); color: var(--text-primary, #fff); }
.sb-head p { margin: 0.3rem 0 0; font-size: var(--fs-small); color: var(--text-secondary, #9aa4b2); line-height: 1.45; }
.sb-close { background: none; border: none; color: var(--text-secondary, #8b95a7); font-size: var(--fs-lead); cursor: pointer; min-width: 32px; min-height: 32px; border-radius: 6px; }
.sb-body { display: grid; grid-template-columns: 220px minmax(0, 1fr); gap: 1.25rem; }
.sb-pic { display: flex; flex-direction: column; gap: 0.4rem; }
.sb-pic img { width: 100%; border-radius: 8px; border: 1px solid var(--border, #2a2f3e); background: #0f121a; }
.sb-pic-empty { display: flex; align-items: center; justify-content: center; aspect-ratio: 2 / 3; border-radius: 8px; background: #0f121a; color: var(--text-secondary, #8b95a7); }
.sb-hint { margin: 0; font-size: var(--fs-caption); color: var(--text-secondary, #8b95a7); line-height: 1.4; }
.sb-form { display: flex; flex-direction: column; gap: 0.65rem; }
.sb-form label { display: flex; flex-direction: column; gap: 0.25rem; font-size: var(--fs-caption); font-weight: 600; color: var(--text-secondary, #9aa4b2); }
.sb-form label > span { display: flex; justify-content: space-between; }
.sb-form em { font-style: normal; font-weight: 400; }
.sb-form input[type='text'], .sb-form input[type='url'], .sb-form textarea, .sb-form select { padding: 0.4rem 0.55rem; background: rgba(255, 255, 255, 0.04); border: 1px solid var(--border, #2a2f3e); border-radius: 6px; color: var(--text-primary, #fff); font-size: var(--fs-small); font-family: inherit; color-scheme: dark; }
.sb-form textarea { resize: vertical; }
.sb-row { display: grid; grid-template-columns: 1fr 1fr; gap: 0.65rem; }
.sb-check { flex-direction: row !important; align-items: center; gap: 0.5rem !important; font-weight: 500 !important; color: var(--text-primary, #fff) !important; }
.sb-check input { accent-color: var(--accent, #3dd6b7); }
.sb-error { margin: 0; font-size: var(--fs-small); color: #f87171; }
.sb-steps { margin: 0; padding: 0.8rem 0.9rem 0.8rem 2rem; display: flex; flex-direction: column; gap: 0.6rem; border: 1px solid var(--border, #2a2f3e); border-radius: 10px; background: rgba(255, 255, 255, 0.02); font-size: var(--fs-small); color: var(--text-secondary, #9aa4b2); }
.sb-steps li { line-height: 1.5; }
.sb-steps li > span { margin-left: 0.4rem; }
.sb-steps code { font-size: 0.95em; color: var(--text-primary, #fff); }
.sb-steps strong { color: var(--text-primary, #fff); }
.sb-btn { display: inline-flex; align-items: center; min-height: 32px; padding: 0.3rem 0.85rem; border-radius: 6px; border: 1px solid rgba(61, 214, 183, 0.55); background: rgba(61, 214, 183, 0.16); color: var(--accent, #3dd6b7); font-weight: 600; font-size: var(--fs-small); cursor: pointer; text-decoration: none; }
.sb-btn.quiet { background: transparent; border-color: var(--border, #2a2f3e); color: var(--text-primary, #fff); }
.sb-btn:disabled { opacity: 0.5; cursor: default; }
.sb-link { align-self: flex-start; background: none; border: none; padding: 0; color: var(--accent, #3dd6b7); font-size: var(--fs-meta); cursor: pointer; }
.sb-file input { display: none; }
.sb-foot { display: flex; justify-content: space-between; align-items: center; font-size: var(--fs-meta); }
.sb-foot a { color: var(--accent, #3dd6b7); }
@media (max-width: 640px) {
  .sb-body { grid-template-columns: 1fr; }
  .sb-pic { max-width: 220px; }
  .sb-row { grid-template-columns: 1fr; }
}
:root[data-theme='light'] .sb-link, :root[data-theme='light'] .sb-foot a, :root[data-theme='light'] .sb-btn:not(.quiet) { color: color-mix(in srgb, var(--accent) 75%, black); }
</style>
