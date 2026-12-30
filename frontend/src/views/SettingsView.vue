<script setup lang="ts">
import { useSettingsStore, type Theme, DEFAULT_CLEANUP_CATEGORIES } from '../stores/settings'
import { APP_VERSION } from '@/version'
import { useMovies } from '../composables/useMovies'
import { ref, onMounted, watch, computed, onBeforeUnmount, nextTick } from 'vue'
import { reevaluatePosterModes, ruleMatchCounts } from '@/services/posterModes'
import { getApiBase } from '@/services/apiBase'
import { libraryArrId } from '@/services/arrWebhook'
import { coveredText, syncLibraryWebhooks, syncNoPresetText, syncResultText } from '@/services/arrSync'
import { presetsCopiedText } from '@/services/arrWebhook'
import { groupsWithCopied, mappingsWithCopied, PRESETS_COPIED_EVENT, type CopiedPreset } from '@/services/libraryPresets'
import { useNotification } from '@/composables/useNotification'
import { useScanStore } from '@/stores/scan'
import { useServerless } from '@/composables/useServerless'
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router'
import { setSessionStorage, getSessionStorage } from '../composables/useSessionStorage'
import { onboardingJustSaved } from '@/composables/useOnboardingLauncher'

// Import tab components
import GeneralTab from './settings/GeneralTab.vue'
import LibrariesTab from './settings/LibrariesTab.vue'
// IntegrationsTab removed
import OutputTab from './settings/OutputTab.vue'
import PerformanceTab from './settings/PerformanceTab.vue'
import AutomationTab from './settings/AutomationTab.vue'
import AdvancedTab from './settings/AdvancedTab.vue'
import NotificationsTab from './settings/NotificationsTab.vue'
import CleanupTab from './settings/CleanupTab.vue'
import MediaServersTab from './settings/MediaServersTab.vue'
import SecurityTab from './settings/SecurityTab.vue'
import { confirmDialog } from '@/composables/useConfirm'
import PageHeader from '@/components/ui/PageHeader.vue'

interface LibraryMapping {
  id: string
  title?: string
  displayName?: string
  autoGenerateEnabled?: boolean
  autoGeneratePresetId?: string | null
  autoGenerateTemplateId?: string | null
}

interface PlexLibrary {
  title: string
  key: string
  type: string
}

interface Movie {
  title: string
  year?: number
}

const notify = useNotification()
const settings = useSettingsStore()
const { serverless } = useServerless()
const saved = ref('')
const allLibraryLabels = ref<Record<string, { type: 'movie' | 'show'; name: string; labels: string[] }>>({})
const labelsLoading = ref(false)
const { movies: moviesCache, moviesLoaded } = useMovies()
const scan = useScanStore()
const route = useRoute()
const router = useRouter()

// Active tab state - initialize from URL or default to 'general'
const activeTab = ref<'general' | 'ratings' | 'libraries' | 'media-servers' | 'output' | 'performance' | 'automation' | 'notifications' | 'advanced' | 'cleanup' | 'security'>(
  (route.query.tab as any) || 'general'
)

// Track unsaved changes
const hasUnsavedChanges = ref(false)
const initialSettingsSnapshot = ref('')
const watchersEnabled = ref(false)
// The last-saved libraryGroups list -- threaded down to LibrariesTab ->
// LibraryGroupCard so each card can show its OWN unsaved indicator (a
// per-group "Merge items" toggle, say) instead of only the whole-section
// yellow border, which is easy to miss on a page with several groups. Kept
// in sync with initialSettingsSnapshot inside captureSettingsSnapshot().
const initialLibraryGroups = ref<any[]>([])
// v1.9.161: the labels to remove as last saved, for each library's pop-out.
const initialLabelsToRemove = ref<Record<string, string[]> | undefined>(undefined)
const initialTvLabelsToRemove = ref<Record<string, string[]> | undefined>(undefined)

// Track which sections have unsaved changes
const sectionsWithChanges = ref({
  appearance: false,
  animations: false,
  output: false,
  plexConnection: false,
  movieLibraries: false,
  tvLibraries: false,
  apiKeys: false,
  imageQuality: false,
  performance: false,
  scheduler: false,
  automation: false,
  mediaServers: false,
  // Granular, per-server-type flags (mediaServers above stays as the
  // combined flag used by the "preferred server" picker) so editing just
  // the Jellyfin section in MediaServersTab.vue doesn't yellow-highlight
  // the untouched Plex/Emby sections too.
  mediaServersPlex: false,
  mediaServersJellyfin: false,
  mediaServersEmby: false,
  mediaServersSilo: false,
  arrRadarr: false,
  arrSonarr: false,
  // One flag per Settings section, all computed in checkForChanges() from the
  // saved snapshot (so a value changed back to what's saved clears it again).
  libraryDisplay: false,
  ratings: false,
  logoDefaults: false,
  labels: false,
  discord: false,
  apprise: false,
  cleanupSchedule: false,
  rateLimits: false,
  posterApi: false,
})

// Cooldown state to prevent rapid clicking
const scanCooldown = ref(false)
const scanningLibraryId = ref<string | null>(null)

// Computed property to ensure button disable state is reactive
const isScanInProgress = computed(() => scan.running.value || scan.checking.value || scanCooldown.value)

// Local state that will only be applied when save is clicked
const localTheme = ref<Theme>('neon')
const localUiAnimations = ref(false)
const localPosterDensity = ref(20)
const localDeduplicateMovies = ref(false)
const localDefaultSort = ref('added-desc')
const localTimezone = ref('UTC')
const localSaveLocation = ref('')  // Legacy, kept for backwards compatibility
const localMovieSaveLocation = ref('/config/output/{library}/{title} ({year}).jpg')
const localTvShowSaveLocation = ref('/config/output/{library}/{title} ({year}).jpg')
const localCollectionSaveLocation = ref('/config/output/{library}/Collections/{title}.jpg')
const localTvShowSaveMode = ref('flat')
const localSaveBatch = ref(false)
const localSaveToAssetFolderOnSend = ref(false)
const localDefaultLabelsToRemove = ref<Record<string, string[]>>({})
const localDefaultTvLabelsToRemove = ref<Record<string, string[]>>({})
const localPlexUrl = ref('')
const localPlexToken = ref('')
const localPlexLibrary = ref('')
const localSendLogosToPlex = ref(false)
const localLibraries = ref<LibraryMapping[]>([])
const savedLibraryIds = ref<Set<string>>(new Set())
const localTvShowLibraries = ref<LibraryMapping[]>([])
const savedTvShowLibraryIds = ref<Set<string>>(new Set())
// Library IDs confirmed-removed via LibrariesTab's Remove button (see its own confirmation
// dialog) -- cache cleanup for these is deferred until the settings save actually
// succeeds, rather than firing immediately on Remove, so a removal isn't "final" until
// you save, consistent with every other change on this page.
const pendingLibraryCacheCleanup = ref<Set<string>>(new Set())
// Media servers removed (with confirmation) in the Media Servers tab since the
// last save -- their cached data is purged only once the save succeeds, same
// "not final until saved" rule as library removal above.
const pendingServerCachePurge = ref<Set<string>>(new Set())

function onPrimaryPlexRemoved() {
  // Plex's own library mappings live here (not in the store), so the tab
  // can't clear them itself. Its library-group memberships were already
  // stripped by MediaServersTab.
  localLibraries.value = []
  localTvShowLibraries.value = []
  plexLibraries.value = []
  testConnection.value = ''
}
const localTmdbApiKey = ref('')
const localTvdbApiKey = ref('')
const localFanartApiKey = ref('')
const apiOrderLocked = ref(true)
const apiOrder = ref<string[]>(['tmdb', 'tvdb', 'fanart', 'mediux'])
const draggingSource = ref<string | null>(null)
// Image Quality
const localOutputFormat = ref('jpg')
const localJpgQuality = ref(95)
const localServerUploadFormat = ref<'png' | 'jpeg'>('png')
const localTitleCardUploadFormat = ref<'png' | 'jpeg'>('jpeg')
const localTitleCardJpgQuality = ref(85)
const localPngCompression = ref(6)
const localWebpQuality = ref(90)
// Performance
const localConcurrentRenders = ref(2)
const localTmdbRateLimit = ref(40)
const localTvdbRateLimit = ref(20)
const localMemoryLimit = ref(2048)
const localUseOverlayCache = ref(true)
const localTrustedProxies = ref('')
// Scan polling itself now lives entirely in App.vue, driven by the shared
// scan store's own visibility (see its own comment on this) -- this page
// only ever needs to flip scan.visible.value on/off, never run its own
// separate polling loop (that used to stop the moment this page unmounted,
// mid-scan, freezing the still-globally-visible overlay).

// Automation settings
const localWebhookAutoSend = ref(true)
const localWebhookAutoLabels = ref('Overlay')
const localLabelToAdd = ref('')
const localKometaCompatibility = ref(false)
const localWebhookAlwaysRegenerateSeason = ref(false)
const localWebhookSecret = ref('')
const localExistingContentMode = ref<'resend' | 'regenerate'>('regenerate')
const localRetryUntilTemplateMet = ref(false)
const localRetryIntervalHours = ref(24)
const localCleanupScheduleEnabled = ref(false)
const localCleanupScheduleCronExpression = ref('0 3 * * 0')
const localCleanupScheduleCategories = ref<string[]>([...DEFAULT_CLEANUP_CATEGORIES])
const localCleanupScheduleHistoryDays = ref(180)
const localRetryMaxAttempts = ref(0)
const localReuseCachedPosterDays = ref(0)

// Notification settings
const localDiscordEnabled = ref(false)
const localDiscordWebhookUrl = ref('')
const localDiscordNotifyLibraries = ref<string[]>([])
const localDiscordNotifyBatch = ref(true)
const localDiscordNotifyManual = ref(true)
const localDiscordNotifyWebhook = ref(true)
const localDiscordNotifyAutoGenerate = ref(true)
const localDiscordNotifyMediaMirror = ref(true)
const localDiscordNotifyMediuxFollow = ref(true)
const localDiscordNotifyAppUpdates = ref(true)
const localDiscordNotifyOverlayRefresh = ref(true)
const localAppriseEnabled = ref(false)
const localAppriseUrls = ref<string[]>([])
const localAppriseNotifyLibraries = ref<string[]>([])
const localAppriseNotifyBatch = ref(true)
const localAppriseNotifyManual = ref(true)
const localAppriseNotifyWebhook = ref(true)
const localAppriseNotifyAutoGenerate = ref(true)
const localAppriseNotifyMediaMirror = ref(true)
const localAppriseNotifyMediuxFollow = ref(true)
const localAppriseNotifyAppUpdates = ref(true)
const localAppriseNotifyOverlayRefresh = ref(true)

// API key testing
const testingApiKeys = ref<Record<string, boolean>>({})
const apiKeyTestResults = ref<Record<string, string>>({})

// Scheduler - using local refs that sync with store
const localSchedulerEnabled = ref(false)
const localSchedulerCronExpression = ref('0 1 * * *')
const localSchedulerLibraryIds = ref<string[]>([])
const schedulerNextRun = ref<string | null>(null)
const schedulerStatus = ref<string>('not_initialized')

// DB import/export states
const dbExporting = ref(false)
const dbImporting = ref(false)
const dbExportIncludeSecrets = ref(true)
const showDbImportModal = ref(false)
const dbImportText = ref('')

// Presets data for tag mappings
const presets = ref<Record<string, Record<string, any>>>({})

// Integration testing states (tracks by instance ID)
const testingInstances = ref<Set<string>>(new Set())
const testResults = ref<Record<string, string>>({})

// API key testing states
const testTmdbApiKey = ref<() => Promise<void>>()
const testTvdbApiKey = ref<() => Promise<void>>()
const testFanartApiKey = ref<() => Promise<void>>()
const testTmdbResult = ref('')
const testTvdbResult = ref('')
const testFanartResult = ref('')
const testTmdbLoading = ref(false)
const testTvdbLoading = ref(false)
const testFanartLoading = ref(false)

const testConnection = ref('')
const testConnectionLoading = ref(false)
const plexLibraries = ref<Array<{ title: string; key: string; type: string }>>([])

const loadLocalSettings = async () => {
  watchersEnabled.value = false

  localTheme.value = settings.theme.value
  localUiAnimations.value = settings.uiAnimations.value
  // The saved source order (it was never loaded here, so the page always showed
  // the default and the next save wrote the default back).
  apiOrder.value = Array.isArray(settings.apiOrder.value) && settings.apiOrder.value.length
    ? [...settings.apiOrder.value] : ['tmdb', 'tvdb', 'fanart', 'mediux']
  localPosterDensity.value = settings.posterDensity.value
  localDeduplicateMovies.value = settings.deduplicateMovies.value
  localDefaultSort.value = settings.defaultSort.value || 'added-desc'
  localTimezone.value = settings.timezone.value || 'UTC'
  localSaveLocation.value = settings.saveLocation.value
  localMovieSaveLocation.value = settings.movieSaveLocation.value
  localTvShowSaveLocation.value = settings.tvShowSaveLocation.value
  localCollectionSaveLocation.value = settings.collectionSaveLocation.value
  localTvShowSaveMode.value = settings.tvShowSaveMode.value || 'flat'
  localSaveBatch.value = settings.saveBatchInSubfolder.value
  localSaveToAssetFolderOnSend.value = settings.saveToAssetFolderOnSend.value
  localDefaultLabelsToRemove.value = JSON.parse(JSON.stringify(settings.defaultLabelsToRemove.value))
  localDefaultTvLabelsToRemove.value = JSON.parse(JSON.stringify(settings.defaultTvLabelsToRemove.value))
  localPlexUrl.value = settings.plex.value.url
  localPlexToken.value = settings.plex.value.token
  localPlexLibrary.value = settings.plex.value.movieLibraryName || ''
  localSendLogosToPlex.value = (settings.plex.value as any).sendLogosToPlex ?? false

  // Load movie libraries
  const hasPersistedLibraries = (settings.plex.value.libraryMappings || []).some((l: LibraryMapping) => l && l.id)
  const libraryMappings = hasPersistedLibraries
    ? settings.plex.value.libraryMappings
    : (settings.plex.value.movieLibraryNames || settings.plex.value.movieLibraryName
        ? (settings.plex.value.movieLibraryNames || [settings.plex.value.movieLibraryName]).map((n: string | undefined, idx: number) => ({
            id: n || '',
            title: n || '',
            displayName: n || `Library ${idx + 1}`
          }))
        : [{ id: '', title: '', displayName: '' }]
      )

  localLibraries.value = JSON.parse(JSON.stringify(libraryMappings)) as LibraryMapping[]

  savedLibraryIds.value = hasPersistedLibraries
    ? new Set(
        (libraryMappings || [])
          .map((l: LibraryMapping) => (l && l.id ? String(l.id) : ''))
          .filter(Boolean)
      )
    : new Set()

  // Load TV show libraries
  const hasPersistedTvShowLibraries = (settings.plex.value.tvShowLibraryMappings || []).some((l: LibraryMapping) => l && l.id)
  const tvShowLibraryMappings = hasPersistedTvShowLibraries
    ? settings.plex.value.tvShowLibraryMappings
    : (settings.plex.value.tvShowLibraryNames || settings.plex.value.tvShowLibraryName
        ? (settings.plex.value.tvShowLibraryNames || [settings.plex.value.tvShowLibraryName]).map((n: string | undefined, idx: number) => ({
            id: n || '',
            title: n || '',
            displayName: n || `TV Library ${idx + 1}`
          }))
        : [{ id: '', title: '', displayName: '' }]
      )

  localTvShowLibraries.value = JSON.parse(JSON.stringify(tvShowLibraryMappings)) as LibraryMapping[]

  savedTvShowLibraryIds.value = hasPersistedTvShowLibraries
    ? new Set(
        (tvShowLibraryMappings || [])
          .map((l: LibraryMapping) => (l && l.id ? String(l.id) : ''))
          .filter(Boolean)
      )
    : new Set()

  localTmdbApiKey.value = settings.tmdb.value.apiKey
  localTvdbApiKey.value = settings.tvdb.value.apiKey
  localFanartApiKey.value = settings.fanart.value.apiKey
  localOutputFormat.value = settings.imageQuality.value.outputFormat
  localJpgQuality.value = settings.imageQuality.value.jpgQuality
  localServerUploadFormat.value = settings.imageQuality.value.serverUploadFormat === 'jpeg' ? 'jpeg' : 'png'
  localTitleCardUploadFormat.value = settings.imageQuality.value.titleCardUploadFormat === 'png' ? 'png' : 'jpeg'
  localTitleCardJpgQuality.value = settings.imageQuality.value.titleCardJpgQuality ?? 85
  localPngCompression.value = settings.imageQuality.value.pngCompression
  localWebpQuality.value = settings.imageQuality.value.webpQuality
  localConcurrentRenders.value = settings.performance.value.concurrentRenders
  localTmdbRateLimit.value = settings.performance.value.tmdbRateLimit
  localTvdbRateLimit.value = settings.performance.value.tvdbRateLimit
  localMemoryLimit.value = settings.performance.value.memoryLimit
  localUseOverlayCache.value = settings.performance.value.useOverlayCache
  localTrustedProxies.value = settings.performance.value.trustedProxies
  localSchedulerEnabled.value = settings.scheduler.value.enabled
  localSchedulerCronExpression.value = settings.scheduler.value.cronExpression
  localSchedulerLibraryIds.value = settings.scheduler.value.libraryIds || []
  localWebhookAutoSend.value = settings.automation?.value?.webhookAutoSend ?? true
  localWebhookAutoLabels.value = settings.automation?.value?.webhookAutoLabels ?? 'Overlay'
  localLabelToAdd.value = settings.automation?.value?.labelToAdd ?? ''
  localKometaCompatibility.value = settings.automation?.value?.kometaCompatibility ?? false
  localWebhookAlwaysRegenerateSeason.value = settings.automation?.value?.webhookAlwaysRegenerateSeason ?? false
  localWebhookSecret.value = settings.automation?.value?.webhookSecret ?? ''
  localExistingContentMode.value = (settings.automation?.value?.existingContentMode as 'resend' | 'regenerate') ?? 'regenerate'
  localRetryUntilTemplateMet.value = settings.automation?.value?.retryUntilTemplateMet ?? false
  localRetryIntervalHours.value = settings.automation?.value?.retryIntervalHours ?? 24
  localCleanupScheduleEnabled.value = settings.scheduler?.value?.cleanupEnabled ?? false
  localCleanupScheduleCronExpression.value = settings.scheduler?.value?.cleanupCronExpression ?? '0 3 * * 0'
  localCleanupScheduleCategories.value = settings.scheduler?.value?.cleanupCategories ?? [...DEFAULT_CLEANUP_CATEGORIES]
  localCleanupScheduleHistoryDays.value = settings.scheduler?.value?.cleanupHistoryDays ?? 180
  localRetryMaxAttempts.value = settings.automation?.value?.retryMaxAttempts ?? 0
  localReuseCachedPosterDays.value = settings.automation?.value?.reuseCachedPosterDays ?? 0

  // Notification settings
  localDiscordEnabled.value = settings.notifications?.value?.discordEnabled ?? false
  localDiscordWebhookUrl.value = settings.notifications?.value?.discordWebhookUrl ?? ''
  localDiscordNotifyLibraries.value = settings.notifications?.value?.discordNotifyLibraries ?? []
  localDiscordNotifyBatch.value = settings.notifications?.value?.discordNotifyBatch ?? true
  localDiscordNotifyManual.value = settings.notifications?.value?.discordNotifyManual ?? true
  localDiscordNotifyWebhook.value = settings.notifications?.value?.discordNotifyWebhook ?? true
  localDiscordNotifyAutoGenerate.value = settings.notifications?.value?.discordNotifyAutoGenerate ?? true
  localDiscordNotifyMediaMirror.value = settings.notifications?.value?.discordNotifyMediaMirror ?? true
  localDiscordNotifyMediuxFollow.value = settings.notifications?.value?.discordNotifyMediuxFollow ?? true
  localDiscordNotifyAppUpdates.value = settings.notifications?.value?.discordNotifyAppUpdates ?? true
  localDiscordNotifyOverlayRefresh.value = settings.notifications?.value?.discordNotifyOverlayRefresh ?? true
  localAppriseEnabled.value = settings.notifications?.value?.appriseEnabled ?? false
  localAppriseUrls.value = settings.notifications?.value?.appriseUrls ?? []
  localAppriseNotifyLibraries.value = settings.notifications?.value?.appriseNotifyLibraries ?? []
  localAppriseNotifyBatch.value = settings.notifications?.value?.appriseNotifyBatch ?? true
  localAppriseNotifyManual.value = settings.notifications?.value?.appriseNotifyManual ?? true
  localAppriseNotifyWebhook.value = settings.notifications?.value?.appriseNotifyWebhook ?? true
  localAppriseNotifyAutoGenerate.value = settings.notifications?.value?.appriseNotifyAutoGenerate ?? true
  localAppriseNotifyMediaMirror.value = settings.notifications?.value?.appriseNotifyMediaMirror ?? true
  localAppriseNotifyMediuxFollow.value = settings.notifications?.value?.appriseNotifyMediuxFollow ?? true
  localAppriseNotifyAppUpdates.value = settings.notifications?.value?.appriseNotifyAppUpdates ?? true
  localAppriseNotifyOverlayRefresh.value = settings.notifications?.value?.appriseNotifyOverlayRefresh ?? true

  await nextTick()
}

const captureSettingsSnapshot = () => {
  initialSettingsSnapshot.value = JSON.stringify({
    theme: localTheme.value,
    uiAnimations: localUiAnimations.value,
    posterDensity: localPosterDensity.value,
    deduplicateMovies: localDeduplicateMovies.value,
    defaultSort: localDefaultSort.value,
    timezone: localTimezone.value,
    saveLocation: localSaveLocation.value,
    movieSaveLocation: localMovieSaveLocation.value,
    tvShowSaveLocation: localTvShowSaveLocation.value,
    collectionSaveLocation: localCollectionSaveLocation.value,
    tvShowSaveMode: localTvShowSaveMode.value,
    saveBatch: localSaveBatch.value,
    saveToAssetFolderOnSend: localSaveToAssetFolderOnSend.value,
    defaultLabelsToRemove: localDefaultLabelsToRemove.value,
    defaultTvLabelsToRemove: localDefaultTvLabelsToRemove.value,
    plexUrl: localPlexUrl.value,
    plexToken: localPlexToken.value,
    libraries: localLibraries.value,
    tvShowLibraries: localTvShowLibraries.value,
    tmdbApiKey: localTmdbApiKey.value,
    tvdbApiKey: localTvdbApiKey.value,
    fanartApiKey: localFanartApiKey.value,
    apiOrder: apiOrder.value,
    outputFormat: localOutputFormat.value,
    jpgQuality: localJpgQuality.value,
    pngCompression: localPngCompression.value,
    webpQuality: localWebpQuality.value,
    serverUploadFormat: localServerUploadFormat.value,
    titleCardUploadFormat: localTitleCardUploadFormat.value,
    titleCardJpgQuality: localTitleCardJpgQuality.value,
    concurrentRenders: localConcurrentRenders.value,
    tmdbRateLimit: localTmdbRateLimit.value,
    tvdbRateLimit: localTvdbRateLimit.value,
    memoryLimit: localMemoryLimit.value,
    useOverlayCache: localUseOverlayCache.value,
    trustedProxies: localTrustedProxies.value,
    schedulerEnabled: localSchedulerEnabled.value,
    schedulerCronExpression: localSchedulerCronExpression.value,
    schedulerLibraryIds: localSchedulerLibraryIds.value,
    cleanupScheduleEnabled: localCleanupScheduleEnabled.value,
    cleanupScheduleCronExpression: localCleanupScheduleCronExpression.value,
    cleanupScheduleCategories: localCleanupScheduleCategories.value,
    cleanupScheduleHistoryDays: localCleanupScheduleHistoryDays.value,
    webhookAutoSend: localWebhookAutoSend.value,
    webhookAutoLabels: localWebhookAutoLabels.value,
    labelToAdd: localLabelToAdd.value,
    kometaCompatibility: localKometaCompatibility.value,
    webhookAlwaysRegenerateSeason: localWebhookAlwaysRegenerateSeason.value,
    webhookSecret: localWebhookSecret.value,
    existingContentMode: localExistingContentMode.value,
    retryUntilTemplateMet: localRetryUntilTemplateMet.value,
    retryIntervalHours: localRetryIntervalHours.value,
    retryMaxAttempts: localRetryMaxAttempts.value,
    reuseCachedPosterDays: localReuseCachedPosterDays.value,
    sendLogosToPlex: localSendLogosToPlex.value,
    discordEnabled: localDiscordEnabled.value,
    discordWebhookUrl: localDiscordWebhookUrl.value,
    discordNotifyLibraries: localDiscordNotifyLibraries.value,
    discordNotifyBatch: localDiscordNotifyBatch.value,
    discordNotifyManual: localDiscordNotifyManual.value,
    discordNotifyWebhook: localDiscordNotifyWebhook.value,
    discordNotifyAutoGenerate: localDiscordNotifyAutoGenerate.value,
    discordNotifyMediaMirror: localDiscordNotifyMediaMirror.value,
    discordNotifyMediuxFollow: localDiscordNotifyMediuxFollow.value,
    discordNotifyAppUpdates: localDiscordNotifyAppUpdates.value,
    discordNotifyOverlayRefresh: localDiscordNotifyOverlayRefresh.value,
    appriseEnabled: localAppriseEnabled.value,
    appriseUrls: localAppriseUrls.value,
    appriseNotifyLibraries: localAppriseNotifyLibraries.value,
    appriseNotifyBatch: localAppriseNotifyBatch.value,
    appriseNotifyManual: localAppriseNotifyManual.value,
    appriseNotifyWebhook: localAppriseNotifyWebhook.value,
    appriseNotifyAutoGenerate: localAppriseNotifyAutoGenerate.value,
    appriseNotifyMediaMirror: localAppriseNotifyMediaMirror.value,
    appriseNotifyMediuxFollow: localAppriseNotifyMediuxFollow.value,
    appriseNotifyAppUpdates: localAppriseNotifyAppUpdates.value,
    appriseNotifyOverlayRefresh: localAppriseNotifyOverlayRefresh.value,
    // mediaServers/preferredPosterServer/libraryGroups are bound directly to
    // the store (no local staging ref, unlike everything else here -- Quirk
    // #79/#119) so read straight from it rather than from a localXxx ref
    // that doesn't exist for these fields.
    mediaServers: JSON.parse(JSON.stringify(settings.mediaServers.value)),
    preferredPosterServer: settings.automation.value.preferredPosterServer,
    libraryGroups: JSON.parse(JSON.stringify(settings.libraryGroups.value)),
    arrInstances: JSON.parse(JSON.stringify(settings.arrInstances.value)),
    // MDBList (GeneralTab) is bound directly to the store too.
    mdblist: JSON.parse(JSON.stringify(settings.mdblist.value)),
    omdb: JSON.parse(JSON.stringify(settings.omdb.value)),
    // WeTrakr / SIMKL / Floppy list sources (GeneralTab), also bound to the store.
    wetrakr: JSON.parse(JSON.stringify(settings.wetrakr.value)),
    simkl: JSON.parse(JSON.stringify(settings.simkl.value)),
    floppy: JSON.parse(JSON.stringify(settings.floppy.value)),
    maintainerr: JSON.parse(JSON.stringify(settings.maintainerr.value)),
    seerr: JSON.parse(JSON.stringify(settings.seerr.value)),
    mediux: JSON.parse(JSON.stringify(settings.mediux.value)),
    // Poster API on/off (MediaServersTab), bound to the store.
    posterApiEnabled: !!settings.posterApi.value.enabled
  })
  hasUnsavedChanges.value = false
  // Each library's pop-out compares against this (pr-116 edits). It was only
  // filled on the first change, so a pop-out had no saved copy to compare with.
  initialLibraryGroups.value = JSON.parse(JSON.stringify(settings.libraryGroups.value || []))
  initialLabelsToRemove.value = JSON.parse(JSON.stringify(localDefaultLabelsToRemove.value || {}))
  initialTvLabelsToRemove.value = JSON.parse(JSON.stringify(localDefaultTvLabelsToRemove.value || {}))

  sectionsWithChanges.value.appearance = false
  sectionsWithChanges.value.output = false
  sectionsWithChanges.value.plexConnection = false
  sectionsWithChanges.value.movieLibraries = false
  sectionsWithChanges.value.tvLibraries = false
  sectionsWithChanges.value.apiKeys = false
  sectionsWithChanges.value.imageQuality = false
  sectionsWithChanges.value.performance = false
  sectionsWithChanges.value.scheduler = false
  sectionsWithChanges.value.automation = false
  sectionsWithChanges.value.mediaServers = false
  sectionsWithChanges.value.mediaServersPlex = false
  sectionsWithChanges.value.mediaServersJellyfin = false
  sectionsWithChanges.value.mediaServersEmby = false
  sectionsWithChanges.value.mediaServersSilo = false
  sectionsWithChanges.value.arrRadarr = false
  sectionsWithChanges.value.arrSonarr = false
  for (const key of Object.keys(sectionsWithChanges.value) as Array<keyof typeof sectionsWithChanges.value>) {
    sectionsWithChanges.value[key] = false
  }

  setTimeout(() => {
    watchersEnabled.value = true
  }, 100)
}

// v1.9.165: a webhook change copied an older webhook's preset to a library.
// The store has it already; this page's own copies and its saved snapshot take
// the same change, so it neither shows as unsaved nor gets undone by a save.
const onPresetsCopied = (e: Event) => {
  const list = ((e as CustomEvent).detail || []) as CopiedPreset[]
  const groups = settings.libraryGroups.value
  localLibraries.value = mappingsWithCopied(localLibraries.value, groups, list)
  localTvShowLibraries.value = mappingsWithCopied(localTvShowLibraries.value, groups, list)
  if (!initialSettingsSnapshot.value) return
  const snap = JSON.parse(initialSettingsSnapshot.value)
  snap.libraries = mappingsWithCopied(snap.libraries || [], groups, list)
  snap.tvShowLibraries = mappingsWithCopied(snap.tvShowLibraries || [], groups, list)
  snap.libraryGroups = groupsWithCopied(snap.libraryGroups || [], list)
  initialSettingsSnapshot.value = JSON.stringify(snap)
  initialLibraryGroups.value = snap.libraryGroups
  checkForChanges()
}
onMounted(() => window.addEventListener(PRESETS_COPIED_EVENT, onPresetsCopied))
onBeforeUnmount(() => window.removeEventListener(PRESETS_COPIED_EVENT, onPresetsCopied))

const checkForChanges = () => {
  const currentSnapshot = JSON.stringify({
    theme: localTheme.value,
    uiAnimations: localUiAnimations.value,
    posterDensity: localPosterDensity.value,
    deduplicateMovies: localDeduplicateMovies.value,
    defaultSort: localDefaultSort.value,
    timezone: localTimezone.value,
    saveLocation: localSaveLocation.value,
    movieSaveLocation: localMovieSaveLocation.value,
    tvShowSaveLocation: localTvShowSaveLocation.value,
    collectionSaveLocation: localCollectionSaveLocation.value,
    tvShowSaveMode: localTvShowSaveMode.value,
    saveBatch: localSaveBatch.value,
    saveToAssetFolderOnSend: localSaveToAssetFolderOnSend.value,
    defaultLabelsToRemove: localDefaultLabelsToRemove.value,
    defaultTvLabelsToRemove: localDefaultTvLabelsToRemove.value,
    plexUrl: localPlexUrl.value,
    plexToken: localPlexToken.value,
    libraries: localLibraries.value,
    tvShowLibraries: localTvShowLibraries.value,
    tmdbApiKey: localTmdbApiKey.value,
    tvdbApiKey: localTvdbApiKey.value,
    fanartApiKey: localFanartApiKey.value,
    apiOrder: apiOrder.value,
    outputFormat: localOutputFormat.value,
    jpgQuality: localJpgQuality.value,
    pngCompression: localPngCompression.value,
    webpQuality: localWebpQuality.value,
    serverUploadFormat: localServerUploadFormat.value,
    titleCardUploadFormat: localTitleCardUploadFormat.value,
    titleCardJpgQuality: localTitleCardJpgQuality.value,
    concurrentRenders: localConcurrentRenders.value,
    tmdbRateLimit: localTmdbRateLimit.value,
    tvdbRateLimit: localTvdbRateLimit.value,
    memoryLimit: localMemoryLimit.value,
    useOverlayCache: localUseOverlayCache.value,
    trustedProxies: localTrustedProxies.value,
    schedulerEnabled: localSchedulerEnabled.value,
    schedulerCronExpression: localSchedulerCronExpression.value,
    schedulerLibraryIds: localSchedulerLibraryIds.value,
    cleanupScheduleEnabled: localCleanupScheduleEnabled.value,
    cleanupScheduleCronExpression: localCleanupScheduleCronExpression.value,
    cleanupScheduleCategories: localCleanupScheduleCategories.value,
    cleanupScheduleHistoryDays: localCleanupScheduleHistoryDays.value,
    webhookAutoSend: localWebhookAutoSend.value,
    webhookAutoLabels: localWebhookAutoLabels.value,
    labelToAdd: localLabelToAdd.value,
    kometaCompatibility: localKometaCompatibility.value,
    webhookAlwaysRegenerateSeason: localWebhookAlwaysRegenerateSeason.value,
    webhookSecret: localWebhookSecret.value,
    existingContentMode: localExistingContentMode.value,
    retryUntilTemplateMet: localRetryUntilTemplateMet.value,
    retryIntervalHours: localRetryIntervalHours.value,
    retryMaxAttempts: localRetryMaxAttempts.value,
    reuseCachedPosterDays: localReuseCachedPosterDays.value,
    sendLogosToPlex: localSendLogosToPlex.value,
    discordEnabled: localDiscordEnabled.value,
    discordWebhookUrl: localDiscordWebhookUrl.value,
    discordNotifyLibraries: localDiscordNotifyLibraries.value,
    discordNotifyBatch: localDiscordNotifyBatch.value,
    discordNotifyManual: localDiscordNotifyManual.value,
    discordNotifyWebhook: localDiscordNotifyWebhook.value,
    discordNotifyAutoGenerate: localDiscordNotifyAutoGenerate.value,
    discordNotifyMediaMirror: localDiscordNotifyMediaMirror.value,
    discordNotifyMediuxFollow: localDiscordNotifyMediuxFollow.value,
    discordNotifyAppUpdates: localDiscordNotifyAppUpdates.value,
    discordNotifyOverlayRefresh: localDiscordNotifyOverlayRefresh.value,
    appriseEnabled: localAppriseEnabled.value,
    appriseUrls: localAppriseUrls.value,
    appriseNotifyLibraries: localAppriseNotifyLibraries.value,
    appriseNotifyBatch: localAppriseNotifyBatch.value,
    appriseNotifyManual: localAppriseNotifyManual.value,
    appriseNotifyWebhook: localAppriseNotifyWebhook.value,
    appriseNotifyAutoGenerate: localAppriseNotifyAutoGenerate.value,
    appriseNotifyMediaMirror: localAppriseNotifyMediaMirror.value,
    appriseNotifyMediuxFollow: localAppriseNotifyMediuxFollow.value,
    appriseNotifyAppUpdates: localAppriseNotifyAppUpdates.value,
    appriseNotifyOverlayRefresh: localAppriseNotifyOverlayRefresh.value,
    mediaServers: settings.mediaServers.value,
    preferredPosterServer: settings.automation.value.preferredPosterServer,
    libraryGroups: settings.libraryGroups.value,
    arrInstances: settings.arrInstances.value,
    mdblist: settings.mdblist.value,
    omdb: settings.omdb.value,
    wetrakr: settings.wetrakr.value,
    simkl: settings.simkl.value,
    floppy: settings.floppy.value,
    maintainerr: settings.maintainerr.value,
    seerr: settings.seerr.value,
    mediux: settings.mediux.value,
    posterApiEnabled: !!settings.posterApi.value.enabled
  })
  hasUnsavedChanges.value = currentSnapshot !== initialSettingsSnapshot.value

  if (!initialSettingsSnapshot.value) return
  const initial = JSON.parse(initialSettingsSnapshot.value)

  sectionsWithChanges.value.appearance =
    localTheme.value !== initial.theme ||
    localPosterDensity.value !== initial.posterDensity ||
    localDeduplicateMovies.value !== initial.deduplicateMovies ||
    localDefaultSort.value !== initial.defaultSort

  sectionsWithChanges.value.output =
    localSaveLocation.value !== initial.saveLocation ||
    localMovieSaveLocation.value !== initial.movieSaveLocation ||
    localTvShowSaveLocation.value !== initial.tvShowSaveLocation ||
    localCollectionSaveLocation.value !== initial.collectionSaveLocation ||
    localTvShowSaveMode.value !== initial.tvShowSaveMode ||
    localSaveBatch.value !== initial.saveBatch ||
    localSaveToAssetFolderOnSend.value !== initial.saveToAssetFolderOnSend

  sectionsWithChanges.value.plexConnection =
    localPlexUrl.value !== initial.plexUrl ||
    localPlexToken.value !== initial.plexToken
  // libraryGroups (Quirk #119's unified group model) also needs comparing per
  // media type -- adding/removing a group, linking/unlinking a Jellyfin/Emby
  // member, or editing a Plex-less group's own settings all happen directly
  // against the store, not localLibraries/localTvShowLibraries, so those two
  // alone would miss exactly the "add/remove groups" case the user reported.
  const initialGroups: any[] = initial.libraryGroups || []
  initialLibraryGroups.value = initialGroups
  initialLabelsToRemove.value = initial.defaultLabelsToRemove || {}
  initialTvLabelsToRemove.value = initial.defaultTvLabelsToRemove || {}
  const byMediaType = (list: any[], mediaType: string) => list.filter(g => g && g.mediaType === mediaType)
  sectionsWithChanges.value.movieLibraries =
    JSON.stringify(localLibraries.value) !== JSON.stringify(initial.libraries) ||
    JSON.stringify(byMediaType(settings.libraryGroups.value, 'movie')) !== JSON.stringify(byMediaType(initialGroups, 'movie'))
  sectionsWithChanges.value.tvLibraries =
    JSON.stringify(localTvShowLibraries.value) !== JSON.stringify(initial.tvShowLibraries) ||
    JSON.stringify(byMediaType(settings.libraryGroups.value, 'tv')) !== JSON.stringify(byMediaType(initialGroups, 'tv'))
  sectionsWithChanges.value.mediaServers =
    JSON.stringify(settings.mediaServers.value) !== JSON.stringify(initial.mediaServers) ||
    settings.automation.value.preferredPosterServer !== initial.preferredPosterServer

  const initialMediaServers: any[] = initial.mediaServers || []
  const byType = (list: any[], type: string) => list.filter(s => s && s.type === type)
  sectionsWithChanges.value.mediaServersPlex =
    JSON.stringify(byType(settings.mediaServers.value, 'plex')) !== JSON.stringify(byType(initialMediaServers, 'plex')) ||
    sectionsWithChanges.value.plexConnection
  sectionsWithChanges.value.mediaServersJellyfin =
    JSON.stringify(byType(settings.mediaServers.value, 'jellyfin')) !== JSON.stringify(byType(initialMediaServers, 'jellyfin'))
  sectionsWithChanges.value.mediaServersEmby =
    JSON.stringify(byType(settings.mediaServers.value, 'emby')) !== JSON.stringify(byType(initialMediaServers, 'emby'))
  sectionsWithChanges.value.mediaServersSilo =
    JSON.stringify(byType(settings.mediaServers.value, 'silo')) !== JSON.stringify(byType(initialMediaServers, 'silo'))
  const initialArr: any[] = initial.arrInstances || []
  // v1.9.156: a library ticked or unticked on a Radarr/Sonarr card counts as a
  // change to that card's section too.
  const arrLinks = (list: any[], mediaType: string) =>
    JSON.stringify(byMediaType(list, mediaType).map(g => [g.id, g.arrInstanceId || null]))
  sectionsWithChanges.value.arrRadarr =
    JSON.stringify(byType(settings.arrInstances.value, 'radarr')) !== JSON.stringify(byType(initialArr, 'radarr')) ||
    arrLinks(settings.libraryGroups.value, 'movie') !== arrLinks(initialGroups, 'movie')
  sectionsWithChanges.value.arrSonarr =
    JSON.stringify(byType(settings.arrInstances.value, 'sonarr')) !== JSON.stringify(byType(initialArr, 'sonarr')) ||
    arrLinks(settings.libraryGroups.value, 'tv') !== arrLinks(initialGroups, 'tv')

  sectionsWithChanges.value.performance =
    localConcurrentRenders.value !== initial.concurrentRenders ||
    localUseOverlayCache.value !== initial.useOverlayCache

  sectionsWithChanges.value.scheduler =
    localSchedulerEnabled.value !== initial.schedulerEnabled ||
    localSchedulerCronExpression.value !== initial.schedulerCronExpression ||
    JSON.stringify(localSchedulerLibraryIds.value) !== JSON.stringify(initial.schedulerLibraryIds) ||
    localCleanupScheduleEnabled.value !== initial.cleanupScheduleEnabled ||
    localCleanupScheduleCronExpression.value !== initial.cleanupScheduleCronExpression ||
    JSON.stringify(localCleanupScheduleCategories.value) !== JSON.stringify(initial.cleanupScheduleCategories) ||
    localCleanupScheduleHistoryDays.value !== initial.cleanupScheduleHistoryDays

  // Every remaining section is computed from the snapshot too, so its yellow
  // highlight clears again when a value is changed back.
  const differs = (keys: string[]) => {
    const now = JSON.parse(currentSnapshot)
    return keys.some(k => JSON.stringify(now[k]) !== JSON.stringify(initial[k]))
  }
  sectionsWithChanges.value.appearance = differs(['theme', 'posterDensity', 'timezone'])
  sectionsWithChanges.value.animations = differs(['uiAnimations'])
  sectionsWithChanges.value.libraryDisplay = differs(['deduplicateMovies', 'defaultSort'])
  sectionsWithChanges.value.apiKeys = differs(['tmdbApiKey', 'tvdbApiKey', 'fanartApiKey', 'apiOrder', 'mediux'])
  sectionsWithChanges.value.ratings = differs(['mdblist', 'omdb', 'wetrakr', 'simkl', 'floppy', 'maintainerr', 'seerr'])
  sectionsWithChanges.value.posterApi = differs(['posterApiEnabled'])
  sectionsWithChanges.value.imageQuality = differs(['outputFormat', 'jpgQuality', 'pngCompression', 'webpQuality', 'serverUploadFormat', 'titleCardUploadFormat', 'titleCardJpgQuality'])
  sectionsWithChanges.value.performance = differs(['concurrentRenders', 'useOverlayCache', 'memoryLimit'])
  sectionsWithChanges.value.rateLimits = differs(['tmdbRateLimit', 'tvdbRateLimit', 'trustedProxies'])
  sectionsWithChanges.value.automation = differs([
    'webhookAutoSend', 'webhookAutoLabels', 'labelToAdd', 'webhookAlwaysRegenerateSeason', 'webhookSecret',
    'existingContentMode', 'retryUntilTemplateMet', 'retryIntervalHours', 'retryMaxAttempts', 'reuseCachedPosterDays',
  ])
  sectionsWithChanges.value.logoDefaults = differs(['sendLogosToPlex'])
  sectionsWithChanges.value.labels = differs(['defaultLabelsToRemove', 'defaultTvLabelsToRemove', 'kometaCompatibility'])
  sectionsWithChanges.value.discord = differs([
    'discordEnabled', 'discordWebhookUrl', 'discordNotifyLibraries', 'discordNotifyBatch', 'discordNotifyManual',
    'discordNotifyWebhook', 'discordNotifyAutoGenerate', 'discordNotifyMediaMirror', 'discordNotifyMediuxFollow', 'discordNotifyAppUpdates',
    'discordNotifyOverlayRefresh',
  ])
  sectionsWithChanges.value.apprise = differs([
    'appriseEnabled', 'appriseUrls', 'appriseNotifyLibraries', 'appriseNotifyBatch', 'appriseNotifyManual',
    'appriseNotifyWebhook', 'appriseNotifyAutoGenerate', 'appriseNotifyMediaMirror', 'appriseNotifyMediuxFollow', 'appriseNotifyAppUpdates',
    'appriseNotifyOverlayRefresh',
  ])
  sectionsWithChanges.value.cleanupSchedule = differs([
    'cleanupScheduleEnabled', 'cleanupScheduleCronExpression', 'cleanupScheduleCategories', 'cleanupScheduleHistoryDays',
  ])
  // Scheduled Scans (Libraries tab) only covers the scan schedule; the
  // cleanup schedule has its own flag above.
  sectionsWithChanges.value.scheduler = differs(['schedulerEnabled', 'schedulerCronExpression', 'schedulerLibraryIds'])
}

// After the webhook secret changes (v1.9.84): offer to put it into the Simposter
// webhooks already in the saved Radarr/Sonarr, so they keep working.
async function offerWebhookSecretUpdate(removed: boolean) {
  const apiBase = getApiBase()
  try {
    const res = await fetch(`${apiBase}/api/arr-webhooks/secret-status`)
    if (!res.ok) return
    const data = await res.json()
    if (!data.stale) return
    const where = (data.instances || []).filter((i: any) => i.stale)
      .map((i: any) => `${i.name}: ${i.stale}`).join(', ')
    const n = data.stale
    const ok = await confirmDialog({
      title: `Update ${n === 1 ? 'the webhook' : 'the webhooks'} now?`,
      message: `The webhook secret changed. ${n} Simposter webhook${n === 1 ? '' : 's'} in Radarr/Sonarr still use${n === 1 ? 's' : ''} the old one (${where})${removed ? '' : ' and will be refused until updated'}.`,
      confirmLabel: 'Update',
    })
    if (!ok) return
    const up = await fetch(`${apiBase}/api/arr-webhooks/update-secret`, { method: 'POST' })
    const r = up.ok ? await up.json() : null
    if (!r) notify.error('Updating the webhooks failed.')
    else if (r.failed) notify.error(`Updated ${r.updated}, ${r.failed} failed: ${(r.instances || []).map((i: any) => i.error).filter(Boolean).join('; ')}`, 15000)
    else notify.success(`Updated ${r.updated} webhook${r.updated === 1 ? '' : 's'} in Radarr/Sonarr.`)
  } catch (e) {
    console.error('[SETTINGS] Webhook secret update check failed', e)
  }
}

const saveSettings = async () => {
  // The number box's min only limits the arrows; a typed 0 or -5 still gets here.
  const historyDays = Number(localCleanupScheduleHistoryDays.value)
  if (!Number.isInteger(historyDays) || historyDays < 1) {
    saved.value = 'Not saved: cleanup history must be at least 1 day.'
    setTimeout(() => (saved.value = ''), 8000)
    return
  }
  const webhookSecretChanged = localWebhookSecret.value !== (settings.automation.value?.webhookSecret ?? '')
  settings.theme.value = localTheme.value
  settings.uiAnimations.value = localUiAnimations.value
  settings.posterDensity.value = localPosterDensity.value
  settings.deduplicateMovies.value = localDeduplicateMovies.value
  settings.defaultSort.value = localDefaultSort.value
  settings.timezone.value = localTimezone.value
  settings.saveLocation.value = localSaveLocation.value
  settings.movieSaveLocation.value = localMovieSaveLocation.value
  settings.tvShowSaveLocation.value = localTvShowSaveLocation.value
  settings.collectionSaveLocation.value = localCollectionSaveLocation.value
  settings.tvShowSaveMode.value = localTvShowSaveMode.value
  settings.saveBatchInSubfolder.value = localSaveBatch.value
  settings.saveToAssetFolderOnSend.value = localSaveToAssetFolderOnSend.value
  settings.defaultLabelsToRemove.value = JSON.parse(JSON.stringify(localDefaultLabelsToRemove.value))
  settings.defaultTvLabelsToRemove.value = JSON.parse(JSON.stringify(localDefaultTvLabelsToRemove.value))
  settings.apiOrder.value = [...apiOrder.value]
  const libs = localLibraries.value.filter(l => l.id || l.title)
  const tvShowLibs = localTvShowLibraries.value.filter(l => l.id || l.title)
  settings.plex.value = {
    url: localPlexUrl.value,
    token: localPlexToken.value,
    movieLibraryName: libs[0]?.id || localPlexLibrary.value || '',
    movieLibraryNames: libs.length > 0 ? libs.map(l => l.id) : undefined,
    libraryMappings: libs.map(l => ({
      id: l.id || '',
      title: l.title || l.id || '',
      displayName: l.displayName || l.title || l.id || '',
      autoGenerateEnabled: l.autoGenerateEnabled || false,
      autoGeneratePresetId: l.autoGeneratePresetId || null,
      autoGenerateTemplateId: l.autoGenerateTemplateId || null,
    })),
    tvShowLibraryName: tvShowLibs[0]?.id || '',
    tvShowLibraryNames: tvShowLibs.length > 0 ? tvShowLibs.map(l => l.id) : undefined,
    tvShowLibraryMappings: tvShowLibs.map(l => ({
      id: l.id || '',
      title: l.title || l.id || '',
      displayName: l.displayName || l.title || l.id || '',
      autoGenerateEnabled: l.autoGenerateEnabled || false,
      autoGeneratePresetId: l.autoGeneratePresetId || null,
      autoGenerateTemplateId: l.autoGenerateTemplateId || null,
    })),
    sendLogosToPlex: localSendLogosToPlex.value,
  }
  settings.tmdb.value = { apiKey: localTmdbApiKey.value }
  settings.tvdb.value = { apiKey: localTvdbApiKey.value, comingSoon: settings.tvdb.value.comingSoon }
  settings.fanart.value = { apiKey: localFanartApiKey.value }
  settings.imageQuality.value = {
    outputFormat: localOutputFormat.value,
    jpgQuality: localJpgQuality.value,
    pngCompression: localPngCompression.value,
    webpQuality: localWebpQuality.value,
    serverUploadFormat: localServerUploadFormat.value,
    titleCardUploadFormat: localTitleCardUploadFormat.value,
    titleCardJpgQuality: localTitleCardJpgQuality.value
  }
  settings.performance.value = {
    concurrentRenders: localConcurrentRenders.value,
    tmdbRateLimit: localTmdbRateLimit.value,
    tvdbRateLimit: localTvdbRateLimit.value,
    memoryLimit: localMemoryLimit.value,
    useOverlayCache: localUseOverlayCache.value,
    trustedProxies: localTrustedProxies.value
  }
  settings.scheduler.value = {
    enabled: localSchedulerEnabled.value,
    cronExpression: localSchedulerCronExpression.value,
    libraryIds: localSchedulerLibraryIds.value,
    cleanupEnabled: localCleanupScheduleEnabled.value,
    cleanupCronExpression: localCleanupScheduleCronExpression.value,
    cleanupCategories: localCleanupScheduleCategories.value,
    cleanupHistoryDays: localCleanupScheduleHistoryDays.value
  }
  settings.automation.value = {
    webhookAutoSend: localWebhookAutoSend.value,
    webhookAutoLabels: localWebhookAutoLabels.value,
    labelToAdd: localLabelToAdd.value,
    kometaCompatibility: localKometaCompatibility.value,
    webhookAlwaysRegenerateSeason: localWebhookAlwaysRegenerateSeason.value,
    webhookSecret: localWebhookSecret.value,
    existingContentMode: localExistingContentMode.value,
    retryUntilTemplateMet: localRetryUntilTemplateMet.value,
    retryIntervalHours: localRetryIntervalHours.value,
    retryMaxAttempts: localRetryMaxAttempts.value,
    reuseCachedPosterDays: localReuseCachedPosterDays.value,
  }
  settings.notifications.value = {
    discordEnabled: localDiscordEnabled.value,
    discordWebhookUrl: localDiscordWebhookUrl.value,
    discordNotifyLibraries: localDiscordNotifyLibraries.value,
    discordNotifyBatch: localDiscordNotifyBatch.value,
    discordNotifyManual: localDiscordNotifyManual.value,
    discordNotifyWebhook: localDiscordNotifyWebhook.value,
    discordNotifyAutoGenerate: localDiscordNotifyAutoGenerate.value,
    discordNotifyMediaMirror: localDiscordNotifyMediaMirror.value,
    discordNotifyMediuxFollow: localDiscordNotifyMediuxFollow.value,
    discordNotifyAppUpdates: localDiscordNotifyAppUpdates.value,
    discordNotifyOverlayRefresh: localDiscordNotifyOverlayRefresh.value,
    appriseEnabled: localAppriseEnabled.value,
    appriseUrls: localAppriseUrls.value,
    appriseNotifyLibraries: localAppriseNotifyLibraries.value,
    appriseNotifyBatch: localAppriseNotifyBatch.value,
    appriseNotifyManual: localAppriseNotifyManual.value,
    appriseNotifyWebhook: localAppriseNotifyWebhook.value,
    appriseNotifyAutoGenerate: localAppriseNotifyAutoGenerate.value,
    appriseNotifyMediaMirror: localAppriseNotifyMediaMirror.value,
    appriseNotifyMediuxFollow: localAppriseNotifyMediuxFollow.value,
    appriseNotifyAppUpdates: localAppriseNotifyAppUpdates.value,
    appriseNotifyOverlayRefresh: localAppriseNotifyOverlayRefresh.value
  }

  // Capture which libraries are newly-added (present now, weren't in the last-saved set)
  // before savedLibraryIds/savedTvShowLibraryIds get overwritten below, so we know which
  // ones to auto-scan once the save actually succeeds.
  const newlyAddedMovieLibraryIds = localLibraries.value.filter(l => l.id && !savedLibraryIds.value.has(String(l.id))).map(l => String(l.id))
  const newlyAddedTvLibraryIds = localTvShowLibraries.value.filter(l => l.id && !savedTvShowLibraryIds.value.has(String(l.id))).map(l => String(l.id))
  const newlyAddedLibraryIds = [...newlyAddedMovieLibraryIds, ...newlyAddedTvLibraryIds]

  // Kometa compatibility needs nothing here: "Overlay" is added when labels are
  // read (services/labelsToRemove.ts, webhooks._get_default_remove_labels()).

  // Poster mode rules that changed since the last save (compared with the last-saved
  // groups); re-applied to the library cache right after the save succeeds.
  const rulesOf = (g: any) => JSON.stringify([g?.posterModeRules || [], g?.arrInstanceId || null, g?.posterModeDefault || null])
  const savedGroupById = new Map<string, any>((initialLibraryGroups.value || []).map((g: any) => [String(g.id), g]))
  const groupsWithChangedRules = settings.libraryGroups.value
    .filter(g => rulesOf(g) !== rulesOf(savedGroupById.get(String(g.id))))
    .map(g => String(g.id))

  // Each library's one Radarr/Sonarr before this save (v1.9.146): when it
  // changes, its webhook moves with it after the save.
  const arrBefore = (() => {
    let inst: any[] = []
    try { inst = JSON.parse(initialSettingsSnapshot.value).arrInstances || [] } catch { /* none */ }
    return new Map<string, string>((initialLibraryGroups.value || []).map((g: any) => [String(g.id), libraryArrId(g, inst)]))
  })()

  await settings.save({ allowEmptyMediaServers: pendingServerCachePurge.value.size > 0 })
  if (!settings.error.value) {
    const moved = new Set<string>()
    const changedIds: string[] = []
    for (const g of settings.libraryGroups.value) {
      if (g.members.length && libraryArrId(g, settings.arrInstances.value) !== (arrBefore.get(String(g.id)) || '')) {
        moved.add(g.mediaType === 'tv' ? 'sonarr' : 'radarr')
        changedIds.push(String(g.id))
      }
    }
    // Only where Simposter webhooks are already in use, and only for the
    // libraries that changed (v1.9.148); in the background.
    if (moved.size) {
      void syncLibraryWebhooks(settings.arrInstances.value, { types: [...moved], onlyWhereInUse: true, groupIds: changedIds }).then(r => {
        for (const e of r.errors) notify.error(e, 12000)
        const done = syncResultText(r)
        if (done) notify.success(done)
        const covered = coveredText(r)
        if (covered) notify.info(covered, 12000)
        const copied = presetsCopiedText(r.presets)
        if (copied) notify.info(copied, 12000)
        const none = syncNoPresetText(r)
        if (none) notify.error(none, 15000)
      })
    }
  }
  // The save drops a masked Plex token whose address changed; the field follows.
  if (!settings.error.value && localPlexToken.value !== settings.plex.value.token) {
    localPlexToken.value = settings.plex.value.token
  }

  if (!settings.error.value) {
    await updateScheduler()
  }

  if (!settings.error.value && webhookSecretChanged && (settings.arrInstances.value || []).length) {
    await offerWebhookSecretUpdate(!localWebhookSecret.value)
  }

  if (!settings.error.value && groupsWithChangedRules.length > 0) {
    for (const groupId of groupsWithChangedRules) {
      const res = await reevaluatePosterModes(groupId)
      if (res) ruleMatchCounts.value = { ...ruleMatchCounts.value, [groupId]: res.per_rule }
    }
  }

  // Now that the settings save itself succeeded, purge cache/DB references for any
  // library removed (with confirmation) since the last save. Deferred to this point
  // rather than firing at Remove-click time so a removal isn't "final" until saved.
  if (!settings.error.value && pendingLibraryCacheCleanup.value.size > 0) {
    const apiBase = getApiBase()
    for (const libraryId of pendingLibraryCacheCleanup.value) {
      try {
        await fetch(`${apiBase}/api/library/${libraryId}`, { method: 'DELETE' })
      } catch (e) {
        console.error('[SETTINGS] Failed to clean up cache for removed library', libraryId, e)
      }
    }
    pendingLibraryCacheCleanup.value = new Set()
  }

  if (!settings.error.value && pendingServerCachePurge.value.size > 0) {
    const apiBase = getApiBase()
    // A server removed and then re-added (same stable id) before saving is
    // still configured -- skip it rather than purging a live server's cache
    // (the backend also refuses this with a 409).
    const stillConfigured = new Set(settings.mediaServers.value.map(s => s.id))
    for (const serverId of pendingServerCachePurge.value) {
      if (stillConfigured.has(serverId)) continue
      try {
        await fetch(`${apiBase}/api/media-server/${encodeURIComponent(serverId)}/cache`, { method: 'DELETE' })
      } catch (e) {
        console.error('[SETTINGS] Failed to purge cache for removed media server', serverId, e)
      }
    }
    pendingServerCachePurge.value = new Set()
  }

  if (settings.error.value) {
    // Leave the page dirty (the leave guard stays on) and the message up long
    // enough to read; the changes are not saved.
    saved.value = `Not saved: ${settings.error.value}`
    setTimeout(() => (saved.value = ''), 8000)
    return
  }
  saved.value = 'Saved!'
  setTimeout(() => (saved.value = ''), 1500)
  savedLibraryIds.value = new Set(localLibraries.value.filter(l => l.id).map(l => String(l.id)))
  savedTvShowLibraryIds.value = new Set(localTvShowLibraries.value.filter(l => l.id).map(l => String(l.id)))

  // Mark the page saved BEFORE kicking off any auto-scan below. The scan of a
  // large library can take minutes, and previously this baseline was only
  // captured after it finished -- so the page kept showing "unsaved changes"
  // the whole time, looking like the save needed a second click.
  watchersEnabled.value = false
  await nextTick()
  captureSettingsSnapshot()

  // Auto-scan any newly-added library now that it's actually saved -- otherwise it'd sit
  // there empty until the next scheduled scan or a manual click, which isn't obvious for
  // a library you just added. Sequential (not Promise.all) since scanLibrary() guards
  // against overlapping scans and would just reject a concurrent second call. Not
  // awaited by saveSettings() itself: the global scan overlay tracks progress.
  if (!settings.error.value && newlyAddedLibraryIds.length > 0) {
    void (async () => {
      for (const libraryId of newlyAddedLibraryIds) {
        await scanLibrary(libraryId)
      }
    })()
  }
}

const testPlexConnection = async () => {
  testConnectionLoading.value = true
  testConnection.value = 'Testing connection...'
  plexLibraries.value = []

  try {
    const apiBase = getApiBase()
    const params = new URLSearchParams({
      plex_url: localPlexUrl.value,
      plex_token: localPlexToken.value
    })
    const res = await fetch(`${apiBase}/api/test-plex-connection?${params}`)
    const data = await res.json()

    if (data.status === 'ok') {
      plexLibraries.value = data.sections || []
      const movieLibs = plexLibraries.value.filter(s => s.type === 'movie')
      const tvShowLibs = plexLibraries.value.filter(s => s.type === 'show')
      const movieSectionsList = movieLibs.map((s: PlexLibrary) => s.title).join(', ')
      const tvShowSectionsList = tvShowLibs.map((s: PlexLibrary) => s.title).join(', ')
      testConnection.value = `✓ Connected! Found ${movieLibs.length} movie libraries: ${movieSectionsList}${tvShowLibs.length > 0 ? ` and ${tvShowLibs.length} TV show libraries: ${tvShowSectionsList}` : ''}`
      // Deliberately does NOT auto-populate localLibraries/localTvShowLibraries
      // with everything just discovered (this function used to, before the
      // per-group "Link a Plex library..." picker existed in
      // LibraryGroupCard.vue -- plexLibraries.value above is already
      // everything that picker needs to offer as options). Auto-committing
      // every discovered library as "tracked" the moment Test Connection
      // succeeded was a real, reported bug: LibrariesTab.vue's
      // ensureGroupsForMappings() watches these same arrays and immediately
      // backfills a group per entry with no save step of its own, so the
      // very next Save on ANY Settings tab (the page-wide save always
      // includes the full current libraryGroups/localLibraries state)
      // silently created and persisted a group per Plex library the moment
      // the user saved the Media Servers tab -- before ever visiting
      // Libraries, let alone picking anything. The user must now explicitly
      // link each library via a group's own picker before it becomes
      // tracked/saved/scanned.
    } else {
      testConnection.value = `✗ ${data.error}: ${data.message}`
    }
  } catch (e) {
    testConnection.value = `✗ Connection failed: ${e instanceof Error ? e.message : 'Unknown error'}`
  } finally {
    testConnectionLoading.value = false
    setTimeout(() => (testConnection.value = ''), 10000)
  }
}

const testApiKeys = async () => {
  testingApiKeys.value = { tmdb: true, tvdb: true, fanart: true }
  apiKeyTestResults.value = {}

  try {
    const apiBase = getApiBase()
    const res = await fetch(`${apiBase}/api/test-api-keys`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        tmdb: localTmdbApiKey.value,
        tvdb: localTvdbApiKey.value,
        fanart: localFanartApiKey.value
      })
    })
    const data = await res.json()

    if (res.ok) {
      const results = []
      if (data.tmdb?.status === 'ok') results.push('✓ TMDb')
      else if (data.tmdb?.status === 'error') results.push('✗ TMDb')
      if (data.tvdb?.status === 'ok') results.push('✓ TVDB')
      else if (data.tvdb?.status === 'error') results.push('✗ TVDB')
      if (data.fanart?.status === 'ok') results.push('✓ Fanart.tv')
      else if (data.fanart?.status === 'error') results.push('✗ Fanart.tv')
      apiKeyTestResults.value.all = results.length > 0 ? results.join(' | ') : 'No keys to test'
    } else {
      apiKeyTestResults.value.all = `Error: ${data.detail || 'Failed to test API keys'}`
    }
  } catch (e) {
    apiKeyTestResults.value.all = `Error: ${e instanceof Error ? e.message : 'Unknown error'}`
  } finally {
    testingApiKeys.value = {}
    setTimeout(() => { apiKeyTestResults.value = {} }, 10000)
  }
}

const testSingleApiKey = async (keyType: string, apiKey: string) => {
  if (!apiKey) return

  testingApiKeys.value[keyType] = true

  try {
    const apiBase = getApiBase()
    let endpoint: string

    if (keyType === 'tmdb') {
      endpoint = '/api/test-tmdb'
    } else if (keyType === 'tvdb') {
      endpoint = '/api/test-tvdb'
    } else if (keyType === 'fanart') {
      endpoint = '/api/test-fanart'
    } else {
      return
    }

    // POST with the key in the body (not a query param) so it never lands in access logs.
    // If the field still holds the mask placeholder (user didn't edit an already-saved key),
    // the backend resolves it to the currently stored key.
    const options: RequestInit = {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ api_key: apiKey })
    }

    const res = await fetch(`${apiBase}${endpoint}`, options)
    const data = await res.json()

    if (data.status === 'ok') {
      apiKeyTestResults.value[keyType] = `✓ Valid${data.example ? ` (${data.example})` : ''}`
    } else {
      apiKeyTestResults.value[keyType] = `Error: ${data.error || 'Invalid key'}`
    }
  } catch (e) {
    apiKeyTestResults.value[keyType] = `Error: ${e instanceof Error ? e.message : 'Unknown error'}`
  } finally {
    testingApiKeys.value[keyType] = false
    setTimeout(() => {
      apiKeyTestResults.value[keyType] = ''
    }, 10000)
  }
}

const clearCache = async () => {
  if (scan.running.value) {
    saved.value = 'Scan in progress - cannot clear session cache'
    setTimeout(() => (saved.value = ''), 2000)
    return
  }
  if (!(await confirmDialog({
    title: 'Clear the session cache?',
    message: 'This will clear cached movies/posters/labels from this browser session.',
    confirmLabel: 'Clear',
    danger: true,
  }))) {
    return
  }
  try {
    sessionStorage.removeItem('simposter-poster-cache')
    sessionStorage.removeItem('simposter-labels-cache')
    sessionStorage.removeItem('simposter-movies-cache')
    saved.value = 'Session cache cleared!'
    setTimeout(() => (saved.value = ''), 1500)
  } catch (e) {
    console.error('Failed to clear cache', e)
  }
}

const scanLibrary = async (libraryId?: string, forceRefresh = false) => {
  if (scan.running.value || scan.checking.value) {
    saved.value = 'Scan already in progress'
    setTimeout(() => (saved.value = ''), 2000)
    return
  }

  if (scanCooldown.value) {
    saved.value = 'Please wait before starting another scan'
    setTimeout(() => (saved.value = ''), 2000)
    return
  }

  try {
    scan.running.value = true
    scanningLibraryId.value = libraryId || null
    scanCooldown.value = true
    setTimeout(() => {
      if (!scan.running.value && !scan.checking.value) {
        scanCooldown.value = false
        scanningLibraryId.value = null
      } else {
        const checkScanStatus = () => {
          if (!scan.running.value && !scan.checking.value) {
            scanCooldown.value = false
            scanningLibraryId.value = null
          } else {
            setTimeout(checkScanStatus, 5000)
          }
        }
        setTimeout(checkScanStatus, 5000)
      }
    }, 10000)
    // Progress shows in the Activity tray (bottom right); this page only reports the result.
    scan.visible.value = true
    scan.log.value = ['Starting rescan...']
    scan.progress.value = { processed: 0, total: 0 }
    scan.current.value = ''
    // App.vue's own watcher on scan.visible starts polling the moment the
    // line above flips it true -- no need to start our own here too.

    const apiBase = getApiBase()
    const url = new URL(`${apiBase}/api/scan-library`)
    if (libraryId) url.searchParams.set('library_id', libraryId)
    // Default is now a fast, skip-if-cached scan (backend default changed to
    // force_poster_refresh=False) -- this explicit flag is "Force Refresh All
    // Art"'s own opt-in to the old always-redownload behavior.
    if (forceRefresh) url.searchParams.set('force_poster_refresh', 'true')
    const res = await fetch(url.toString(), { method: 'POST' })
    if (!res.ok) {
      if (res.status === 409) {
        throw new Error('Scan already in progress on server')
      }
      throw new Error(`API error ${res.status}`)
    }
    const data = await res.json()

    if (Array.isArray(data.movies)) {
      moviesCache.value = data.movies
      moviesLoaded.value = true
      scan.progress.value = { processed: data.movies.length, total: data.movies.length }
      scan.log.value = data.movies.slice(0, 20).map((m: Movie) => `${m.title}${m.year ? ` (${m.year})` : ''}`)
      if (data.movies.length > 20) {
        scan.log.value.push(`...and ${data.movies.length - 20} more`)
      }
      try {
        setSessionStorage('movies-cache', data.movies)
      } catch (err) {
        console.error('Failed to cache movies', err)
      }
    }

    if (data.posters && typeof sessionStorage !== 'undefined') {
      try {
        setSessionStorage('poster-cache', data.posters)
      } catch (err) {
        console.error('Failed to cache posters', err)
      }
    }

    if (data.labels && typeof sessionStorage !== 'undefined') {
      try {
        setSessionStorage('labels-cache', data.labels)
      } catch (err) {
        console.error('Failed to cache labels', err)
      }
    }

    // /api/scan-library already scanned the libraries linked to this one (a
    // second /scan-linked call here scanned them again after the popup said
    // done, Quirk #244); it returns their errors (e.g. a linked server that's
    // no longer configured, Quirk #70).
    if (Array.isArray(data.linked_errors) && data.linked_errors.length) {
      const detail = data.linked_errors.map((e: any) => `${e.server_id}: ${e.error}`).join('; ')
      saved.value = `Linked library scan had errors: ${detail}`
      setTimeout(() => (saved.value = ''), 6000)
    } else {
      saved.value = `Rescanned ${data.count || 0} items`
      setTimeout(() => (saved.value = ''), 2000)
    }
    scan.log.value = ['Done']
    scan.running.value = false
    scanCooldown.value = false
    setTimeout(() => {
      scan.visible.value = false
      scan.log.value = []
      scan.current.value = ''
    }, 2000)
  } catch (e) {
    saved.value = `Scan failed: ${e instanceof Error ? e.message : 'Unknown error'}`
    scan.log.value = [`Scan failed: ${e instanceof Error ? e.message : 'Unknown error'}`]
    setTimeout(() => {
      saved.value = ''
      scan.visible.value = false
    }, 3000)
  }
  scan.running.value = false
  scanCooldown.value = false
}

const fetchSchedulerStatus = async () => {
  try {
    const apiBase = getApiBase()
    const res = await fetch(`${apiBase}/api/scheduler/library-scan`)
    if (!res.ok) return
    const data = await res.json()

    if (data.settings) {
      localSchedulerEnabled.value = data.settings.enabled
      localSchedulerCronExpression.value = data.settings.cronExpression || '0 1 * * *'
      localSchedulerLibraryIds.value = data.settings.libraryIds || []
    }

    if (data.status === 'scheduled' && data.schedule) {
      schedulerNextRun.value = data.schedule.next_run_time || null
    } else {
      schedulerNextRun.value = null
    }
  } catch (e) {
    console.error('Failed to fetch scheduler status:', e)
  }
}

const updateScheduler = async () => {
  try {
    const apiBase = getApiBase()

    if (localSchedulerEnabled.value) {
      const res = await fetch(`${apiBase}/api/scheduler/library-scan`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          cron_expression: localSchedulerCronExpression.value,
          library_ids: localSchedulerLibraryIds.value
        })
      })

      if (!res.ok) {
        const error = await res.json()
        throw new Error(error.detail || 'Failed to schedule scan')
      }

      const data = await res.json()
      schedulerNextRun.value = data.schedule?.next_run_time || null
      saved.value = 'Library scan scheduled successfully'
    } else {
      const res = await fetch(`${apiBase}/api/scheduler/library-scan`, {
        method: 'DELETE'
      })

      if (!res.ok) throw new Error('Failed to cancel schedule')

      schedulerNextRun.value = null
      saved.value = 'Library scan schedule cancelled'
    }

    setTimeout(() => (saved.value = ''), 2000)
  } catch (e) {
    saved.value = `Scheduler error: ${e instanceof Error ? e.message : 'Unknown error'}`
    setTimeout(() => (saved.value = ''), 3000)
  }
}

const clearBackendCache = async () => {
  if (scan.running.value || scan.checking.value) {
    saved.value = 'Scan in progress - cannot clear cache'
    setTimeout(() => (saved.value = ''), 2000)
    return
  }
  if (!(await confirmDialog({
    title: 'Delete the backend cache?',
    message: 'This will delete backend cache (posters + DB cache).',
    confirmLabel: 'Delete',
    danger: true,
  }))) {
    return
  }
  try {
    const apiBase = getApiBase()
    const res = await fetch(`${apiBase}/api/cache`, { method: 'DELETE' })
    if (!res.ok) throw new Error(`API error ${res.status}`)
    const data = await res.json()
    saved.value = `Backend cache cleared (${data.removed_posters || 0} poster files removed)`
    sessionStorage.removeItem('simposter-poster-cache')
    sessionStorage.removeItem('simposter-labels-cache')
    sessionStorage.removeItem('simposter-movies-cache')
  } catch (e) {
    saved.value = `Failed to clear backend cache: ${e instanceof Error ? e.message : 'Unknown error'}`
  } finally {
    setTimeout(() => (saved.value = ''), 2500)
  }
}

const handleDbExport = async () => {
  dbExporting.value = true
  try {
    const apiBase = getApiBase()
    const res = await fetch(`${apiBase}/api/database/export?include_secrets=${dbExportIncludeSecrets.value}`)
    if (!res.ok) throw new Error(`API error ${res.status}`)
    const data = await res.json()
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    const stamp = new Date().toISOString().replace(/[:.]/g, '-')
    a.download = `simposter-db-backup-${stamp}.json`
    a.click()
    URL.revokeObjectURL(url)
    saved.value = 'Database exported'
  } catch (e) {
    saved.value = `Export failed: ${e instanceof Error ? e.message : 'Unknown error'}`
  } finally {
    dbExporting.value = false
    setTimeout(() => (saved.value = ''), 2000)
  }
}

const handleDbImport = async () => {
  if (!dbImportText.value.trim()) {
    saved.value = 'Choose a backup file to import'
    setTimeout(() => (saved.value = ''), 2000)
    return
  }
  // Read before the dialog: this is the backup the user is agreeing to.
  const backup = dbImportText.value
  if (!(await confirmDialog({
    title: 'Import this backup?',
    message: 'This replaces your current settings, presets and overlays.',
    confirmLabel: 'Replace',
    danger: true,
  }))) {
    return
  }
  dbImporting.value = true
  try {
    const apiBase = getApiBase()
    const res = await fetch(`${apiBase}/api/database/import`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: backup
    })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) throw new Error(data?.detail || `API error ${res.status}`)
    saved.value = `Restored ${data.presets ?? 0} presets and ${data.overlay_configs ?? 0} overlays. Reloading...`
    showDbImportModal.value = false
    dbImportText.value = ''
    setTimeout(() => {
      window.location.reload()
    }, 2000)
  } catch (e) {
    saved.value = `Import failed: ${e instanceof Error ? e.message : 'Unknown error'}`
  } finally {
    dbImporting.value = false
    setTimeout(() => (saved.value = ''), 4000)
  }
}

const fetchPresets = async () => {
  try {
    const apiBase = getApiBase()
    const response = await fetch(`${apiBase}/api/presets`)
    if (response.ok) {
      const data = await response.json()
      presets.value = data || {}
    }
  } catch (error) {
    console.error('Failed to fetch presets:', error)
    presets.value = {}
  }
}

onMounted(async () => {
  watchersEnabled.value = false

  // Always re-fetch from the backend and re-baseline against it on every
  // mount -- a fresh visit to Settings should show the actual saved state,
  // not whatever was left in the store from a prior visit's unsaved edit
  // (e.g. toggling a group's "Merge items" checkbox and navigating away
  // without saving). settings.load() unconditionally overwrites every store
  // field, including the ones bound directly with no local staging ref
  // (libraryGroups/mediaServers/preferredPosterServer, Quirk #79/#119/#120),
  // so baselining against it here is always correct.
  await settings.load()

  await loadLocalSettings()
  await fetchPresets()
  await fetchSchedulerStatus()

  await nextTick()
  captureSettingsSnapshot()
  setTimeout(() => {
    watchersEnabled.value = true
  }, 100)

  // After the baseline, not before it: the Plex test only fills the
  // connection message and plexLibraries (not in the snapshot), and with a
  // real server it can take seconds. Awaiting it first meant an edit made
  // meanwhile (adding a preferred MediUX creator, say) became part of the
  // baseline, so Save stayed on "No Changes".
  if (settings.plex.value.url && settings.plex.value.token) {
    testPlexConnection()
  }
})

watch(
  () => settings.loaded.value,
  async (val) => {
    if (val) {
      watchersEnabled.value = false
      await loadLocalSettings()

      await nextTick()
      captureSettingsSnapshot()
      // Turn change tracking back on: if this ran after onMounted had already
      // enabled it, it stayed off for good and Save never lit up.
      setTimeout(() => {
        watchersEnabled.value = true
      }, 100)

      // After the baseline (see onMounted).
      if (settings.plex.value.url && settings.plex.value.token) {
        testPlexConnection()
      }
    }
  }
)

// The onboarding wizard saves directly to the shared settings store
// (plex/automation/libraryGroups/mediaServers, etc.), bypassing this page's
// own local staging refs and "last saved" snapshot entirely -- if this page
// was already mounted when the wizard ran (Settings -> Advanced -> "Run
// Startup Wizard"), it never found out the store just changed out from under
// it, so its own watchers correctly (but wrongly, since it WAS saved)
// flagged the page as having unsaved changes the moment the wizard/
// QuickStartGuide closed. Re-running the exact same re-sync onMounted()
// already does on a genuine fresh load -- re-fetch from the backend and
// re-baseline everything against it -- fixes this the same way a real page
// reload would, without requiring one.
watch(onboardingJustSaved, async (val, oldVal) => {
  if (val === oldVal) return
  watchersEnabled.value = false
  await settings.load()
  await loadLocalSettings()

  await nextTick()
  captureSettingsSnapshot()
  setTimeout(() => {
    watchersEnabled.value = true
  }, 100)

  // After the baseline (see onMounted).
  if (settings.plex.value.url && settings.plex.value.token) {
    testPlexConnection()
  }
})

watch([
  localTheme,
  localUiAnimations,
  localPosterDensity,
  localDeduplicateMovies,
  localDefaultSort,
  localTimezone,
  localSaveLocation,
  localMovieSaveLocation,
  localTvShowSaveLocation,
  localCollectionSaveLocation,
  localTvShowSaveMode,
  localSendLogosToPlex,
  localKometaCompatibility,
  localWebhookAutoSend,
  localWebhookAutoLabels,
  localLabelToAdd,
  localWebhookSecret,
  localExistingContentMode,
  localRetryUntilTemplateMet,
  localRetryIntervalHours,
  localRetryMaxAttempts,
  localReuseCachedPosterDays,
  localAppriseEnabled,
  localAppriseUrls,
  localAppriseNotifyLibraries,
  localAppriseNotifyBatch,
  localAppriseNotifyManual,
  localAppriseNotifyWebhook,
  localAppriseNotifyAutoGenerate,
  localSaveBatch,
  localSaveToAssetFolderOnSend,
  localDefaultLabelsToRemove,
  localDefaultTvLabelsToRemove,
  localPlexUrl,
  localPlexToken,
  localLibraries,
  localTvShowLibraries,
  localTmdbApiKey,
  localTvdbApiKey,
  localFanartApiKey,
  apiOrder,
  localOutputFormat,
  localJpgQuality,
  localPngCompression,
  localWebpQuality,
  localConcurrentRenders,
  localTmdbRateLimit,
  localTvdbRateLimit,
  localMemoryLimit,
  localUseOverlayCache,
  localTrustedProxies,
  localSchedulerEnabled,
  localSchedulerCronExpression,
  localSchedulerLibraryIds,
  localCleanupScheduleEnabled,
  localCleanupScheduleCronExpression,
  localCleanupScheduleCategories,
  localCleanupScheduleHistoryDays,
  localDiscordEnabled,
  localDiscordWebhookUrl,
  localDiscordNotifyLibraries,
  localDiscordNotifyBatch,
  localDiscordNotifyManual,
  localDiscordNotifyWebhook,
  localDiscordNotifyAutoGenerate,
  localDiscordNotifyMediaMirror,
  localDiscordNotifyMediuxFollow,
  localDiscordNotifyAppUpdates,
  localDiscordNotifyOverlayRefresh,
  localAppriseNotifyMediaMirror,
  localAppriseNotifyMediuxFollow,
  localAppriseNotifyAppUpdates,
  localAppriseNotifyOverlayRefresh,
  localWebhookAlwaysRegenerateSeason,
  // mediaServers/preferredPosterServer are bound directly to the store
  // rather than a localXxx staging ref -- watched straight off the store
  // itself so an edit made in MediaServersTab.vue's own UI still triggers
  // the same unsaved-changes/yellow-highlight machinery every other field
  // already gets (Quirk #79's follow-up -- the user asked for this
  // explicitly after noticing it was missing).
  () => settings.mediaServers.value,
  () => settings.automation.value.preferredPosterServer,
  // Same reasoning as mediaServers above -- LibraryGroupCard.vue (Quirk #119)
  // writes straight to settings.libraryGroups directly, no local staging ref,
  // so adding/removing/editing a group there needs to be watched off the
  // store itself too, or it silently never flips the unsaved-changes flag.
  () => settings.libraryGroups.value,
  () => settings.arrInstances.value,
  () => settings.mdblist.value,
  () => settings.omdb.value,
  () => settings.wetrakr.value,
  () => settings.simkl.value,
  () => settings.floppy.value,
  () => settings.maintainerr.value,
  () => settings.seerr.value,
  () => settings.mediux.value,
  () => settings.posterApi.value.enabled
], () => {
  if (watchersEnabled.value) {
    checkForChanges()
  }
}, {
  deep: true,
  flush: 'post'
})

// v1.9.109: the page header (title, one line, links to each section).
const PAGE_INFO: Record<string, { title: string; what: string }> = {
  general: { title: 'General', what: 'How Simposter looks, and the keys it uses for artwork and metadata.' },
  ratings: { title: 'Sources', what: 'Where artwork, metadata, ratings and lists come from.' },
  'media-servers': { title: 'Media Servers', what: 'Where Simposter reads libraries and sends posters. Any mix can be on at once.' },
  libraries: { title: 'Libraries', what: 'Group your server libraries and choose how their artwork is made. Edit opens a library\'s settings.' },
  output: { title: 'Output', what: 'Image quality, and how saved files are named.' },
  automation: { title: 'Automation', what: 'What Simposter does on its own when Radarr, Sonarr or a scan finds a title.' },
  notifications: { title: 'Notifications', what: 'Where Simposter tells you about its work.' },
  performance: { title: 'Performance', what: 'Rendering speed, UI animations, rate limits and caches.' },
  advanced: { title: 'Advanced', what: 'Source order, settings backup and the setup wizard.' },
  cleanup: { title: 'Cleanup', what: 'Clear out old files, and run your servers\' own maintenance.' },
  security: { title: 'Security', what: 'An optional login and which addresses Simposter answers to.' },
}
const pageInfo = computed(() => PAGE_INFO[activeTab.value] || { title: 'Settings', what: '' })
const tabWrapRef = ref<HTMLElement | null>(null)
const JUMP_SEL = '.section > h3, .section-header-inline > h3, .ms-block-title'
const jumpLinks = ref<string[]>([])
// Top-level section headings only (not a server's own box on Media Servers).
function jumpEls(): HTMLElement[] {
  const box = tabWrapRef.value
  if (!box) return []
  return [...box.querySelectorAll<HTMLElement>(JUMP_SEL)].filter(el => el.classList.contains('ms-block-title') || !el.closest('.ms-block'))
}
function headingText(el: Element): string {
  const first = el.firstChild
  return ((first && first.nodeType === Node.TEXT_NODE ? first.textContent : el.textContent) || '').trim()
}
function collectJumps() {
  const box = tabWrapRef.value
  if (!box) { jumpLinks.value = []; return }
  const next = jumpEls().map(headingText).filter(Boolean)
  if (next.join('\n') !== jumpLinks.value.join('\n')) jumpLinks.value = next
}
function jumpTo(i: number) {
  const el = jumpEls()[i]
  const target = (el?.closest('.section, .ms-block') as HTMLElement | null) || el
  target?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}
let jumpObserver: MutationObserver | null = null
let jumpTimer: ReturnType<typeof setTimeout> | null = null
onMounted(() => {
  collectJumps()
  if (tabWrapRef.value) {
    jumpObserver = new MutationObserver(() => {
      if (jumpTimer) clearTimeout(jumpTimer)
      jumpTimer = setTimeout(collectJumps, 150)
    })
    jumpObserver.observe(tabWrapRef.value, { childList: true, subtree: true })
  }
})
onBeforeUnmount(() => { jumpObserver?.disconnect(); if (jumpTimer) clearTimeout(jumpTimer) })
watch(activeTab, () => nextTick(collectJumps))

// Watch for tab changes and update URL
watch(activeTab, (newTab) => {
  router.replace({ query: { ...route.query, tab: newTab } })
})

// Watch for URL changes and update active tab
watch(() => route.query.tab, (newTab) => {
  if (newTab && typeof newTab === 'string') {
    activeTab.value = newTab as any
  }
})

// With no media server, Libraries / Output / Automation are hidden (they only
// configure server libraries, saving to disk and webhooks). A link or a
// remembered ?tab= pointing at one lands on General instead.
const SERVER_ONLY_TABS = new Set(['libraries', 'output', 'automation'])
watch([serverless, activeTab], ([isServerless, tab]) => {
  if (isServerless && SERVER_ONLY_TABS.has(tab)) activeTab.value = 'general'
}, { immediate: true })

// libraryGroups/mediaServers/automation.preferredPosterServer are bound
// directly to the store with no local staging ref (Quirk #79/#119/#120),
// so an unsaved edit deliberately survives leaving and returning to
// Settings (rather than being silently discarded) -- the per-field
// "● Unsaved" indicator (LibraryGroupCard.vue's mergeUnsaved, plus the
// existing whole-section yellow border) is what tells you it still needs
// saving. A revert-on-confirmed-leave version of this was tried and
// reverted at the user's own request: they preferred the edit staying
// visible with a clear "still unsaved" marker over it silently vanishing
// the moment you navigate away, even with a confirm dialog in between.
onBeforeRouteLeave(async () => {
  // Deliberately no longer stops scan polling here -- that's owned by
  // App.vue now (see its own comment), specifically so a scan started from
  // this page keeps its globally-visible overlay updated even after
  // navigating away from Settings.
  if (!hasUnsavedChanges.value) return true
  return await confirmDialog({
    title: 'Leave this page?',
    message: 'You have unsaved changes.',
    confirmLabel: 'Leave',
    danger: true,
  })
})

onMounted(() => {
  const handleBeforeUnload = (e: BeforeUnloadEvent) => {
    if (hasUnsavedChanges.value) {
      e.preventDefault()
      e.returnValue = ''
    }
  }
  window.addEventListener('beforeunload', handleBeforeUnload)

  onBeforeUnmount(() => {
    window.removeEventListener('beforeunload', handleBeforeUnload)
  })
})
</script>

<template>
  <div class="view">
    <div class="settings-header">
      <PageHeader title="Settings">
        <template #actions>
          <div class="header-status">
            <span v-if="hasUnsavedChanges" class="unsaved-badge">Unsaved Changes</span>
            <span v-if="saved" :class="['save-status', saved.startsWith('Error') || saved.startsWith('Not saved') ? 'error' : 'success']">
              {{ saved }}
            </span>
          </div>
        </template>
      </PageHeader>
    </div>

    <!-- Section list (left on desktop, a scrolling row on phones) -->
    <div class="settings-body">
    <nav class="tabs-container" aria-label="Settings sections">
      <div class="tabs">
        <span class="tab-group">Setup</span>
        <button
          :class="['tab', { active: activeTab === 'general' }]"
          @click="activeTab = 'general'"
        >
          General
        </button>
        <button
          :class="['tab', { active: activeTab === 'media-servers' }]"
          @click="activeTab = 'media-servers'"
        >
          Media Servers
        </button>
        <button
          v-if="!serverless"
          :class="['tab', { active: activeTab === 'libraries' }]"
          @click="activeTab = 'libraries'"
        >
          Libraries
        </button>
        <button
          :class="['tab', { active: activeTab === 'ratings' }]"
          @click="activeTab = 'ratings'"
        >
          Sources
        </button>
        <span class="tab-group">Posters</span>
        <button
          v-if="!serverless"
          :class="['tab', { active: activeTab === 'output' }]"
          @click="activeTab = 'output'"
        >
          Output
        </button>
        <button
          v-if="!serverless"
          :class="['tab', { active: activeTab === 'automation' }]"
          @click="activeTab = 'automation'"
        >
          Automation
        </button>
        <button
          :class="['tab', { active: activeTab === 'notifications' }]"
          @click="activeTab = 'notifications'"
        >
          Notifications
        </button>
        <span class="tab-group">System</span>
        <button
          :class="['tab', { active: activeTab === 'performance' }]"
          @click="activeTab = 'performance'"
        >
          Performance
        </button>
        <button
          :class="['tab', { active: activeTab === 'advanced' }]"
          @click="activeTab = 'advanced'"
        >
          Advanced
        </button>
        <button
          :class="['tab', { active: activeTab === 'cleanup' }]"
          @click="activeTab = 'cleanup'"
        >
          Cleanup
        </button>
        <button
          :class="['tab', { active: activeTab === 'security' }]"
          @click="activeTab = 'security'"
        >
          Security
        </button>
      </div>
    </nav>

    <!-- Tab Content -->
    <div ref="tabWrapRef" class="tab-content-wrapper">
      <!-- v1.9.109: one page header for every Settings page: its name, what it
           is for, and links to its sections. -->
      <header class="page-head">
        <h2 class="page-head-title">{{ pageInfo.title }}</h2>
        <p class="page-head-what">{{ pageInfo.what }}</p>
        <nav v-if="jumpLinks.length > 1" class="page-jump" aria-label="On this page">
          <button v-for="(l, i) in jumpLinks" :key="i" type="button" class="page-jump-link" @click="jumpTo(i)">{{ l }}</button>
        </nav>
      </header>
      <GeneralTab
        :changed="sectionsWithChanges"
        :apiOrder="apiOrder"
        v-if="activeTab === 'general'"
        :theme="localTheme"
        :posterDensity="localPosterDensity"
        :deduplicateMovies="localDeduplicateMovies"
        :defaultSort="localDefaultSort"
        :timezone="localTimezone"
        :tmdbApiKey="localTmdbApiKey"
        :tvdbApiKey="localTvdbApiKey"
        :fanartApiKey="localFanartApiKey"
        :testingKeys="testingApiKeys"
        :apiKeyTestResults="apiKeyTestResults"
        :unsavedChanges="hasUnsavedChanges"
        @update:theme="localTheme = $event as Theme"
        @update:posterDensity="localPosterDensity = $event"
        @update:deduplicateMovies="localDeduplicateMovies = $event"
        @update:defaultSort="localDefaultSort = $event"
        @update:timezone="localTimezone = $event"
        @update:tmdbApiKey="localTmdbApiKey = $event"
        @update:tvdbApiKey="localTvdbApiKey = $event"
        @update:fanartApiKey="localFanartApiKey = $event"
        @test-api-key="testSingleApiKey"
        @save="saveSettings"
      />

      <GeneralTab
        :changed="sectionsWithChanges"
        :apiOrder="apiOrder"
        v-if="activeTab === 'ratings'"
        part="ratings"
        :theme="localTheme"
        :posterDensity="localPosterDensity"
        :deduplicateMovies="localDeduplicateMovies"
        :defaultSort="localDefaultSort"
        :timezone="localTimezone"
        :tmdbApiKey="localTmdbApiKey"
        :tvdbApiKey="localTvdbApiKey"
        :fanartApiKey="localFanartApiKey"
        :testingKeys="testingApiKeys"
        :apiKeyTestResults="apiKeyTestResults"
        :unsavedChanges="hasUnsavedChanges"
        @update:theme="localTheme = $event as Theme"
        @update:posterDensity="localPosterDensity = $event"
        @update:deduplicateMovies="localDeduplicateMovies = $event"
        @update:defaultSort="localDefaultSort = $event"
        @update:timezone="localTimezone = $event"
        @update:tmdbApiKey="localTmdbApiKey = $event"
        @update:tvdbApiKey="localTvdbApiKey = $event"
        @update:fanartApiKey="localFanartApiKey = $event"
        @test-api-key="testSingleApiKey"
        @save="saveSettings"
      />

      <LibrariesTab
        :changed="sectionsWithChanges"
        v-if="activeTab === 'libraries' && !serverless"
        :plexUrl="localPlexUrl"
        :plexToken="localPlexToken"
        :libraries="localLibraries"
        :tvShowLibraries="localTvShowLibraries"
        :savedLibraryIds="savedLibraryIds"
        :savedTvShowLibraryIds="savedTvShowLibraryIds"
        :plexLibraries="plexLibraries"
        :scanCooldown="scanCooldown"
        :scanningLibraryId="scanningLibraryId"
        :schedulerEnabled="localSchedulerEnabled"
        :schedulerCronExpression="localSchedulerCronExpression"
        :schedulerLibraryIds="localSchedulerLibraryIds"
        :schedulerNextRun="schedulerNextRun"
        :defaultLabelsToRemove="localDefaultLabelsToRemove"
        :defaultTvLabelsToRemove="localDefaultTvLabelsToRemove"
        :unsavedChanges="hasUnsavedChanges"
        :schedulerChanged="sectionsWithChanges.scheduler"
        :movieLibrariesChanged="sectionsWithChanges.movieLibraries"
        :tvLibrariesChanged="sectionsWithChanges.tvLibraries"
        :initialLibraryGroups="initialLibraryGroups"
        :initialLabelsToRemove="initialLabelsToRemove"
        :initialTvLabelsToRemove="initialTvLabelsToRemove"
        :kometaCompatibility="localKometaCompatibility"
        @update:kometaCompatibility="localKometaCompatibility = $event; sectionsWithChanges.automation = true; hasUnsavedChanges = true"
        @update:libraries="localLibraries = $event; hasUnsavedChanges = true"
        @update:tvShowLibraries="localTvShowLibraries = $event; hasUnsavedChanges = true"
        @update:schedulerEnabled="localSchedulerEnabled = $event"
        @update:schedulerCronExpression="localSchedulerCronExpression = $event"
        @update:schedulerLibraryIds="localSchedulerLibraryIds = $event"
        @update:defaultLabelsToRemove="localDefaultLabelsToRemove = $event; hasUnsavedChanges = true"
        @update:defaultTvLabelsToRemove="localDefaultTvLabelsToRemove = $event; hasUnsavedChanges = true"
        @scan-library="scanLibrary"
        @save="saveSettings"
        @library-removed="pendingLibraryCacheCleanup.add($event)"
      />

      <!-- Integrations content removed -->

      <MediaServersTab
        v-if="activeTab === 'media-servers'"
        :plexUrl="localPlexUrl"
        :plexToken="localPlexToken"
        :testConnection="testConnection"
        :testConnectionLoading="testConnectionLoading"
        :plexConnectionChanged="sectionsWithChanges.plexConnection"
        :plexServersChanged="sectionsWithChanges.mediaServersPlex"
        :jellyfinServersChanged="sectionsWithChanges.mediaServersJellyfin"
        :embyServersChanged="sectionsWithChanges.mediaServersEmby"
        :siloServersChanged="sectionsWithChanges.mediaServersSilo"
        :radarrChanged="sectionsWithChanges.arrRadarr"
        :sonarrChanged="sectionsWithChanges.arrSonarr"
        :posterApiChanged="sectionsWithChanges.posterApi"
        @update:plexUrl="localPlexUrl = $event"
        @update:plexToken="localPlexToken = $event"
        @test-connection="testPlexConnection"
        @save="saveSettings"
        @server-removed="pendingServerCachePurge.add($event)"
        @primary-plex-removed="onPrimaryPlexRemoved"
      />

      <OutputTab
        :changed="sectionsWithChanges"
        v-if="activeTab === 'output'"
        :movieSaveLocation="localMovieSaveLocation"
        :tvShowSaveLocation="localTvShowSaveLocation"
        :collectionSaveLocation="localCollectionSaveLocation"
        :tvShowSaveMode="localTvShowSaveMode"
        :saveBatchInSubfolder="localSaveBatch"
        :saveToAssetFolderOnSend="localSaveToAssetFolderOnSend"
        :outputFormat="localOutputFormat"
        :jpgQuality="localJpgQuality"
        :pngCompression="localPngCompression"
        :webpQuality="localWebpQuality"
        :serverUploadFormat="localServerUploadFormat"
        :titleCardUploadFormat="localTitleCardUploadFormat"
        :titleCardJpgQuality="localTitleCardJpgQuality"
        :imageQualityChanged="sectionsWithChanges.imageQuality"
        :unsavedChanges="hasUnsavedChanges"
        @update:movieSaveLocation="localMovieSaveLocation = $event"
        @update:tvShowSaveLocation="localTvShowSaveLocation = $event"
        @update:collectionSaveLocation="localCollectionSaveLocation = $event"
        @update:tvShowSaveMode="localTvShowSaveMode = $event"
        @update:saveBatchInSubfolder="localSaveBatch = $event"
        @update:saveToAssetFolderOnSend="localSaveToAssetFolderOnSend = $event"
        @update:outputFormat="localOutputFormat = $event; sectionsWithChanges.imageQuality = true; hasUnsavedChanges = true"
        @update:jpgQuality="localJpgQuality = $event; sectionsWithChanges.imageQuality = true; hasUnsavedChanges = true"
        @update:pngCompression="localPngCompression = $event; sectionsWithChanges.imageQuality = true; hasUnsavedChanges = true"
        @update:webpQuality="localWebpQuality = $event; sectionsWithChanges.imageQuality = true; hasUnsavedChanges = true"
        @update:serverUploadFormat="localServerUploadFormat = $event; sectionsWithChanges.imageQuality = true; hasUnsavedChanges = true"
        @update:titleCardUploadFormat="localTitleCardUploadFormat = $event; sectionsWithChanges.imageQuality = true; hasUnsavedChanges = true"
        @update:titleCardJpgQuality="localTitleCardJpgQuality = $event; sectionsWithChanges.imageQuality = true; hasUnsavedChanges = true"
        @save="saveSettings"
      />

      <PerformanceTab
        :changed="sectionsWithChanges"
        v-if="activeTab === 'performance'"
        :concurrentRenders="localConcurrentRenders"
        :useOverlayCache="localUseOverlayCache"
        :unsavedChanges="hasUnsavedChanges"
        :scanRunning="scan.running.value"
        :tmdbRateLimit="localTmdbRateLimit"
        :tvdbRateLimit="localTvdbRateLimit"
        :memoryLimit="localMemoryLimit"
        :trustedProxies="localTrustedProxies"
        :performanceChanged="sectionsWithChanges.performance"
        :uiAnimations="localUiAnimations"
        @update:uiAnimations="localUiAnimations = $event"
        @update:concurrentRenders="localConcurrentRenders = $event; sectionsWithChanges.performance = true; hasUnsavedChanges = true"
        @update:useOverlayCache="localUseOverlayCache = $event; sectionsWithChanges.performance = true; hasUnsavedChanges = true"
        @update:tmdbRateLimit="localTmdbRateLimit = $event; sectionsWithChanges.performance = true; hasUnsavedChanges = true"
        @update:tvdbRateLimit="localTvdbRateLimit = $event; sectionsWithChanges.performance = true; hasUnsavedChanges = true"
        @update:memoryLimit="localMemoryLimit = $event; sectionsWithChanges.performance = true; hasUnsavedChanges = true"
        @update:trustedProxies="localTrustedProxies = $event; sectionsWithChanges.rateLimits = true; hasUnsavedChanges = true"
        @clear-frontend-cache="clearCache"
        @clear-backend-cache="clearBackendCache"
        @save="saveSettings"
      />

      <AutomationTab
        v-if="activeTab === 'automation' && !serverless"
        :webhookAutoSend="localWebhookAutoSend"
        :webhookAutoLabels="localWebhookAutoLabels"
        :labelToAdd="localLabelToAdd"
        :webhookAlwaysRegenerateSeason="localWebhookAlwaysRegenerateSeason"
        :webhookSecret="localWebhookSecret"
        :existingContentMode="localExistingContentMode"
        :retryUntilTemplateMet="localRetryUntilTemplateMet"
        :retryIntervalHours="localRetryIntervalHours"
        :retryMaxAttempts="localRetryMaxAttempts"
        :reuseCachedPosterDays="localReuseCachedPosterDays"
        :sendLogosToPlex="localSendLogosToPlex"
        :logoDefaultsChanged="sectionsWithChanges.logoDefaults"
        :automationChanged="sectionsWithChanges.automation"
        :unsavedChanges="hasUnsavedChanges"
        @update:webhookAutoSend="localWebhookAutoSend = $event; sectionsWithChanges.automation = true; hasUnsavedChanges = true"
        @update:webhookAutoLabels="localWebhookAutoLabels = $event; sectionsWithChanges.automation = true; hasUnsavedChanges = true"
        @update:labelToAdd="localLabelToAdd = $event; sectionsWithChanges.automation = true; hasUnsavedChanges = true"
        @update:webhookAlwaysRegenerateSeason="localWebhookAlwaysRegenerateSeason = $event; sectionsWithChanges.automation = true; hasUnsavedChanges = true"
        @update:webhookSecret="localWebhookSecret = $event; sectionsWithChanges.automation = true; hasUnsavedChanges = true"
        @update:existingContentMode="localExistingContentMode = $event; sectionsWithChanges.automation = true; hasUnsavedChanges = true"
        @update:retryUntilTemplateMet="localRetryUntilTemplateMet = $event; sectionsWithChanges.automation = true; hasUnsavedChanges = true"
        @update:retryIntervalHours="localRetryIntervalHours = $event; sectionsWithChanges.automation = true; hasUnsavedChanges = true"
        @update:retryMaxAttempts="localRetryMaxAttempts = $event; sectionsWithChanges.automation = true; hasUnsavedChanges = true"
        @update:reuseCachedPosterDays="localReuseCachedPosterDays = $event; sectionsWithChanges.automation = true; hasUnsavedChanges = true"
        @update:sendLogosToPlex="localSendLogosToPlex = $event; hasUnsavedChanges = true"
        @save="saveSettings"
      />

      <NotificationsTab
        :changed="sectionsWithChanges"
        v-if="activeTab === 'notifications'"
        :discordEnabled="localDiscordEnabled"
        :discordWebhookUrl="localDiscordWebhookUrl"
        :discordNotifyLibraries="localDiscordNotifyLibraries"
        :discordNotifyBatch="localDiscordNotifyBatch"
        :discordNotifyManual="localDiscordNotifyManual"
        :discordNotifyWebhook="localDiscordNotifyWebhook"
        :discordNotifyAutoGenerate="localDiscordNotifyAutoGenerate"
        :discordNotifyMediaMirror="localDiscordNotifyMediaMirror"
        :discordNotifyMediuxFollow="localDiscordNotifyMediuxFollow"
        :discordNotifyAppUpdates="localDiscordNotifyAppUpdates"
        :discordNotifyOverlayRefresh="localDiscordNotifyOverlayRefresh"
        :appriseEnabled="localAppriseEnabled"
        :appriseUrls="localAppriseUrls"
        :appriseNotifyLibraries="localAppriseNotifyLibraries"
        :appriseNotifyBatch="localAppriseNotifyBatch"
        :appriseNotifyManual="localAppriseNotifyManual"
        :appriseNotifyWebhook="localAppriseNotifyWebhook"
        :appriseNotifyAutoGenerate="localAppriseNotifyAutoGenerate"
        :appriseNotifyMediaMirror="localAppriseNotifyMediaMirror"
        :appriseNotifyMediuxFollow="localAppriseNotifyMediuxFollow"
        :appriseNotifyAppUpdates="localAppriseNotifyAppUpdates"
        :appriseNotifyOverlayRefresh="localAppriseNotifyOverlayRefresh"
        :libraries="localLibraries"
        :tvShowLibraries="localTvShowLibraries"
        :unsavedChanges="hasUnsavedChanges"
        @update:discordEnabled="localDiscordEnabled = $event; hasUnsavedChanges = true"
        @update:discordWebhookUrl="localDiscordWebhookUrl = $event; hasUnsavedChanges = true"
        @update:discordNotifyLibraries="localDiscordNotifyLibraries = $event; hasUnsavedChanges = true"
        @update:discordNotifyBatch="localDiscordNotifyBatch = $event; hasUnsavedChanges = true"
        @update:discordNotifyManual="localDiscordNotifyManual = $event; hasUnsavedChanges = true"
        @update:discordNotifyWebhook="localDiscordNotifyWebhook = $event; hasUnsavedChanges = true"
        @update:discordNotifyAutoGenerate="localDiscordNotifyAutoGenerate = $event; hasUnsavedChanges = true"
        @update:discordNotifyMediaMirror="localDiscordNotifyMediaMirror = $event; hasUnsavedChanges = true"
        @update:discordNotifyMediuxFollow="localDiscordNotifyMediuxFollow = $event; hasUnsavedChanges = true"
        @update:discordNotifyAppUpdates="localDiscordNotifyAppUpdates = $event; hasUnsavedChanges = true"
        @update:discordNotifyOverlayRefresh="localDiscordNotifyOverlayRefresh = $event; hasUnsavedChanges = true"
        @update:appriseEnabled="localAppriseEnabled = $event; hasUnsavedChanges = true"
        @update:appriseUrls="localAppriseUrls = $event; hasUnsavedChanges = true"
        @update:appriseNotifyLibraries="localAppriseNotifyLibraries = $event; hasUnsavedChanges = true"
        @update:appriseNotifyBatch="localAppriseNotifyBatch = $event; hasUnsavedChanges = true"
        @update:appriseNotifyManual="localAppriseNotifyManual = $event; hasUnsavedChanges = true"
        @update:appriseNotifyWebhook="localAppriseNotifyWebhook = $event; hasUnsavedChanges = true"
        @update:appriseNotifyAutoGenerate="localAppriseNotifyAutoGenerate = $event; hasUnsavedChanges = true"
        @update:appriseNotifyMediaMirror="localAppriseNotifyMediaMirror = $event; hasUnsavedChanges = true"
        @update:appriseNotifyMediuxFollow="localAppriseNotifyMediuxFollow = $event; hasUnsavedChanges = true"
        @update:appriseNotifyAppUpdates="localAppriseNotifyAppUpdates = $event; hasUnsavedChanges = true"
        @update:appriseNotifyOverlayRefresh="localAppriseNotifyOverlayRefresh = $event; hasUnsavedChanges = true"
        @save="saveSettings"
      />

      <AdvancedTab
        :changed="sectionsWithChanges"
        v-if="activeTab === 'advanced'"
        :dbExporting="dbExporting"
        :dbImporting="dbImporting"
        :showDbImportModal="showDbImportModal"
        :dbImportText="dbImportText"
        :apiOrder="apiOrder"
        :unsavedChanges="hasUnsavedChanges"
        :dbExportIncludeSecrets="dbExportIncludeSecrets"
        @update:showDbImportModal="showDbImportModal = $event"
        @update:dbImportText="dbImportText = $event"
        @update:apiOrder="apiOrder = $event; sectionsWithChanges.apiKeys = true; hasUnsavedChanges = true"
        @update:dbExportIncludeSecrets="dbExportIncludeSecrets = $event"
        @export-db="handleDbExport"
        @import-db="handleDbImport"
        @save="saveSettings"
      />
      <SecurityTab v-if="activeTab === 'security'" />
      <CleanupTab
        :changed="sectionsWithChanges"
        v-if="activeTab === 'cleanup'"
        :scheduleEnabled="localCleanupScheduleEnabled"
        :scheduleCronExpression="localCleanupScheduleCronExpression"
        :scheduleCategories="localCleanupScheduleCategories"
        :scheduleHistoryDays="localCleanupScheduleHistoryDays"
        :unsavedChanges="hasUnsavedChanges"
        @update:scheduleEnabled="localCleanupScheduleEnabled = $event; sectionsWithChanges.scheduler = true; hasUnsavedChanges = true"
        @update:scheduleCronExpression="localCleanupScheduleCronExpression = $event; sectionsWithChanges.scheduler = true; hasUnsavedChanges = true"
        @update:scheduleCategories="localCleanupScheduleCategories = $event; sectionsWithChanges.scheduler = true; hasUnsavedChanges = true"
        @update:scheduleHistoryDays="localCleanupScheduleHistoryDays = $event; sectionsWithChanges.scheduler = true; hasUnsavedChanges = true"
        @save="saveSettings"
      />
    </div>
    </div>
  </div>
</template>

<style scoped>
.serverless-note {
  padding: 16px 0;
  color: var(--text-secondary, inherit);
}
.view {
  display: flex;
  flex-direction: column;
  height: 100%;
  /* clip, not hidden: same clipping, but no scroll box, so the sticky Save
     row sticks to the window (the page itself scrolls). */
  overflow: clip;
}

.settings-header {
  padding: 10px 24px;
  border-bottom: 1px solid var(--border);
  background: var(--bg-secondary);
}

.settings-header > .ui-page-header {
  align-items: center;
  margin: 0;
}

.header-status {
  display: flex;
  align-items: center;
  gap: 12px;
}

.unsaved-badge {
  padding: 6px 12px;
  background: rgba(255, 193, 7, 0.15);
  border: 1px solid rgba(255, 193, 7, 0.3);
  border-radius: 6px;
  color: #ffb000;
  font-size: var(--fs-small);
  font-weight: 500;
}

.version-chip {
  padding: 6px 12px;
  background: rgba(61, 214, 183, 0.15);
  border: 1px solid rgba(61, 214, 183, 0.3);
  border-radius: 6px;
  color: var(--accent);
  font-size: var(--fs-small);
  font-weight: 500;
  font-family: var(--font-mono);
}

.save-status {
  padding: 6px 12px;
  border-radius: 6px;
  font-size: var(--fs-small);
  font-weight: 500;
}

.save-status.success {
  background: rgba(0, 255, 0, 0.15);
  border: 1px solid rgba(0, 255, 0, 0.3);
  color: #00ff00;
}

.save-status.error {
  background: rgba(255, 0, 0, 0.15);
  border: 1px solid rgba(255, 0, 0, 0.3);
  color: #ff6b6b;
}

.settings-body {
  display: grid;
  grid-template-columns: 200px minmax(0, 1fr);
  align-items: start;
  flex: 1;
}

.tabs-container {
  padding: 16px 12px 16px 0;
  border-right: 1px solid var(--border);
  align-self: stretch;
}

/* The container stretches to the page height (for its border), so the list
   inside it is what sticks while the settings scroll. */
.tabs {
  display: flex;
  flex-direction: column;
  gap: 1px;
  position: sticky;
  top: 16px;
  max-height: calc(100vh - 32px);
  overflow-y: auto;
}

.tab-group {
  font-size: var(--fs-meta);
  color: var(--text-tertiary);
  padding: 14px 12px 6px;
}

.tab-group:first-child { padding-top: 0; }

.tab {
  position: relative;
  padding: 7px 12px;
  background: transparent;
  border: none;
  border-radius: 6px;
  color: var(--text-secondary);
  font-size: var(--fs-body);
  font-weight: 400;
  text-align: left;
  cursor: pointer;
  transition: background-color 0.12s, color 0.12s;
  white-space: nowrap;
}

.tab:hover {
  color: var(--text-primary);
}

.tab.active {
  color: var(--text-primary);
  font-weight: 600;
  background: rgba(255, 255, 255, 0.05);
}

.tab.active::before {
  content: '';
  position: absolute;
  left: 0;
  top: 8px;
  bottom: 8px;
  width: 2px;
  border-radius: 2px;
  background: var(--accent);
}

@media (max-width: 900px) {
  .settings-body { grid-template-columns: minmax(0, 1fr); }
  .tabs-container { position: sticky; top: 0; z-index: 5; background: var(--bg); border-right: 0; border-bottom: 1px solid var(--border); padding: 0 16px; }
  .tabs { position: static; max-height: none; flex-direction: row; overflow-x: auto; gap: 4px; }
  .tab-group { display: none; }
  .tab { padding: 10px 12px; border-radius: 0; }
  .tab.active { background: transparent; }
  .tab.active::before { left: 12px; right: 12px; top: auto; bottom: 0; width: auto; height: 2px; }
}

.tab-content-wrapper {
  flex: 1;
  overflow: clip;
  background: var(--bg-primary);
}

/* Mobile responsive styles */
@media (max-width: 900px) {
  .settings-header {
    padding: 16px;
  }

  .header-status {
    flex-wrap: wrap;
    gap: 8px;
  }

  .tabs-container {
    padding: 0 12px;
  }

  .tabs {
    gap: 2px;
    -webkit-overflow-scrolling: touch;
  }

  .tab {
    padding: 10px 14px;
    font-size: var(--fs-small);
  }
}

@media (max-width: 600px) {
  .settings-header {
    padding: 12px;
  }

  .header-status {
    width: 100%;
  }

  .unsaved-badge,
  .version-chip,
  .save-status {
    padding: 4px 8px;
    font-size: var(--fs-caption);
  }

  .tabs-container {
    padding: 0 8px;
  }

  .tabs {
    gap: 0;
  }

  .tab {
    padding: 10px 12px;
    font-size: var(--fs-meta);
  }
}

/* Phones: the tab pages nest padded boxes three deep; trim the padding so
   the fields get the width. :deep() because each tab has its own styles. */
@media (max-width: 600px) {
  .tab-content-wrapper :deep(.tab-content) {
    padding: 12px 2px;
  }

  .tab-content-wrapper :deep(.section) {
    padding: 14px 12px;
  }
}

/* Settings density (v1.9.10): the same spacing, heading and hint styles on
   every page, set once here. :deep() because each page has its own styles. */
.tab-content-wrapper :deep(.section) {
  padding: 16px 18px;
  margin-bottom: 12px;
  border-radius: 10px;
}
.tab-content-wrapper :deep(.section > h3),
.tab-content-wrapper :deep(.section-header-inline h3),
.tab-content-wrapper :deep(.section .section-head h3) {
  margin: 0 0 4px;
  font-size: var(--fs-lead);
  font-weight: 600;
  color: var(--text-primary);
}
.tab-content-wrapper :deep(.section-description) {
  margin: 0 0 12px;
  font-size: var(--fs-small);
  line-height: 1.45;
  color: var(--text-secondary);
  max-width: 80ch;
}
.tab-content-wrapper :deep(.help-text) {
  font-size: var(--fs-meta);
  line-height: 1.45;
  max-width: 75ch;
}
/* Folded block: a row that opens to show its settings. The summary carries
   the name, what it is for and its status, so nothing is hidden silently. */
.tab-content-wrapper :deep(details.fold) {
  border: 1px solid var(--border);
  border-radius: 10px;
  margin-bottom: 8px;
  background: rgba(255, 255, 255, 0.015);
}
.tab-content-wrapper :deep(details.fold > summary) {
  list-style: none;
  cursor: pointer;
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 16px;
}
.tab-content-wrapper :deep(details.fold > summary::-webkit-details-marker) { display: none; }
.tab-content-wrapper :deep(details.fold > summary::before) {
  content: '';
  width: 7px; height: 7px; flex-shrink: 0;
  border-right: 1.5px solid var(--text-secondary);
  border-bottom: 1.5px solid var(--text-secondary);
  transform: rotate(-45deg);
  transition: transform 0.15s ease;
}
.tab-content-wrapper :deep(details.fold[open] > summary::before) { transform: rotate(45deg); }
.tab-content-wrapper :deep(.fold-name) { font-weight: 600; color: var(--text-primary); font-size: var(--fs-body); }
.tab-content-wrapper :deep(.fold-what) { color: var(--text-secondary); font-size: var(--fs-small); flex: 1; min-width: 0; }
.tab-content-wrapper :deep(.fold-status) { font-size: var(--fs-meta); color: var(--text-secondary); white-space: nowrap; }
.tab-content-wrapper :deep(.fold-status.on) { color: var(--accent); }
.tab-content-wrapper :deep(details.fold > .fold-body) { padding: 0 16px 14px 35px; }
@media (max-width: 700px) {
  .tab-content-wrapper :deep(.fold-what) { display: none; }
}
/* Page heading: the section list already says where you are, so keep it small. */
.tab-content-wrapper :deep(.tab-content > h2),
.tab-content-wrapper :deep(.media-servers-tab > h2) {
  margin: 0 0 12px;
  font-size: var(--fs-heading);
  font-weight: 600;
}
/* The page's Save row sticks to the bottom of the window, so it never needs
   scrolling to and takes no box of its own. */
.tab-content-wrapper :deep(.tab-content > .actions),
.tab-content-wrapper :deep(.media-servers-tab > .save-row) {
  position: sticky;
  bottom: 0;
  z-index: 5;
  margin: 8px 0 0;
  padding: 12px 0;
  border: 0;
  border-top: 1px solid var(--border);
  background: var(--bg);
  display: flex;
  justify-content: flex-start;
}
.tab-content-wrapper :deep(.tab-content),
.tab-content-wrapper :deep(.media-servers-tab) { padding-top: 16px; }

/* v1.9.109: the page header, and section cards with a clear head. */
.page-head { padding: 20px 20px 16px; border-bottom: 1px solid var(--border); display: flex; flex-direction: column; gap: 6px; }
.page-head-title { margin: 0; font-size: var(--fs-page, 24px); font-weight: 700; color: var(--text-primary); }
.page-head-what { margin: 0; font-size: var(--fs-body); color: var(--text-secondary); max-width: 80ch; }
.page-jump { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 6px; }
.page-jump-link { padding: 4px 12px; border-radius: 999px; border: 1px solid var(--border); background: rgba(255, 255, 255, 0.04); color: var(--text-secondary); font-size: var(--fs-meta); cursor: pointer; }
.page-jump-link:hover { color: var(--accent); border-color: rgba(61, 214, 183, 0.5); }
.tab-content-wrapper :deep(.tab-content > h2),
.tab-content-wrapper :deep(.media-servers-tab > h2),
.tab-content-wrapper :deep(.tab-content > h2 + .section-description),
.tab-content-wrapper :deep(.media-servers-tab > h2 + .hint) { display: none; }
.tab-content-wrapper :deep(.section) { margin-bottom: 20px; scroll-margin-top: 16px; }
.tab-content-wrapper :deep(.ms-block) { scroll-margin-top: 16px; }
.tab-content-wrapper :deep(.section > h3) { font-size: var(--fs-lead); font-weight: 700; }
.tab-content-wrapper :deep(.section > h3 + .section-description),
.tab-content-wrapper :deep(.section > h3:not(:has(+ .section-description))) {
  padding-bottom: 12px;
  margin-bottom: 14px;
  border-bottom: 1px solid var(--border);
}
.tab-content-wrapper :deep(.section > h3 + .section-description) { margin-top: 0; max-width: none; }
.tab-content-wrapper :deep(.section > h3:not(:has(+ .section-description))) { margin-bottom: 14px; }
@media (max-width: 600px) {
  .page-head { padding: 14px 12px 12px; }
}
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .unsaved-badge { color: color-mix(in srgb, #ffb000 55%, black); }
:root[data-theme='light'] .version-chip { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .save-status.success { color: color-mix(in srgb, #00ff00 55%, black); }
:root[data-theme='light'] .save-status.error { color: color-mix(in srgb, #ff6b6b 55%, black); }
:root[data-theme='light'] .tab-content-wrapper :deep(.fold-status.on) { color: color-mix(in srgb, var(--accent) 75%, black); }
</style>
