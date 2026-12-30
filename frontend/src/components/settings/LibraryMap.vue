<script setup lang="ts">
import { extraArtFor } from '@/services/thumbTargets'
// The library map (v1.9.106): one row per rule plus "every other title", one
// column per piece, each cell saying what those titles get and where that
// comes from (the rule, or the Library default). Reads the unsaved edits too.
import { computed } from 'vue'
import { useSettingsStore, type ArtPlan, type LibraryGroup, type PosterModeRule } from '@/stores/settings'
import { buildMap, type Cell, type Ref } from '@/services/libraryMap'

const props = defineProps<{
  group: LibraryGroup
  plan: ArtPlan
  rules: PosterModeRule[]
  isTv: boolean
  posterPresets: Ref[]
  thumbPresets: Ref[]
  cardPresets: Ref[]
  counts?: (number | null)[]
}>()

const settings = useSettingsStore()
const rows = computed(() => buildMap(props.group, props.plan, props.rules, props.isTv,
  props.posterPresets, props.thumbPresets, props.cardPresets, props.counts || []))
const showUntil = computed(() => rows.value.some(r => r.until))
const cols = computed(() => [
  { key: 'poster', label: 'Poster' },
  ...(showUntil.value ? [{ key: 'until', label: 'If missing' }] : []),
  ...(props.isTv ? [{ key: 'season', label: 'Season posters' }] : []),
  { key: 'backdrop', label: 'Backdrop' },
  ...(extraArtFor(props.group.members.map(m => m.serverId), settings.mediaServers.value).thumbArt ? [{ key: 'thumb', label: 'Thumb art' }] : []),
  ...(props.isTv ? [{ key: 'cards', label: 'Title cards' }] : []),
] as { key: 'poster' | 'until' | 'season' | 'backdrop' | 'thumb' | 'cards'; label: string }[])
function cell(r: (typeof rows.value)[number], key: string): Cell | null {
  return (r as unknown as Record<string, Cell | null>)[key] ?? null
}
const scanNote = computed(() => props.plan.scan
  ? 'Sent automatically when Radarr or Sonarr adds a new title, and when a library scan finds one.'
  : 'Sent automatically when Radarr or Sonarr adds a new title (library scans don\'t look for new titles).')
</script>

<template>
  <div class="lib-map">
    <details class="lm-wins"><summary>What wins when several apply</summary>
    <ol class="lm-order" aria-label="What wins">
      <li><span class="lm-step">1</span><span><b>A MediUX set you follow</b> sends its pieces, unless the title is on Don't touch or Server's poster.</span></li>
      <li><span class="lm-step">2</span><span><b>Set by hand</b> on a title comes next.</span></li>
      <li><span class="lm-step">3</span><span><b>Rules</b> come next. When several match a title: Don't touch, then MediUX or Server's poster, then Simposter design. If they still tie, the higher rule wins; for the poster, a Plex label rule beats a tag rule first.</span></li>
      <li><span class="lm-step">4</span><span><b>Library default</b> covers every title no rule matches.</span></li>
    </ol>
    <p class="lm-more">Each piece is sent once per new title; Batch Edit and the editor send whatever you pick, whatever this says. A <span class="lm-tag">rule</span> tag marks what a rule sets itself; the rest comes from the group's artwork.</p>
    </details>

    <div class="lm-grid">
      <section v-for="r in rows" :key="r.key" class="lm-box" :class="{ 'lm-lib': r.key === 'library' }">
        <header class="lm-head">
          <span class="lm-title">{{ r.title }}</span>
          <span class="lm-sub">{{ r.sub }}<template v-if="r.count != null"> · <span class="lm-count">{{ r.count }} title{{ r.count === 1 ? '' : 's' }} now</span></template></span>
        </header>
        <dl class="lm-pieces">
          <template v-for="c in cols" :key="c.key">
            <template v-if="cell(r, c.key)">
              <dt>{{ c.label }}</dt>
              <dd>
                <span class="lm-cell" :class="'lm-' + cell(r, c.key)!.from">{{ cell(r, c.key)!.text || '-' }}</span>
                <span v-if="cell(r, c.key)!.from === 'rule' && r.key !== 'library'" class="lm-tag">rule</span>
                <span v-if="cell(r, c.key)!.note" class="lm-note">{{ cell(r, c.key)!.note }}</span>
              </dd>
            </template>
          </template>
        </dl>
      </section>
    </div>
    <p class="lm-foot">{{ scanNote }}</p>
  </div>
</template>

<style scoped>
.lib-map { display: flex; flex-direction: column; gap: 10px; margin-top: 4px; }
.lm-wins { order: 2; font-size: var(--fs-small); color: var(--text-secondary); }
.lm-wins summary { cursor: pointer; margin-bottom: 6px; }
.lm-foot { order: 1; }
.lm-more { margin: 8px 0 0; line-height: 1.4; }
.lm-order { display: flex; flex-direction: column; gap: 4px; margin: 0; padding: 0; list-style: none; font-size: var(--fs-caption); color: var(--text-secondary); }
.lm-order li { display: flex; align-items: flex-start; gap: 8px; line-height: 1.35; }
.lm-step { display: inline-grid; place-items: center; width: 18px; height: 18px; border-radius: 50%; background: rgba(61, 214, 183, 0.15); color: var(--accent); font-size: 11px; font-weight: 600; flex: none; }
.lm-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(260px, 100%), 1fr)); gap: 10px; }
.lm-box { display: flex; flex-direction: column; gap: 8px; padding: 10px 12px; border: 1px solid rgba(61, 214, 183, 0.25); border-radius: 8px; background: rgba(61, 214, 183, 0.03); }
.lm-box.lm-lib { border-color: rgba(255, 255, 255, 0.08); background: rgba(255, 255, 255, 0.015); }
.lm-head { display: flex; flex-direction: column; gap: 1px; }
.lm-title { font-weight: 600; font-size: var(--fs-small); color: var(--text-primary); }
.lm-sub { font-size: var(--fs-caption); color: var(--text-muted); }
.lm-count { color: var(--accent); }
.lm-pieces { display: grid; grid-template-columns: 92px minmax(0, 1fr); gap: 5px 10px; margin: 0; font-size: var(--fs-caption); }
.lm-pieces dt { color: var(--text-secondary); }
.lm-pieces dd { margin: 0; min-width: 0; }
.lm-cell { color: var(--text-primary); }
.lm-cell.lm-off { color: var(--text-muted); }
.lm-cell.lm-warn { color: #fbbf24; }
.lm-cell.lm-rule { color: var(--accent); }
.lm-tag { display: inline-block; margin-left: 4px; padding: 0 5px; border-radius: 6px; background: rgba(61, 214, 183, 0.14); color: var(--accent); font-size: 10px; line-height: 15px; vertical-align: 1px; }
.lm-note { display: block; margin-top: 2px; color: var(--text-muted); font-size: 11px; line-height: 1.3; }
.lm-foot { margin: 0; font-size: var(--fs-caption); color: var(--text-muted); line-height: 1.4; }
</style>

<style scoped>
:root[data-theme='light'] .lm-box.lm-lib { border-color: rgba(0, 0, 0, 0.1); background: rgba(0, 0, 0, 0.02); }
:root[data-theme='light'] .lm-cell.lm-rule, :root[data-theme='light'] .lm-tag, :root[data-theme='light'] .lm-count, :root[data-theme='light'] .lm-step { color: color-mix(in srgb, var(--accent) 70%, black); }
:root[data-theme='light'] .lm-cell.lm-warn { color: color-mix(in srgb, #fbbf24 55%, black); }
</style>
