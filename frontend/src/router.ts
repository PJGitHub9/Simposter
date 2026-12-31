import { createRouter, createWebHistory } from 'vue-router'
import MoviesView from './views/MoviesView.vue'
import { useSettingsStore } from './stores/settings'
import { useServerless } from './composables/useServerless'
// Every other page loads when first opened, so the first visit downloads less.
const TvShowsView = () => import('./views/TvShowsView.vue')
const SettingsView = () => import('./views/SettingsView.vue')
const LogsView = () => import('./views/LogsView.vue')
const HelpView = () => import('./views/HelpView.vue')
const BatchEditView = () => import('./views/BatchEditView.vue')
const TvBatchEditView = () => import('./views/TvBatchEditView.vue')
const LocalAssetsView = () => import('./views/LocalAssetsView.vue')
const CollectionsView = () => import('./views/CollectionsView.vue')
const TemplateManagerView = () => import('./views/TemplateManagerView.vue')
const HistoryView = () => import('./views/HistoryView.vue')
const BackupRestoreView = () => import('./views/BackupRestoreView.vue')
const OverlayConfigManagerView = () => import('./views/OverlayConfigManagerView.vue')
const LogosView = () => import('./views/LogosView.vue')
const BackdropsView = () => import('./views/BackdropsView.vue')
const SquareArtView = () => import('./views/SquareArtView.vue')
const ThumbArtView = () => import('./views/ThumbArtView.vue')
const MediaMirrorView = () => import('./views/MediaMirrorView.vue')
const PosterImportView = () => import('./views/PosterImportView.vue')
const OverlayRefreshView = () => import('./views/OverlayRefreshView.vue')
const PosterApiView = () => import('./views/PosterApiView.vue')
const HomeView = () => import('./views/HomeView.vue')
const StartersView = () => import('./views/StartersView.vue')
const SystemStatusView = () => import('./views/system/SystemStatusView.vue')
const SystemTasksView = () => import('./views/system/SystemTasksView.vue')
const SystemStorageView = () => import('./views/system/SystemStorageView.vue')
const SystemBackupsView = () => import('./views/system/SystemBackupsView.vue')
const SystemUpdatesView = () => import('./views/system/SystemUpdatesView.vue')
const BoxsetsView = () => import('./views/BoxsetsView.vue')

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', alias: '/home', name: 'home', component: HomeView },
    { path: '/movies', name: 'movies', component: MoviesView },
    { path: '/movies/batch-edit', name: 'batch-edit', component: BatchEditView },
    { path: '/movies/boxsets', name: 'boxsets', component: BoxsetsView },
    { path: '/movies/collections', name: 'collections', component: CollectionsView },
    { path: '/movies/local-assets', name: 'local-assets', component: LocalAssetsView },
    { path: '/movies/logos', name: 'logos', component: LogosView },
    { path: '/movies/backdrops', name: 'backdrops', component: BackdropsView },
    { path: '/movies/square-art', name: 'square-art', component: SquareArtView },
    { path: '/movies/thumb-art', name: 'thumb-art', component: ThumbArtView },
    { path: '/movies/media-mirror', name: 'media-mirror', component: MediaMirrorView },
    { path: '/movies/poster-import', name: 'poster-import', component: PosterImportView },
    { path: '/movies/overlay-refresh', name: 'overlay-refresh', component: OverlayRefreshView },
    { path: '/tv-shows', name: 'tv-shows', component: TvShowsView },
    { path: '/tv-shows/batch-edit', name: 'tv-batch-edit', component: TvBatchEditView },
    { path: '/tv-shows/boxsets', name: 'tv-boxsets', component: BoxsetsView },
    { path: '/tv-shows/collections', name: 'tv-collections', component: CollectionsView },
    { path: '/tv-shows/local-assets', name: 'tv-local-assets', component: LocalAssetsView },
    { path: '/tv-shows/logos', name: 'tv-logos', component: LogosView },
    { path: '/tv-shows/backdrops', name: 'tv-backdrops', component: BackdropsView },
    { path: '/tv-shows/square-art', name: 'tv-square-art', component: SquareArtView },
    { path: '/tv-shows/thumb-art', name: 'tv-thumb-art', component: ThumbArtView },
    { path: '/tv-shows/media-mirror', name: 'tv-media-mirror', component: MediaMirrorView },
    { path: '/tv-shows/poster-import', name: 'tv-poster-import', component: PosterImportView },
    { path: '/tv-shows/overlay-refresh', name: 'tv-overlay-refresh', component: OverlayRefreshView },
    { path: '/backup', name: 'backup', component: BackupRestoreView },
    { path: '/designs', alias: ['/designs/designs', '/templates', '/presets'], name: 'template-manager', component: TemplateManagerView,
      // Overlays had this address until v2.3.0-beta.11.
      beforeEnter: to => (to.query.kind ? { name: 'overlay-config-manager', query: to.query } : true) },
    { path: '/overlays', alias: '/designs/overlays', name: 'overlay-config-manager', component: OverlayConfigManagerView },
    { path: '/history', alias: '/activity', name: 'history', component: HistoryView },
    { path: '/settings', name: 'settings', component: SettingsView },
    { path: '/poster-api', name: 'poster-api', component: PosterApiView },
    { path: '/designs/starters', name: 'starters', component: StartersView },
    { path: '/system', name: 'system', component: SystemStatusView },
    { path: '/system/tasks', name: 'system-tasks', component: SystemTasksView },
    { path: '/system/storage', name: 'system-storage', component: SystemStorageView },
    { path: '/system/backups', name: 'system-backups', component: SystemBackupsView },
    { path: '/system/updates', name: 'system-updates', component: SystemUpdatesView },
    { path: '/logs', alias: '/system/logs', name: 'logs', component: LogsView },
    { path: '/help', name: 'help', component: HelpView },
    // An unknown address used to render an empty page; send it home instead.
    { path: '/:pathMatch(.*)*', redirect: '/' }
  ]
})

// Routes that need a media server's library. In server-less mode (onboarding done, no
// server configured) they all redirect to /poster-api.
export const LIBRARY_ROUTE_NAMES = new Set([
  'movies', 'batch-edit', 'collections', 'local-assets', 'logos', 'backdrops', 'square-art',
  'thumb-art', 'media-mirror', 'overlay-refresh', 'poster-import', 'boxsets',
  'tv-shows', 'tv-batch-edit', 'tv-collections', 'tv-local-assets', 'tv-logos', 'tv-backdrops', 'tv-square-art',
  'tv-thumb-art', 'tv-media-mirror', 'tv-overlay-refresh', 'tv-poster-import', 'tv-boxsets',
  'home', 'history', 'backup'  // backup = per-library server artwork, nothing to do without a server
])

router.beforeEach(async (to) => {
  if (!LIBRARY_ROUTE_NAMES.has(String(to.name || ''))) return true
  const settings = useSettingsStore()
  if (!settings.loaded.value) {
    try { await settings.load() } catch { /* leave unredirected if settings can't load */ }
  }
  if (!settings.loaded.value) return true
  const { serverless } = useServerless()
  // onboardingCompleted is part of `serverless`, so a fresh install still reaches the wizard.
  return serverless.value ? { path: '/poster-api', replace: true } : true
})

// After an update, a page's old file may be gone from the server; reload once
// to pick up the new build instead of leaving a blank page.
router.onError((err, to) => {
  const msg = String((err as Error)?.message || err)
  if (/Failed to fetch dynamically imported module|Importing a module script failed|error loading dynamically imported module/i.test(msg)
      && !sessionStorage.getItem('simposter-chunk-reload')) {
    sessionStorage.setItem('simposter-chunk-reload', '1')
    window.location.assign(to.fullPath)
  }
})
router.afterEach(() => { sessionStorage.removeItem('simposter-chunk-reload') })
