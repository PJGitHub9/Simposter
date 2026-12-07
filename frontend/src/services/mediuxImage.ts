// MediUX images. Since v1.8.110 they live on img.mediux.io and are public, so the
// browser loads them directly (thumbnails use MediUX's small AVIF copy). Older
// links saved before that (images.mediux.io) go through Simposter's
// /api/mediux/image, which redirects them to the same image on the new host.
import { getApiBase } from './apiBase'

const MEDIUX_LEGACY = /^https:\/\/images\.mediux\.io\/assets\/([A-Za-z0-9-]+)\?v=(\d+)/
const MEDIUX_NEW = /^https:\/\/img\.mediux\.io\/assets\/(?:original|jpg)\/([A-Za-z0-9-]+)\.[a-z]+$/

export type MediuxSize = 'thumb' | 'jpg' | 'original'

export function mediuxDisplayUrl<T extends string | null | undefined>(url: T, size: MediuxSize = 'jpg'): T | string {
  const m = MEDIUX_NEW.exec(url || '')
  if (m) return size === 'thumb' ? `https://img.mediux.io/assets/w300/${m[1]}.avif` : (url as string)
  const old = MEDIUX_LEGACY.exec(url || '')
  if (!old) return url
  return `${getApiBase()}/api/mediux/image?asset=${old[1]}&v=${old[2]}&size=${size}`
}

/** Thumbnail src for a candidate: MediUX's small copy, anything else unchanged. */
export function candidateThumb(img: { url: string; thumb?: string; source?: string }): string {
  if ((img.source || '').toLowerCase() === 'mediux') return mediuxDisplayUrl(img.url, 'thumb')
  return img.thumb || img.url
}
