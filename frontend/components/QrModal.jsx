import { useState } from 'react'
import { QRCodeSVG } from 'qrcode.react'
import { copyText, ensureProtocol } from '../lib/utils'
import s from '../styles/Directory.module.css'

// The QR pop-up: show it to an attendee to scan, or copy the link
export default function QrModal({ link, onClose }) {
  const [copied, setCopied] = useState(false)
  const url = ensureProtocol(link.url)
  const copy = () => copyText(url).then(() => { setCopied(true); setTimeout(() => setCopied(false), 2000) }).catch(() => {})

  return (
    <div className={s.overlay} onClick={e => e.target === e.currentTarget && onClose()}>
      <div className={s.modal} role="dialog" aria-label={`QR code for ${link.name}`}>
        <h2>{link.name}</h2>
        <QRCodeSVG className={s.qr} value={url} size={220} level="H" />
        <p className={s.url}>{url}</p>
        <div className={s.actions} style={{ paddingTop: 0 }}>
          <a className={`${s.btn} ${s.btnMain}`} href={url} target="_blank" rel="noopener noreferrer">Open Link ↗</a>
          <button className={s.btn} onClick={copy}>{copied ? '✓ Copied' : 'Copy'}</button>
        </div>
        <button className={s.btn} onClick={onClose}>Close</button>
      </div>
    </div>
  )
}
