import { useState, useRef, useEffect } from 'react'
import { askEzra, wakeBackend } from '../lib/api'
import { copyText, ensureProtocol, splitLinks } from '../lib/utils'
import s from '../styles/Directory.module.css'

const CHIPS = ['Gate opening time', 'Shuttle buses', 'Where is the venue?']
const HELLO = { hello: true, text: "Hi, I'm Ezra 👋 Ask me anything an attendee has asked you about Reboot Camp." }

const Angel = () => (
  <span className={s.angel}><i className={s.wingL} /><i className={s.wingR} /><i className={s.angelBody} /></span>
)

// Ezra: the mascot in the corner and the chat window it opens.
// onLog(question) opens the question form; onQr(link) opens the QR pop-up.
export default function Ezra({ onLog, onQr }) {
  const [open, setOpen] = useState(false)
  const [msgs, setMsgs] = useState([HELLO])
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [copied, setCopied] = useState(null)
  const end = useRef()

  useEffect(() => { end.current?.scrollIntoView({ block: 'end' }) }, [msgs, busy, open])

  async function send(question) {
    question = question.trim()
    if (!question || busy) return
    // the last three exchanges go along, so "and what time does it close?" makes sense
    const history = msgs.filter(m => !m.hello).slice(-6).map(m => ({ me: !!m.me, text: m.text.slice(0, 2000) }))
    setText('')
    setMsgs(m => [...m, { me: true, text: question }])
    setBusy(true)
    try {
      const r = await askEzra(question, history)
      setMsgs(m => [...m, { text: r.answer, sources: r.sources, links: r.links, unsure: r.unsure, question }])
    } catch (err) {
      setMsgs(m => [...m, { text: err.status === 429 ? err.message : "I couldn't reach the info desk just now. Please try again in a minute." }])
    }
    setBusy(false)
  }

  function copy(url) {
    copyText(url).then(() => {
      setCopied(url)
      setTimeout(() => setCopied(null), 2000)
    }).catch(() => {})
  }

  // a link inside RebootDesk (#questions) opens its form here; a QR code of it would lead nowhere
  const card = (key, name, url, question) => (
    <div key={key} className={s.linkCard}>
      <b>{name}</b>
      <div className={s.row}>
        {url.startsWith('#') ? (
          <button className={`${s.btn} ${s.btnMain}`} onClick={() => { setOpen(false); onLog(question) }}>Open the form</button>
        ) : (
          <>
            <button className={`${s.btn} ${s.btnMain}`} onClick={() => onQr({ name, url })}>QR code</button>
            <button className={s.btn} onClick={() => copy(url)}>{copied === url ? '✓ Copied' : 'Copy link'}</button>
          </>
        )}
      </div>
    </div>
  )

  // Addresses written in an answer (from the FAQ, not the Links tab) get a QR code and Copy link too
  function textCards(m) {
    if (m.me) return null
    const listed = (m.links || []).map(l => ensureProtocol(l.url))
    const urls = [...new Set(splitLinks(m.text).filter(p => p.url).map(p => ensureProtocol(p.url)))].filter(u => !listed.includes(u))
    // one address from one entry: name it after that entry ("Key contact details"); otherwise show the address
    const name = u => urls.length === 1 && m.sources?.length === 1 ? m.sources[0].label.split(' › ').pop() : u.replace(/^https?:\/\//, '')
    return urls.map(u => card(u, name(u), u))
  }

  if (!open) {
    return (
      <button className={s.ezra} aria-label="Chat with Ezra" onClick={() => { setOpen(true); wakeBackend() }}>
        <Angel />
      </button>
    )
  }

  return (
    <div className={s.chat} role="dialog" aria-label="Chat with Ezra">
      <div className={s.chatHead}>
        <span className={s.avatar}><Angel /></span>
        <div><b>Ezra</b><small>Reboot Camp info desk helper</small></div>
        <button className={s.close} aria-label="Close chat" onClick={() => setOpen(false)}>✕</button>
      </div>
      <div className={s.chatBody} aria-live="polite">
        {msgs.map((m, i) => (
          <div key={i} className={`${s.msg} ${m.me ? s.msgMe : ''}`}>
            {splitLinks(m.text).map((p, n) => p.url
              ? <a key={n} href={ensureProtocol(p.url)} target="_blank" rel="noopener noreferrer">{p.url}</a>
              : p)}
            {m.links?.map(l => card(l.id, l.name, l.url.startsWith('#') ? l.url : ensureProtocol(l.url), m.question))}
            {textCards(m)}
            {/* every answer says where it came from; tap to read the entry word for word */}
            {m.sources?.map((src, n) => src.answer ? (
              <details key={n} className={s.src}>
                <summary>Source: {src.label}</summary>
                <blockquote>{src.question && <b>{src.question} </b>}{src.answer}</blockquote>
              </details>
            ) : (
              <div key={n} className={s.src}><span>Source: {src.label}</span></div>
            ))}
            {m.unsure && (
              <div className={s.row} style={{ marginTop: 9 }}>
                <button className={`${s.btn} ${s.btnMain}`} onClick={() => { setOpen(false); onLog(m.question) }}>Log this question</button>
              </div>
            )}
          </div>
        ))}
        {busy && <div className={s.msg}>Ezra is thinking…</div>}
        <span ref={end} />
      </div>
      <div className={s.chips}>
        {CHIPS.map(c => <button key={c} onClick={() => send(c)}>{c}</button>)}
      </div>
      <form className={s.chatForm} onSubmit={e => { e.preventDefault(); send(text) }}>
        <input
          value={text}
          onChange={e => setText(e.target.value)}
          placeholder="Ask Ezra anything…"
          aria-label="Your question"
          maxLength={500}
        />
        <button type="submit" aria-label="Send" disabled={busy || !text.trim()}>➤</button>
      </form>
      <p className={s.chatNote}>Ezra can get things wrong. If unsure, escalate to your lead.</p>
    </div>
  )
}
