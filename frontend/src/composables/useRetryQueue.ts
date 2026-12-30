/**
 * The History page's Retry Queue tab: the queued items, their reasons, Retry Now and
 * Dismiss. Split out of HistoryView.vue.
 */
import { ref, type Ref } from 'vue'
import { useNotification } from '@/composables/useNotification'

export interface RetryQueueItem {
  id: number
  rating_key: string
  media_type: string
  library_id: string | null
  template_id: string
  preset_id: string
  title: string | null
  reason: string | null
  first_queued_at: string
  last_attempted_at: string | null
  retry_count: number
  status: string
  // MediUX creator ranking (Quirk #250)
  creator_wait?: number | null
  sent_creator?: string | null
  sent_source?: string | null
}

export function useRetryQueue({ activeTab, apiBase }: {
  activeTab: Ref<'history' | 'retry-queue' | 'drift'>
  apiBase: string
}) {
  const { success, error: notifyError, info } = useNotification()
  // Retry queue state
  const retryItems = ref<RetryQueueItem[]>([])
  const retryLoading = ref(false)
  const retryCount = ref(0)
  const retryActionInProgress = ref<string | null>(null)

  const retryNextRun = ref<string | null>(null)

  // What each reason means for the user: what the item is waiting for.
  const getRetryReasonHelp = (reason: string | null): string => {
    switch (reason) {
      case 'no_logo': return 'Sent without a logo. Redone once TMDb/Fanart has one.'
      case 'logo_fallback': return 'Sent with the fallback design (no logo yet). Redone with this design once a logo exists.'
      case 'poster_fallback': return 'No poster matched the design’s filter, so another was used. Redone once one matches.'
      case 'no_logo_and_poster_fallback': return 'Missing both a matching poster and a logo. Redone once both exist.'
      case 'manual_textless_pending': return 'Added by hand: redone once a textless poster exists.'
      case 'mediux_creator': return 'Redone if a higher-ranked MediUX creator posts a set.'
      case 'no_poster': return 'TMDb and Fanart had no poster art yet, so nothing was sent. Tried again until art exists.'
      default: return ''
    }
  }

  const fetchRetryQueue = async () => {
    retryLoading.value = true
    try {
      const res = await fetch(`${apiBase}/api/retry-queue`)
      if (!res.ok) throw new Error(`Failed to fetch retry queue: ${res.status}`)
      const data = await res.json()
      retryItems.value = data.items || []
      retryCount.value = data.pending_count || 0
      retryNextRun.value = data.next_run || null
    } catch (e: any) {
      console.error('[RETRY_QUEUE] Error:', e)
    } finally {
      retryLoading.value = false
    }
  }

  const switchToRetry = () => {
    activeTab.value = 'retry-queue'
    fetchRetryQueue()
  }

  const retryNow = async (rating_key: string) => {
    retryActionInProgress.value = rating_key
    try {
      const res = await fetch(`${apiBase}/api/retry-queue/${rating_key}/retry-now`, { method: 'POST' })
      if (!res.ok) throw new Error(`Retry failed: ${res.status}`)
      const still = await res.json().catch(() => null)
      await fetchRetryQueue()
      if (still?.resolved ?? !retryItems.value.some(i => i.rating_key === rating_key)) success(still?.status === 'skipped' ? 'No longer needed, so it left the list.' : 'Done. It has left the list.')
      else info(still?.reason ? `Not sent: ${still.reason}` : 'Tried again. It is still waiting, so it stays in the list.')
    } catch (e: any) {
      notifyError("Couldn't retry it now. The log has the details.")
      console.error('[RETRY_QUEUE] Retry failed:', e)
    } finally {
      retryActionInProgress.value = null
    }
  }

  // One title at a time, so the servers aren't flooded.
  const retryAllText = ref('')
  const retryAll = async () => {
    const list = retryItems.value.slice()
    let left = 0
    let failed = 0
    retryActionInProgress.value = 'all'
    try {
      for (const [i, it] of list.entries()) {
        retryAllText.value = `Trying ${i + 1} of ${list.length}`
        try {
          const res = await fetch(`${apiBase}/api/retry-queue/${it.rating_key}/retry-now`, { method: 'POST' })
          if (!res.ok) failed++
          else if ((await res.json().catch(() => null))?.resolved) left++
        } catch { failed++ }
      }
    } finally {
      retryAllText.value = ''
      retryActionInProgress.value = null
    }
    await fetchRetryQueue()
    const text = `${left} of ${list.length} done, ${list.length - left - failed} still waiting${failed ? `, ${failed} couldn't be tried` : ''}.`
    if (failed) notifyError(text)
    else info(text)
  }

  const dismissItem = async (rating_key: string) => {
    retryActionInProgress.value = `dismiss_${rating_key}`
    try {
      const res = await fetch(`${apiBase}/api/retry-queue/${rating_key}`, { method: 'DELETE' })
      if (!res.ok) throw new Error(`Dismiss failed: ${res.status}`)
      await fetchRetryQueue()
    } catch (e: any) {
      console.error('[RETRY_QUEUE] Dismiss failed:', e)
    } finally {
      retryActionInProgress.value = null
    }
  }

  const getRetryReasonLabel = (reason: string | null): string => {
    switch (reason) {
      case 'no_logo': return 'No logo found'
      case 'logo_fallback': return 'Logo fallback used'
      case 'poster_fallback': return 'No textless poster'
      case 'no_logo_and_poster_fallback': return 'No logo + textless'
      case 'manual_textless_pending': return 'Waiting for textless poster (manual)'
      case 'mediux_creator': return 'Waiting for a better MediUX creator'
      case 'no_poster': return 'No poster art yet'
      default: return reason || 'Unknown'
    }
  }

  const getRetryReasonClass = (reason: string | null): string => {
    switch (reason) {
      case 'no_logo': return 'reason-logo'
      case 'logo_fallback': return 'reason-logo'
      case 'poster_fallback': return 'reason-poster'
      case 'no_logo_and_poster_fallback': return 'reason-both'
      case 'manual_textless_pending': return 'reason-poster'
      case 'mediux_creator': return 'reason-poster'
      case 'no_poster': return 'reason-poster'
      default: return 'reason-unknown'
    }
  }

  return {
    retryItems,
    retryLoading,
    retryCount,
    retryActionInProgress,
    retryNextRun,
    getRetryReasonHelp,
    fetchRetryQueue,
    switchToRetry,
    retryNow,
    retryAll,
    retryAllText,
    dismissItem,
    getRetryReasonLabel,
    getRetryReasonClass,
  }
}
