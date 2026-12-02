/**
 * Ensure URL has a protocol prefix.
 * If the URL doesn't start with http:// or https://, prepends https://
 */
export function ensureProtocol(url) {
  if (!url) return url
  if (url.startsWith('http://') || url.startsWith('https://')) return url
  return `https://${url}`
}

// A web address in Ezra's answer: with http(s):// or www., or a bare domain followed by a path (bit.ly/abc)
const URL_RX = /(?:https?:\/\/|www\.)[^\s<>"]+|\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:com|org|net|ng|ly|io|me|co)\/[^\s<>"]*/gi

/** Split text into plain strings and { url } pieces, so the addresses can be shown as links. A full stop or bracket after an address stays text. */
export function splitLinks(text) {
  const parts = []
  let last = 0
  for (const m of text.matchAll(URL_RX)) {
    const url = m[0].replace(/[.,!?;:)\]'"]+$/, '')
    parts.push(text.slice(last, m.index), { url })
    last = m.index + url.length
  }
  parts.push(text.slice(last))
  return parts
}

/** Keep the last good copy of a list on the phone, for a weak signal. Gives the list back. */
export function keep(key, rows) {
  try { localStorage.setItem(`rd_keep_${key}`, JSON.stringify({ at: new Date().toISOString(), rows })) } catch {}
  return rows
}

/** The copy keep() saved: { at, rows }, or null. */
export function kept(key) {
  try { return JSON.parse(localStorage.getItem(`rd_keep_${key}`)) } catch { return null }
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

/**
 * Shrink a photo from the phone before sending it: at most 1280px on its long side, as a JPEG.
 * A phone photo is several megabytes; this brings it to roughly 150 KB, which loads fast on a weak signal.
 * Resolves to the picture as text (a data: address).
 */
export function shrinkPhoto(file) {
  return new Promise((resolve, reject) => {
    const img = new Image()
    img.onload = () => {
      let out = ''
      // try smaller and smaller until it fits the backend's limit
      for (const [side, quality] of [[1280, 0.72], [960, 0.6], [720, 0.5]]) {
        const scale = Math.min(1, side / Math.max(img.width, img.height))
        const canvas = document.createElement('canvas')
        canvas.width = Math.round(img.width * scale)
        canvas.height = Math.round(img.height * scale)
        canvas.getContext('2d').drawImage(img, 0, 0, canvas.width, canvas.height)
        out = canvas.toDataURL('image/jpeg', quality)
        if (out.length <= 650000) break
      }
      URL.revokeObjectURL(img.src)
      out.length <= 650000 ? resolve(out) : reject(new Error('That photo is too large. Try another one.'))
    }
    img.onerror = () => reject(new Error("We couldn't read that photo. Try another one."))
    img.src = URL.createObjectURL(file)
  })
}
