<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { APP_VERSION } from '../version'
import { releaseNotes, type ReleaseNote } from '../releaseNotes'
import { majorReleases, type MajorRelease } from '../majorReleases'
import { compareVersions, lastSeenVersion, markVersionSeen } from '@/services/lastSeenVersion'

const emit = defineEmits<{
  (e: 'view-full-changelog'): void
}>()

const visible = ref(false)
const missedNotes = ref<ReleaseNote[]>([])
// Milestones crossed since the last visit, newest first (at most two).
const activeMajorReleases = ref<MajorRelease[]>([])

onMounted(() => {
  const lastSeen = lastSeenVersion()
  if (lastSeen === APP_VERSION) return

  // A returning user (has a lastSeen) whose last visit predates a curated major-
  // release milestone gets that highlight reel instead of the granular per-version
  // dump below — crossing dozens of versions at once is exactly what majorReleases.ts
  // exists for. Fresh installs (no lastSeen) skip this — onboarding already covers
  // the intro for them, they don't need a "look what you missed" tour of the past.
  if (lastSeen) {
    // Every milestone crossed, newest first, so someone coming from main sees
    // both Jellyfin/Emby and the overlay overhaul, while someone coming from
    // webui-overhaul-dev (already past v1.7.0) sees only the overlays. Capped at
    // three (main at v1.8.28 crosses v1.8.29, v1.8.50 and v1.8.84) so a very old
    // install doesn't get a wall of tours. The newest three are kept, then shown
    // oldest first so the pages read in the order the features arrived.
    const crossed = [...majorReleases].reverse().filter(
      (m) => compareVersions(APP_VERSION, m.version) >= 0 && compareVersions(lastSeen, m.version) < 0
    ).slice(0, 3).reverse()
    if (crossed.length) {
      activeMajorReleases.value = crossed
      visible.value = true
      return
    }
  }

  // Collect all release notes newer than the last seen version.
  // releaseNotes is ordered newest-first. If no lastSeen, only show the current version.
  const notes: ReleaseNote[] = []
  for (const note of releaseNotes) {
    // Compare, don't match: the last seen version may be a test build (-beta.N)
    // that isn't in this list.
    if (lastSeen && compareVersions(note.version, lastSeen) <= 0) break
    notes.push(note)
  }

  // If user has never seen any version, just show the latest. Same when the last
  // seen version is newer than this app (a build that was taken back, v2.0.3):
  // it isn't in this list, so the loop above would collect every note.
  if ((!lastSeen || compareVersions(lastSeen, APP_VERSION) > 0) && notes.length > 1) {
    notes.length = 1
  }

  if (notes.length === 0) return

  missedNotes.value = notes
  visible.value = true
})

function dismiss() {
  void markVersionSeen(APP_VERSION)
  visible.value = false
}

function viewFullChangelog() {
  dismiss()
  emit('view-full-changelog')
}
</script>

<template>
  <Teleport to="body">
    <!-- Major-release highlight reel -->
    <div v-if="visible && activeMajorReleases.length" class="announcement-overlay" @click.self="dismiss">
      <div class="announcement-modal major glass">
        <div class="announcement-header major-header">
          <div>
            <span class="major-eyebrow">{{ activeMajorReleases.length > 1 ? 'Major Updates' : 'Major Update' }}</span>
            <h2>{{ activeMajorReleases.length > 2 ? 'What’s new since your last update' : activeMajorReleases.map(m => m.title).join(' + ') }}</h2>
          </div>
          <button class="close-btn" @click="dismiss">&times;</button>
        </div>
        <div class="announcement-body">
          <template v-for="m in activeMajorReleases" :key="m.version">
            <h3 v-if="activeMajorReleases.length > 1" class="major-section-title">{{ m.title }}</h3>
            <p class="major-intro">{{ m.intro }}</p>
            <div class="highlight-grid">
              <div v-for="h in m.highlights" :key="h.title" class="highlight-card">
                <div v-if="h.icon" class="highlight-icon">{{ h.icon }}</div>
                <div class="highlight-title">{{ h.title }}</div>
                <div class="highlight-desc">{{ h.description }}</div>
              </div>
            </div>
            <template v-if="m.moved?.length">
              <h3 class="moved-title">Where did it go?</h3>
              <dl class="moved">
                <template v-for="x in m.moved" :key="x.from"><dt>{{ x.from }}</dt><dd>{{ x.to }}</dd></template>
              </dl>
            </template>
          </template>
        </div>
        <div class="announcement-footer">
          <button class="btn-link" @click="viewFullChangelog">View full changelog</button>
          <button class="btn-dismiss" @click="dismiss">Got it</button>
        </div>
      </div>
    </div>

    <!-- Regular per-version "what's new" -->
    <div v-else-if="visible && missedNotes.length" class="announcement-overlay" @click.self="dismiss">
      <div class="announcement-modal glass">
        <div class="announcement-header">
          <h2 v-if="missedNotes.length === 1">What's New in {{ missedNotes[0]!.version }}</h2>
          <h2 v-else>What's New</h2>
          <button class="close-btn" @click="dismiss">&times;</button>
        </div>
        <div class="announcement-body">
          <div v-for="note in missedNotes" :key="note.version" class="version-block">
            <div v-if="missedNotes.length > 1" class="version-header">
              <span class="version-badge">{{ note.version }}</span>
              <span class="release-date">{{ note.date }}</span>
            </div>
            <p v-else class="release-date">{{ note.date }}</p>
            <div v-for="section in note.sections" :key="section.title" class="release-section">
              <h3>{{ section.title }}</h3>
              <ul>
                <li v-for="item in section.items" :key="item">{{ item }}</li>
              </ul>
            </div>
          </div>
        </div>
        <div class="announcement-footer">
          <button class="btn-dismiss" @click="dismiss">Got it</button>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.announcement-overlay {
  position: fixed;
  inset: 0;
  z-index: 2000;
  display: flex;
  align-items: center;
  justify-content: center;
  background: rgba(0, 0, 0, 0.6);
  animation: fadeIn 0.2s ease;
}

.announcement-modal {
  width: 90%;
  max-width: 520px;
  max-height: 80vh;
  display: flex;
  flex-direction: column;
  animation: modalIn 0.25s ease;
}

.announcement-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 20px 24px 12px;
  border-bottom: 1px solid var(--border);
}

.announcement-header h2 {
  margin: 0;
  font-size: var(--fs-title);
  font-weight: 700;
  color: var(--accent);
}

.close-btn {
  background: none;
  border: none;
  color: #8892b0;
  font-size: var(--fs-heading);
  cursor: pointer;
  padding: 0 4px;
  line-height: 1;
  transition: color 0.2s ease;
}

.close-btn:hover {
  color: #fff;
}

.announcement-body {
  padding: 16px 24px;
  overflow-y: auto;
  flex: 1;
}

.release-date {
  margin: 0 0 16px;
  font-size: var(--fs-small);
  color: #8892b0;
}

.version-block {
  margin-bottom: 20px;
  padding-bottom: 16px;
  border-bottom: 1px solid var(--border);
}

.version-block:last-child {
  margin-bottom: 0;
  padding-bottom: 0;
  border-bottom: none;
}

.version-header {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 12px;
}

.version-badge {
  background: var(--accent);
  color: #fff;
  font-size: var(--fs-meta);
  font-weight: 700;
  padding: 3px 10px;
  border-radius: 6px;
  letter-spacing: 0.3px;
}

.release-section {
  margin-bottom: 16px;
}

.release-section:last-child {
  margin-bottom: 0;
}

.release-section h3 {
  margin: 0 0 8px;
  font-size: var(--fs-body);
  font-weight: 600;
  color: var(--accent-2);
}

.release-section ul {
  margin: 0;
  padding-left: 20px;
  list-style: disc;
}

.release-section li {
  margin-bottom: 6px;
  font-size: var(--fs-body);
  color: #c9d1e3;
  line-height: 1.5;
}

.release-section li:last-child {
  margin-bottom: 0;
}

.announcement-footer {
  padding: 12px 24px 20px;
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 12px;
  border-top: 1px solid var(--border);
}

.btn-link {
  background: none;
  border: none;
  color: #8892b0;
  font-size: var(--fs-small);
  font-weight: 600;
  cursor: pointer;
  padding: 8px 4px;
  margin-right: auto;
  transition: color 0.15s ease;
}

.btn-link:hover {
  color: var(--accent-2);
  text-decoration: underline;
}

/* ── Major release highlight reel ───────────────────────────────────────── */

.announcement-modal.major {
  max-width: 720px;
}

.major-header {
  align-items: flex-start;
}

.major-eyebrow {
  display: block;
  font-size: var(--fs-caption);
  font-weight: 700;
  color: var(--accent-2);
  margin-bottom: 4px;
}

.major-header h2 {
  font-size: var(--fs-heading);
}

.major-intro {
  margin: 0 0 20px;
  font-size: var(--fs-body);
  line-height: 1.6;
  color: #c9d1e3;
}

.highlight-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 14px;
}

@media (max-width: 640px) {
  .highlight-grid {
    grid-template-columns: 1fr;
  }
}

.highlight-card {
  background: rgba(255, 255, 255, 0.03);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 16px;
}

.highlight-icon {
  font-size: var(--fs-page);
  margin-bottom: 8px;
}

.highlight-title {
  font-size: var(--fs-body);
  font-weight: 700;
  color: #eef2ff;
  margin-bottom: 6px;
}

.highlight-desc {
  font-size: var(--fs-small);
  line-height: 1.5;
  color: #a9b2c8;
}

:root[data-theme='light'] .major-intro {
  color: #4a5568;
}

:root[data-theme='light'] .highlight-desc {
  color: #718096;
}

:root[data-theme='light'] .btn-link {
  color: #718096;
}

.btn-dismiss {
  background: var(--accent);
  color: #fff;
  border: none;
  padding: 10px 28px;
  border-radius: 10px;
  font-weight: 600;
  font-size: var(--fs-body);
  cursor: pointer;
  transition: transform 0.15s ease, box-shadow 0.15s ease;
  box-shadow: 0 4px 14px rgba(61, 214, 183, 0.15);
}

.btn-dismiss:hover {
  transform: translateY(-1px);
  box-shadow: 0 6px 20px rgba(61, 214, 183, 0.25);
}

@keyframes modalIn {
  from {
    opacity: 0;
    transform: scale(0.95) translateY(8px);
  }
  to {
    opacity: 1;
    transform: scale(1) translateY(0);
  }
}

/* Light theme overrides */
:root[data-theme='light'] .release-section li {
  color: #4a5568;
}

:root[data-theme='light'] .close-btn:hover {
  color: #1a202c;
}

:root[data-theme='light'] .release-date {
  color: #718096;
}
.major-section-title {
  margin: 18px 0 6px;
  font-size: var(--fs-lead);
  color: var(--text-primary);
}

.major-section-title:first-child {
  margin-top: 0;
}

.moved-title { margin: var(--space-5) 0 var(--space-2); font-size: var(--fs-body); font-weight: 600; color: var(--text-primary); }
.moved { display: grid; grid-template-columns: minmax(0, 2fr) minmax(0, 3fr); margin: 0; font-size: var(--fs-small); }
.moved dt, .moved dd { margin: 0; padding: 8px 0; border-top: 1px solid var(--border); }
.moved dt { padding-right: var(--space-3); color: var(--text-secondary); }
.moved dd { color: var(--text-primary); }
@media (max-width: 480px) { .moved { grid-template-columns: 1fr; } .moved dt { padding: 8px 0 0; } .moved dd { padding: 2px 0 8px; border-top: 0; } }
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .announcement-header h2 { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .close-btn { color: var(--text-secondary); }
:root[data-theme='light'] .highlight-title { color: var(--text-primary); }
</style>
