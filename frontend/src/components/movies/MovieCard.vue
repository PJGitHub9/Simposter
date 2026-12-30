<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { getApiBase } from '@/services/apiBase'
import ResendPreviewModal from './ResendPreviewModal.vue'
import { useSettingsStore } from '@/stores/settings'
import { posterThumbUrl } from '@/services/posterThumb'
import { modeIcon, modeTooltip } from '@/services/posterModes'

const props = defineProps<{
  title: string
  year?: string | number
  addedAt?: number
  poster?: string | null
  status?: string
  ratingKey?: string
  // The rating_key the cached render bytes actually live under, resolved by
  // MovieGrid.vue -- may differ from `ratingKey` (the currently-displayed
  // server's key) once a merged item's preferred-server toggle no longer
  // matches whichever server the poster was originally rendered/sent under.
  // Falls back to `ratingKey` itself when unset (every pre-multi-server
  // card, where the two are always the same value anyway).
  cacheRatingKey?: string | null
  edition?: string | null
  hasCachedPoster?: boolean
  // Poster was changed on a server after Simposter sent it (poster_drift.py).
  posterChanged?: boolean
  isTV?: boolean
  serverId?: string | null
  alsoOn?: string[] | null
  otherServers?: { server_id: string; rating_key: string }[] | null
  // Poster mode (backend/poster_mode.py); no icon for Full.
  posterMode?: string | null
  posterModeReason?: string | null
  // The poster follows a MediUX set (v1.9.42): shown as MediUX, whatever the stored mode.
  posterFollowing?: { creator: string; overlays: boolean } | null
  // Set when the title dropped to Full because its rule stopped matching.
  posterModeWarning?: string | null
  selecting?: boolean
  selected?: boolean
}>()

const modeBadge = computed(() => (props.posterFollowing ? 'mediux' : modeIcon(props.posterMode)))
const modeBadgeTitle = computed(() => (props.posterFollowing
  ? `MediUX: following ${props.posterFollowing.creator || 'a creator'}'s set${props.posterFollowing.overlays ? ', with overlays' : ''}`
  : modeTooltip(props.posterMode, props.posterModeReason)))

// This card's own server plus every other linked server (Quirk #75's
// {server_id, rating_key} pairs) -- what the resend picker offers, and what
// doResend() below maps a picker selection back to an actual rating_key for.
const linkedServers = computed(() => {
  const home = { server_id: props.serverId || 'plex-1', rating_key: props.ratingKey || '' }
  return [home, ...(props.otherServers || [])]
})

// Server ids are always "{type}-{...}" (see MediaServersTab.vue's addServer()),
// so the type is derivable without needing the full mediaServers list passed
// down through the grid -- 'plex-1' is the only id that doesn't follow a
// "-<timestamp>" shape, still splits to "plex" correctly either way.
function serverTypeFor(id: string): string {
  return id.split('-')[0] || id
}

// Always includes the card's own server (Plex included) plus every server
// the same title was also found on (Quirk #67's `alsoOn`) -- previously only
// showed a badge for a NON-Plex server, which meant a plain Plex-only card
// showed nothing at all and a merged card only showed the "other" server,
// never confirming Plex was also one of them. The user's own reasoning:
// "this could be because there could be an item thats in jellyfin only, or
// plex only. the icons really help distinguish it" -- so every card now
// always shows at least one icon, identifying every server it actually
// lives on, not just the non-default ones.
const settingsStore = useSettingsStore()
const configuredServers = computed(() => (settingsStore.mediaServers.value || []).filter(s => s.enabled !== false && s.id !== 'plex-1').length + (settingsStore.plexActive.value ? 1 : 0))
const serverBadges = computed(() => {
  const badges: string[] = [serverTypeFor(props.serverId || 'plex-1')]
  for (const id of props.alsoOn || []) badges.push(serverTypeFor(id))
  // With one server set up, the icon says nothing.
  return configuredServers.value > 1 ? [...new Set(badges)] : []
})

function displayServerLabel(type: string): string {
  return type === 'jellyfin' ? 'Jellyfin' : type === 'emby' ? 'Emby' : type === 'plex' ? 'Plex' : type === 'silo' ? 'Silo' : type
}

// Real official brand marks (simple-icons, MIT-licensed for exactly this kind
// of identification use), not hand-drawn approximations -- static files under
// frontend/public/icons/, colored to each brand's own accent at fetch time
// (see the icons/ files themselves), served like any other frontend/public
// asset (Quirk #39's fix already makes the built app serve these correctly).
function serverIconSrc(type: string): string {
  return `/icons/${type}.svg`
}

const router = useRouter()

const emit = defineEmits<{
  (e: 'select', ev: MouseEvent | KeyboardEvent): void
  (e: 'refresh'): void
  (e: 'resend-done', ratingKey: string): void
}>()

type ResendState = 'idle' | 'previewing' | 'loading' | 'done' | 'error'
const resendState = ref<ResendState>('idle')

function onResendClick(e: MouseEvent) {
  e.stopPropagation()
  resendState.value = 'previewing'
}

function cancelPreview() {
  resendState.value = 'idle'
}

async function doResend(includeSeasons: boolean, targetServerIds: string[]) {
  if (!props.ratingKey) return
  resendState.value = 'loading'
  try {
    const apiBase = getApiBase()
    // Map the modal's selected server_ids back to {server_id, rating_key}
    // targets -- omitted (undefined) whenever nothing was explicitly picked
    // (the single-server, non-linked case), so the backend falls through to
    // its own default (resend to whichever server this rating_key actually
    // belongs to) rather than sending an empty targets list.
    const targets = targetServerIds.length
      ? linkedServers.value.filter(s => targetServerIds.includes(s.server_id))
      : undefined
    // /resend looks the cached bytes up by the URL-path rating_key -- must be
    // whichever key the cache actually lives under (cacheRatingKey), not
    // necessarily this card's currently-displayed ratingKey (see MovieGrid.vue's
    // cacheSourceKey()). Falls back to ratingKey for any pre-multi-server card,
    // where the two are always identical.
    const cacheKey = props.cacheRatingKey || props.ratingKey
    const res = await fetch(`${apiBase}/api/render-cache/${cacheKey}/resend`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ include_seasons: includeSeasons, is_tv: props.isTV ?? false, targets }),
    })
    if (!res.ok) throw new Error(await res.text())
    resendState.value = 'done'
    emit('resend-done', props.ratingKey)
    setTimeout(() => { resendState.value = 'idle' }, 2500)
  } catch {
    resendState.value = 'error'
    setTimeout(() => { resendState.value = 'idle' }, 2500)
  }
}
</script>

<template>
  <article class="card glass" :class="{ selecting, selected }" tabindex="0"
           :role="selecting ? 'checkbox' : 'button'" :aria-checked="selecting ? !!selected : undefined" :aria-label="title"
           @click="emit('select', $event)" @keydown.enter.self="emit('select', $event)" @keydown.space.self.prevent="emit('select', $event)">
    <div v-flash="poster" class="thumb" :style="poster ? { backgroundImage: `url(${posterThumbUrl(poster)})` } : undefined">
      <span v-if="selecting" class="tick" aria-hidden="true">{{ selected ? '✓' : '' }}</span>
      <button
        v-if="posterChanged"
        class="changed-badge"
        title="This poster was changed on the server after Simposter sent it. Click to see it in Activity."
        @click.stop="router.push({ name: 'history', query: { tab: 'drift' } })"
      >Changed</button>
      <span v-if="posterModeWarning && !modeBadge" class="mode-badge mode-warning" :title="posterModeWarning">
        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4">
          <path d="M12 3 2 20h20L12 3z" />
          <line x1="12" y1="10" x2="12" y2="14" />
          <line x1="12" y1="17" x2="12" y2="17.5" />
        </svg>
      </span>
      <span v-if="modeBadge" v-flash:pop="modeBadge" class="mode-badge" :class="'mode-' + modeBadge" :title="modeBadgeTitle">
        <svg v-if="modeBadge === 'lock'" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4">
          <rect x="5" y="11" width="14" height="10" rx="2" />
          <path d="M8 11V7a4 4 0 0 1 8 0v4" />
        </svg>
        <svg v-else-if="modeBadge === 'mediux'" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4">
          <line x1="6" y1="20" x2="6" y2="12" />
          <line x1="12" y1="20" x2="12" y2="4" />
          <line x1="18" y1="20" x2="18" y2="8" />
        </svg>
        <svg v-else width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4">
          <polygon points="12 2 2 7 12 12 22 7 12 2" />
          <polyline points="2 12 12 17 22 12" />
        </svg>
      </span>
      <button class="refresh-btn" title="Refresh poster" @click.stop="emit('refresh')">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <polyline points="23 4 23 10 17 10" />
          <polyline points="1 20 1 14 7 14" />
          <path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15" />
        </svg>
      </button>

      <!-- Resend button (only when cached poster exists) -->
      <button
        v-if="hasCachedPoster && resendState === 'idle'"
        class="resend-btn"
        title="Resend previously generated poster to Plex"
        @click.stop="onResendClick($event)"
      >
        <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2">
          <line x1="22" y1="2" x2="11" y2="13" />
          <polygon points="22 2 15 22 11 13 2 9 22 2" />
        </svg>
      </button>

      <!-- Loading state -->
      <div v-if="resendState === 'loading'" class="resend-feedback" @click.stop>
        <svg class="spin" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M21 12a9 9 0 1 1-6.219-8.56" />
        </svg>
      </div>

      <!-- Done state -->
      <div v-if="resendState === 'done'" class="resend-feedback done" @click.stop>
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5">
          <polyline class="sp-check" points="20 6 9 17 4 12" />
        </svg>
      </div>

      <!-- Error state -->
      <div v-if="resendState === 'error'" class="resend-feedback error" @click.stop>
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5">
          <line x1="18" y1="6" x2="6" y2="18" /><line x1="6" y1="6" x2="18" y2="18" />
        </svg>
      </div>
    </div>
    <div class="meta">
      <p class="title">{{ title }}</p>
      <p class="edition" :class="{ 'edition-empty': !edition }">{{ edition || ' ' }}</p>
      <div class="meta-row">
        <p class="muted">{{ year }}</p>
        <div v-if="serverBadges.length" class="server-icons" :title="`Also on: ${serverBadges.map(displayServerLabel).join(', ')}`">
          <img
            v-for="s in serverBadges"
            :key="s"
            :src="serverIconSrc(s)"
            :alt="displayServerLabel(s)"
            :title="displayServerLabel(s)"
            class="server-icon"
          />
        </div>
      </div>
    </div>
  </article>

  <!-- Teleported to <body> so the modal isn't clipped/mispositioned by the card's
       hover transform (a transformed ancestor creates a new containing block for
       position:fixed descendants). -->
  <Teleport to="body">
    <ResendPreviewModal
      :is-open="resendState === 'previewing'"
      :rating-key="ratingKey || ''"
      :cache-rating-key="cacheRatingKey"
      :title="title"
      :is-tv="isTV ?? false"
      :linked-servers="linkedServers"
      @close="cancelPreview"
      @confirm="doResend"
    />
  </Teleport>
</template>

<style scoped>
.card {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 0;
  border-radius: 8px;
  background: transparent;
  border: 0;
  cursor: pointer;
  transition: background-color 0.2s ease, border-color 0.2s ease, color 0.2s ease, opacity 0.2s ease, transform 0.2s ease, box-shadow 0.2s ease;
}

.card:hover {
  transform: translateY(-1px);
}

.thumb {
  aspect-ratio: 2 / 3;
  border-radius: 6px;
  background-size: cover;
  background-position: center;
  background-color: var(--surface-soft);
  position: relative;
  overflow: hidden;
  box-shadow: 0 0 0 1px rgba(255, 255, 255, 0.06);
}

/* --- server icons (below the poster, next to the year) -- deliberately NOT
   an overlay on the thumb anymore (see CLAUDE.md's multi-server Quirks):
   the user asked for identification without blocking the artwork, so this
   sits in the text metadata row instead of on top of the image. Real
   official brand marks (frontend/public/icons/, simple-icons-sourced --
   see serverIconSrc() above), not hand-drawn shapes. --- */
.meta-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
}

.server-icons {
  display: flex;
  align-items: center;
  gap: 5px;
}

.server-icon {
  display: block;
  width: 13px;
  height: 13px;
}

/* --- refresh button (top-right) --- */
.refresh-btn {
  position: absolute;
  top: 8px;
  right: 8px;
  padding: 6px;
  border-radius: 8px;
  background: rgba(0, 0, 0, 0.45);
  backdrop-filter: blur(8px);
  color: #d7e6ff;
  font-size: var(--fs-caption);
  font-weight: 600;
  border: 1px solid rgba(255, 255, 255, 0.12);
  opacity: 0;
  transform: translateY(-6px);
  transition: background-color 0.18s ease, border-color 0.18s ease, color 0.18s ease, opacity 0.18s ease, transform 0.18s ease, box-shadow 0.18s ease;
  cursor: pointer;
}

.refresh-btn:hover {
  background: rgba(61, 214, 183, 0.18);
  color: #3dd6b7;
  border-color: rgba(61, 214, 183, 0.5);
}

.card:hover .refresh-btn {
  opacity: 1;
  transform: translateY(0);
}

/* --- poster mode badge (bottom-right; none for Full) --- */
.mode-badge {
  position: absolute;
  bottom: 8px;
  right: 8px;
  z-index: 2;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 22px;
  height: 22px;
  border-radius: 999px;
  background: rgba(0, 0, 0, 0.6);
  border: 1px solid rgba(255, 255, 255, 0.2);
  color: #d7e6ff;
}

.mode-badge.mode-overlay {
  color: #3dd6b7;
  border-color: rgba(61, 214, 183, 0.55);
}

.mode-badge.mode-warning {
  color: #ffb020;
  border-color: rgba(255, 176, 32, 0.7);
  background: rgba(60, 36, 0, 0.75);
}

.mode-badge.mode-mediux {
  color: #a78bfa;
  border-color: rgba(167, 139, 250, 0.55);
}

.mode-badge.mode-lock {
  color: #fbbf24;
  border-color: rgba(251, 191, 36, 0.55);
}

/* --- resend button (bottom-left) --- */
.changed-badge {
  position: absolute;
  top: 8px;
  left: 8px;
  z-index: 2;
  padding: 2px 8px;
  border-radius: 999px;
  border: 1px solid rgba(251, 191, 36, 0.6);
  background: rgba(30, 22, 6, 0.75);
  color: #fbbf24;
  font-size: var(--fs-caption);
  font-weight: 600;
  cursor: pointer;
}

.changed-badge:hover {
  background: rgba(60, 44, 10, 0.9);
}

.resend-btn {
  position: absolute;
  bottom: 8px;
  left: 8px;
  padding: 6px;
  border-radius: 8px;
  background: rgba(0, 0, 0, 0.45);
  backdrop-filter: blur(8px);
  color: #d7e6ff;
  border: 1px solid rgba(255, 255, 255, 0.12);
  opacity: 0;
  transform: translateY(6px);
  transition: background-color 0.18s ease, border-color 0.18s ease, color 0.18s ease, opacity 0.18s ease, transform 0.18s ease, box-shadow 0.18s ease;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
}

.resend-btn:hover {
  background: rgba(91, 141, 238, 0.25);
  color: #8ab4f8;
  border-color: rgba(91, 141, 238, 0.5);
}

.card:hover .resend-btn {
  opacity: 1;
  transform: translateY(0);
}

/* --- loading/done/error feedback --- */
.resend-feedback {
  position: absolute;
  bottom: 8px;
  left: 8px;
  width: 30px;
  height: 30px;
  border-radius: 8px;
  background: rgba(0, 0, 0, 0.6);
  backdrop-filter: blur(6px);
  border: 1px solid rgba(255, 255, 255, 0.12);
  display: flex;
  align-items: center;
  justify-content: center;
  color: #d7e6ff;
}

.resend-feedback.done {
  background: rgba(61, 214, 183, 0.2);
  border-color: rgba(61, 214, 183, 0.5);
  color: #3dd6b7;
}

.resend-feedback.error {
  background: rgba(255, 107, 107, 0.2);
  border-color: rgba(255, 107, 107, 0.5);
  color: #ff6b6b;
}

@keyframes spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}

.spin {
  animation: spin 0.8s linear infinite;
}

.meta .title {
  font-weight: 600;
  font-size: var(--fs-body);
  color: #eef2ff;
  line-height: 1.3;
  overflow: hidden;
  text-overflow: ellipsis;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  /* Always reserves 2 lines' worth of height, even for a 1-line title --
     otherwise a shorter title left .meta-row (year + server icons) sitting
     at a different vertical offset card-to-card, which is exactly what the
     user flagged as icons looking misaligned across the grid. */
  min-height: calc(1.3em * 2);
}

.edition {
  color: var(--muted);
  font-size: var(--fs-caption);
  font-weight: 400;
  font-style: italic;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  /* Always rendered (a non-breaking space when there's no real edition, see
     the template) so this line's height is reserved on every card -- same
     alignment reasoning as .title's min-height above. */
  line-height: 1.4;
}

.edition-empty {
  visibility: hidden;
}

.muted {
  color: var(--muted);
  font-size: var(--fs-meta);
  font-weight: 500;
}

/* Mobile responsive styles */
@media (max-width: 900px) {
  .card {
    gap: 8px;
    padding: 8px;
    border-radius: 10px;
  }

  .thumb {
    border-radius: 8px;
  }

  .refresh-btn {
    opacity: 1;
    transform: translateY(0);
    top: 6px;
    right: 6px;
    padding: 5px;
    border-radius: 6px;
  }

  .resend-btn {
    opacity: 1;
    transform: translateY(0);
    bottom: 6px;
    left: 6px;
    padding: 5px;
    border-radius: 6px;
  }

  .meta .title {
    font-size: var(--fs-small);
  }

  .muted {
    font-size: var(--fs-caption);
  }
}

@media (max-width: 600px) {
  .card {
    gap: 6px;
    padding: 6px;
    border-radius: 8px;
  }

  .card:hover {
    transform: none;
  }

  .thumb {
    border-radius: 6px;
    box-shadow: 0 2px 8px rgba(0, 0, 0, 0.25);
  }

  .refresh-btn {
    top: 4px;
    right: 4px;
    padding: 4px;
    border-radius: 4px;
  }

  .refresh-btn svg {
    width: 12px;
    height: 12px;
  }

  .resend-btn {
    bottom: 4px;
    left: 4px;
    padding: 4px;
    border-radius: 4px;
  }

  .resend-btn svg {
    width: 11px;
    height: 11px;
  }

  .meta .title {
    font-size: var(--fs-caption);
    -webkit-line-clamp: 1;
  }

  .muted {
    font-size: var(--fs-caption);
  }
}
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .refresh-btn:hover { color: color-mix(in srgb, #3dd6b7 55%, black); }
:root[data-theme='light'] .mode-badge.mode-overlay { color: color-mix(in srgb, #3dd6b7 55%, black); }
:root[data-theme='light'] .mode-badge.mode-mediux { color: var(--text-secondary); }
:root[data-theme='light'] .mode-badge.mode-lock { color: color-mix(in srgb, #fbbf24 55%, black); }
:root[data-theme='light'] .changed-badge, :root[data-theme='light'] .changed-badge:hover { background: rgba(0, 0, 0, 0.75); color: #fbbf24; }
:root[data-theme='light'] .resend-btn:hover { color: var(--text-secondary); }
:root[data-theme='light'] .resend-feedback.done { color: color-mix(in srgb, #3dd6b7 55%, black); }
:root[data-theme='light'] .resend-feedback.error { color: color-mix(in srgb, #ff6b6b 55%, black); }
:root[data-theme='light'] .meta .title { color: var(--text-primary); }
</style>

<style scoped>
.card:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.card.selecting { user-select: none; }
.card.selected { outline: 2px solid var(--accent); outline-offset: 3px; border-radius: var(--radius-md); }
.card.selecting .refresh-btn, .card.selecting .resend-btn, .card.selecting .changed-badge { display: none; }
.tick {
  position: absolute; top: 8px; left: 8px; z-index: 5; width: 24px; height: 24px; border-radius: var(--radius-sm);
  display: flex; align-items: center; justify-content: center; font-weight: 700;
  background: rgba(0, 0, 0, 0.6); border: 2px solid #fff; color: #fff;
}
.card.selected .tick { background: var(--accent); border-color: var(--accent); color: var(--accent-contrast); }
</style>
