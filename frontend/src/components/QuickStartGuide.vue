<script setup lang="ts">
import { computed } from 'vue'

// serverless: no media server is connected, so only the pages that exist in
// that mode are shown (no libraries, Batch Edit or Local Assets).
const props = defineProps<{ serverless?: boolean }>()
const emit = defineEmits<{ (e: 'done'): void }>()

const SERVERLESS_FEATURES = [
  {
    icon: '🔌',
    name: 'Poster API',
    desc: 'Copy a poster URL into apps like Ether. They ask for a poster by TMDb id and Simposter renders it with your preset.',
    nav: 'Poster API',
  },
  {
    icon: '📌',
    name: 'Hand-tune a poster',
    desc: 'Search any movie or show, open it in the editor, adjust it, then Pin to Poster API so that version is always served.',
    nav: 'Poster API → Add poster',
  },
  {
    icon: '🎨',
    name: 'Presets',
    desc: 'Create and customize presets: logo position, poster effects, text overlays, and fallback behaviour.',
    nav: 'Presets',
  },
  {
    icon: '📐',
    name: 'Overlay Manager',
    desc: 'Add badges and overlays on top of posters, like ratings, studios and streaming services.',
    nav: 'Overlay Manager',
  },
  {
    icon: '💾',
    name: 'Backup & Restore',
    desc: 'Export your presets, overlays, settings and pinned posters so you can restore or share them easily.',
    nav: 'Settings → Advanced',
  },
  {
    icon: '🖥️',
    name: 'Add a media server later',
    desc: 'Connect Plex, Jellyfin or Emby any time to unlock libraries, Batch Edit and sending posters to your server.',
    nav: 'Settings → Media Servers',
  },
] as const

const SERVER_FEATURES = [
  {
    icon: '🎬',
    name: 'Movie & TV Libraries',
    desc: 'Your poster grid. Click any title to open the editor, pick artwork, adjust the logo, and send it to your server.',
    nav: 'Movies / TV Shows',
  },
  {
    icon: '✏️',
    name: 'Batch Edit',
    desc: 'Generate posters for your entire library at once using a single preset. Great for a fresh start.',
    nav: 'Batch Edit',
  },
  {
    icon: '🎨',
    name: 'Presets',
    desc: 'Create and customize presets: logo position, poster effects, text overlays, and fallback behaviour.',
    nav: 'Presets',
  },
  {
    icon: '📐',
    name: 'Overlay Manager',
    desc: 'Add metadata badges on top of posters: resolution, codec, audio format, edition, and more.',
    nav: 'Overlay Manager',
  },
  {
    icon: '🗂️',
    name: 'Local Assets',
    desc: 'Browse every poster Simposter has saved to disk. Send any saved poster to your server again any time.',
    nav: 'Local Assets',
  },
  {
    icon: '💾',
    name: 'Backup & Restore',
    desc: 'Export your presets and settings to a JSON file so you can restore or share them easily.',
    nav: 'Settings → Backup',
  },
] as const

const features = computed(() => (props.serverless ? SERVERLESS_FEATURES : SERVER_FEATURES))
</script>

<template>
  <Teleport to="body">
    <div class="modal-overlay qs-backdrop">
      <div class="qs-modal">
        <div class="qs-header">
          <div class="qs-icon">🗺️</div>
          <div>
            <h2 class="qs-title">Quick start guide</h2>
            <p class="qs-sub">Here's a quick overview of what Simposter can do.</p>
          </div>
        </div>

        <div class="qs-grid">
          <div v-for="f in features" :key="f.name" class="qs-card">
            <div class="qs-card-icon">{{ f.icon }}</div>
            <div class="qs-card-name">{{ f.name }}</div>
            <div class="qs-card-desc">{{ f.desc }}</div>
            <div class="qs-card-nav">{{ f.nav }}</div>
          </div>
        </div>

        <div class="qs-actions">
          <button type="button" class="btn-plex qs-btn-primary" @click="emit('done')">Let's go!</button>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.qs-backdrop {
  position: fixed;
  inset: 0;
  z-index: 9000;
  background: rgba(0, 0, 0, 0.75);
  backdrop-filter: blur(6px);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
}

.qs-modal {
  background: var(--surface);
  border: 1px solid color-mix(in srgb, var(--text-primary) 10%, transparent);
  border-radius: 16px;
  padding: 28px 28px 22px;
  width: 100%;
  max-width: 580px;
  max-height: 90vh;
  overflow-y: auto;
  box-shadow: 0 24px 64px rgba(0, 0, 0, 0.6);
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.qs-header {
  display: flex;
  align-items: center;
  gap: 14px;
}

.qs-icon { font-size: 32px; flex-shrink: 0; }
.qs-title { margin: 0 0 2px; font-size: var(--fs-heading); font-weight: 700; color: var(--text-primary); }
.qs-sub { margin: 0; font-size: var(--fs-small); color: var(--text-secondary); }

.qs-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
}

.qs-card {
  background: color-mix(in srgb, var(--text-primary) 3%, transparent);
  border: 1px solid color-mix(in srgb, var(--text-primary) 8%, transparent);
  border-radius: 10px;
  padding: 14px;
  display: flex;
  flex-direction: column;
  gap: 5px;
  transition: border-color 0.15s, background 0.15s;
}
.qs-card:hover {
  border-color: color-mix(in srgb, var(--accent) 25%, transparent);
  background: color-mix(in srgb, var(--accent) 4%, transparent);
}

.qs-card-icon { font-size: var(--fs-heading); line-height: 1; }
.qs-card-name { font-size: var(--fs-small); font-weight: 700; color: var(--text-primary); }
.qs-card-desc { font-size: var(--fs-meta); color: var(--text-secondary); line-height: 1.45; flex: 1; }
.qs-card-nav {
  font-size: var(--fs-caption); font-weight: 600;
  color: var(--accent);
  margin-top: 4px;
}

.qs-actions {
  display: flex;
  justify-content: flex-end;
  padding-top: 4px;
  border-top: 1px solid color-mix(in srgb, var(--text-primary) 6%, transparent);
}

.qs-btn-primary {
  padding: 9px 28px;
  background: var(--accent);
  color: var(--accent-contrast);
  border: none;
  border-radius: 8px;
  font-size: var(--fs-body);
  font-weight: 700;
  cursor: pointer;
  transition: opacity 0.15s;
}
.qs-btn-primary:hover { opacity: 0.88; }

@media (max-width: 480px) {
  .qs-grid { grid-template-columns: 1fr; }
  .qs-modal { padding: 20px 16px 18px; }
}
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .qs-modal { background: var(--surface-soft); }
:root[data-theme='light'] .qs-title { color: var(--text-primary); }
:root[data-theme='light'] .qs-sub { color: var(--text-secondary); }
:root[data-theme='light'] .qs-card-name { color: var(--text-primary); }
:root[data-theme='light'] .qs-card-desc { color: var(--text-secondary); }
:root[data-theme='light'] .qs-card-nav { color: color-mix(in srgb, var(--accent) 75%, black); }
</style>
