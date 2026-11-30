/**
 * Ensure URL has a protocol prefix.
 * If the URL doesn't start with http:// or https://, prepends https://
 */
export function ensureProtocol(url) {
  if (!url) return url
  if (url.startsWith('http://') || url.startsWith('https://')) return url
  return `https://${url}`
}

/** Copy text to the clipboard. Resolves when done; rejects where the browser refuses. */
export function copyText(text) {
  return navigator.clipboard ? navigator.clipboard.writeText(text) : Promise.reject(new Error('no clipboard'))
}

/** "Thursday 3 Dec, 3:10 pm", in Nigeria time whatever the phone is set to. */
export function lagosTime(iso) {
  if (!iso) return ''
  return new Date(iso).toLocaleString('en-GB', {
    timeZone: 'Africa/Lagos', weekday: 'long', day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit', hour12: true,
  })
}
