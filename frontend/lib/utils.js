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
