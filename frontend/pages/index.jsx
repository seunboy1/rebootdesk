import { useEffect, useState } from 'react'
import Head from 'next/head'
import { fetchLinks, fetchAnnouncements, logQuestion, fetchMyQuestions } from '../lib/api'
import { DESKS, FOLLOW_UPS, SESSIONS, SAMPLE_ITEMS, LOST_FORM_URL, LOST_SHEET_URL } from '../lib/constants'
import { copyText, ensureProtocol, lagosTime } from '../lib/utils'
import Gate from '../components/Gate'
import Ezra from '../components/Ezra'
import QrModal from '../components/QrModal'
import s from '../styles/Directory.module.css'

// Line icons, drawn on a 24x24 grid
const ICONS = {
  link: <><path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/></>,
  news: <><path d="M4 10v4h3l7 4V6l-7 4H4z"/><path d="M17 9a4 4 0 0 1 0 6"/></>,
  question: <><circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.6 2.2c-.7.4-1.1 1-1.1 1.8"/><path d="M12 17h.01"/></>,
  box: <><path d="M3 8l9-5 9 5v8l-9 5-9-5V8z"/><path d="M3 8l9 5 9-5M12 13v8"/></>,
  search: <><circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/></>,
  grid: <><rect x="4" y="4" width="6.5" height="6.5" rx="1.5"/><rect x="13.5" y="4" width="6.5" height="6.5" rx="1.5"/><rect x="4" y="13.5" width="6.5" height="6.5" rx="1.5"/><rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1.5"/></>,
  list: <><path d="M5 7h14M5 12h14M5 17h14"/></>,
  map: <><path d="M12 21s7-6.2 7-11a7 7 0 1 0-14 0c0 4.8 7 11 7 11z"/><circle cx="12" cy="10" r="2.5"/></>,
  connect: <><path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z"/></>,
  giving: <><path d="M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.5A4 4 0 0 1 19 10c0 5.6-7 10-7 10z"/></>,
  doc: <><path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4M9 12h6M9 16h6"/></>,
  camera: <><path d="M4 8h3l2-3h6l2 3h3v11H4z"/><circle cx="12" cy="13" r="3.5"/></>,
}
// Each link category borrows a drawing; anything else gets the link icon
const CAT_ICON = { camp: 'map', team: 'question', 'new here': 'doc', care: 'connect' }

const Icon = ({ name }) => {
  const key = (name || '').toLowerCase()
  return <svg className={s.icon} viewBox="0 0 24 24" aria-hidden="true">{ICONS[CAT_ICON[key] || key] || ICONS.link}</svg>
}

const Logo = () => (
  <span className={s.logo}>
    <svg viewBox="0 0 88 40"><path d="M8 20C8 6 24 6 32 20S48 34 56 20S80 6 80 20C80 34 64 34 56 20S40 6 32 20S8 34 8 20Z" /></svg>
  </span>
)

const VIEWS = [['links', 'link', 'Links'], ['announcements', 'news', 'Announcements'], ['questions', 'question', 'Questions'], ['lost', 'box', 'Lost & Found']]
const EMPTY_QUESTION = { desk: DESKS[0], question: '', follow_up: FOLLOW_UPS[0], attendee_contact: '' }

function Directory({ signOut }) {
  const [view, setView] = useState('links')
  const [links, setLinks] = useState([])
  const [announcements, setAnnouncements] = useState([])
  const [loadError, setLoadError] = useState('')
  const [loaded, setLoaded] = useState(false)
  const [q, setQ] = useState('')
  const [cat, setCat] = useState('all')
  const [listMode, setListMode] = useState(false)
  const [modal, setModal] = useState(null)
  const [toast, setToast] = useState('')

  // Questions
  const [name, setName] = useState('')
  const [form, setForm] = useState(EMPTY_QUESTION)
  const [mine, setMine] = useState([])
  const [saving, setSaving] = useState(false)
  const [formError, setFormError] = useState('')

  // Lost and Found (example items until the records sheet is connected)
  const [items, setItems] = useState(SAMPLE_ITEMS)
  const [lostQ, setLostQ] = useState('')
  const [session, setSession] = useState('')
  const [claiming, setClaiming] = useState(null)
  const [viewing, setViewing] = useState(null) // the item whose photo is open full size

  useEffect(() => {
    setName(localStorage.getItem('rd_name') || '')
    // a copied "Log a question" link opens straight on that tab
    const tab = window.location.hash.slice(1)
    if (VIEWS.some(v => v[0] === tab)) setView(tab)
    Promise.all([fetchLinks(), fetchAnnouncements()])
      .then(([l, a]) => { setLinks(l); setAnnouncements(a); setLoaded(true) })
      .catch(() => setLoadError("We couldn't load the links. Check your connection and reload the page."))
  }, [])

  // new announcements and answers arrive by themselves: on opening a tab, and every minute while the page is open
  function refresh() {
    fetchAnnouncements().then(setAnnouncements).catch(() => {})
    const who = localStorage.getItem('rd_name') || ''
    if (who.trim().length >= 2) fetchMyQuestions(who).then(setMine).catch(() => {})
  }
  useEffect(() => {
    refresh()
    const timer = setInterval(refresh, 60000)
    return () => clearInterval(timer)
  }, [view])

  function say(text) {
    setToast(text)
    setTimeout(() => setToast(''), 2400)
  }
  const copy = text => copyText(text).then(() => say('✓ Copied')).catch(() => say(text))

  // the moving bar is for what a member must not miss: anything marked important, and anything posted in the last day
  const DAY = 24 * 60 * 60 * 1000
  const headline = announcements.filter(a => a.important || Date.now() - new Date(a.created_at).getTime() < DAY)

  const cats = [...new Set(links.map(l => l.cat))]
  const needle = q.toLowerCase()
  const filtered = links.filter(l =>
    (cat === 'all' || l.cat === cat) && (!q || `${l.name} ${l.description} ${l.cat}`.toLowerCase().includes(needle))
  )

  async function submitQuestion(e) {
    e.preventDefault()
    setSaving(true)
    setFormError('')
    try {
      await logQuestion({ ...form, logged_by: name })
      localStorage.setItem('rd_name', name.trim())
      setForm({ ...EMPTY_QUESTION, desk: form.desk })
      say('Logged. The online desk can see it now.')
    } catch (err) {
      setFormError(err.message)
      setSaving(false)
      return
    }
    setSaving(false)
    // the question is saved; if the list can't refresh right now it catches up within a minute
    fetchMyQuestions(name).then(setMine).catch(() => {})
  }

  function logFromEzra(question) {
    setForm(f => ({ ...f, question: question || '' }))
    setView('questions')
    window.scrollTo(0, 0)
  }

  const lostNeedle = lostQ.toLowerCase()
  const shownItems = items.filter(i => (!session || i.session === session) && `${i.name} ${i.desc}`.toLowerCase().includes(lostNeedle))

  function addPhoto(e, item) {
    const file = e.target.files[0]
    if (!file) return
    // shown from the phone's own copy; nothing is uploaded until the records sheet is connected
    setItems(items.map(i => i === item ? { ...i, photo: URL.createObjectURL(file) } : i))
    say('Photo added (example only)')
  }

  function recordCollection(e, item) {
    e.preventDefault()
    const f = new FormData(e.target)
    setItems(items.map(i => i === item ? { ...i, out: `Collected by ${f.get('who')} · ${f.get('proof')} · just now` } : i))
    setClaiming(null)
    say('Collection recorded (example only)')
  }

  return (
    <div className={s.page}>
      <Head><title>Reboot Info Desk</title></Head>
      <i className={s.blob} />
      <div className={s.wrap}>
        <header className={s.header}>
          <Logo />Reboot Info Desk
          <nav className={s.nav}>
            {VIEWS.map(([key, icon, label]) => (
              <button key={key} className={view === key ? s.navOn : ''} onClick={() => { setView(key); window.scrollTo(0, 0) }}>
                <Icon name={icon} />{label}
              </button>
            ))}
          </nav>
        </header>

        {view === 'links' && (
          <>
            {headline.length > 0 && (
              <div className={s.annBar}>
                <div className={s.annLabel}><Icon name="news" /><span>Announcements</span></div>
                <div className={s.annWin}>
                  <div className={s.annMove}>
                    {/* shown twice so the moving text loops without a gap */}
                    {[0, 1].map(n => headline.map(a => (
                      <span key={`${n}-${a.id}`} aria-hidden={n === 1}><b>{a.title}</b><span>{a.message}</span></span>
                    )))}
                  </div>
                </div>
                <button className={s.annAll} onClick={() => setView('announcements')}>See all {announcements.length}</button>
              </div>
            )}

            <div className={s.sec}><Icon name="link" />Links</div>
            <div className={s.controls}>
              <label className={s.search}>
                <Icon name="search" />
                <input type="search" placeholder="Search…" aria-label="Search links" value={q} onChange={e => setQ(e.target.value)} />
              </label>
              <select className={s.select} aria-label="Category" value={cat} onChange={e => setCat(e.target.value)}>
                <option value="all">All Categories</option>
                {cats.map(c => <option key={c} value={c}>{c}</option>)}
              </select>
              <div className={s.toggle}>
                <button className={listMode ? '' : s.toggleOn} aria-label="Grid view" onClick={() => setListMode(false)}><Icon name="grid" /></button>
                <button className={listMode ? s.toggleOn : ''} aria-label="List view" onClick={() => setListMode(true)}><Icon name="list" /></button>
              </div>
            </div>

            {loadError && <p className={s.empty} role="alert">{loadError}</p>}
            {!loadError && filtered.length === 0 && <p className={s.empty}>{links.length ? 'Nothing found. Try a different search.' : loaded ? 'No links available yet.' : 'Loading links…'}</p>}
            <div className={`${s.grid} ${listMode ? s.list : ''}`}>
              {filtered.map(link => {
                // an address starting with # is a form inside RebootDesk, such as "Log a question"
                const inApp = link.url.startsWith('#')
                return (
                  <div key={link.id} className={s.tile}>
                    <div className={s.tileHead}>
                      <span className={s.tileIcon}><Icon name={link.cat} /></span>
                      <span>{link.cat}</span>
                    </div>
                    <h3>{link.name}</h3>
                    {link.description && <p>{link.description}</p>}
                    <div className={s.actions}>
                      {inApp
                        ? <button className={`${s.btn} ${s.btnMain}`} onClick={() => { setView(link.url.slice(1)); window.scrollTo(0, 0) }}>Open form</button>
                        : <button className={`${s.btn} ${s.btnMain}`} onClick={() => setModal(link)}>QR Code</button>}
                      <button className={s.btn} onClick={() => copy(inApp ? `${window.location.origin}/${link.url}` : ensureProtocol(link.url))}>Copy Link</button>
                    </div>
                  </div>
                )
              })}
            </div>
          </>
        )}

        {view === 'announcements' && (
          <>
            <div className={s.sec}><Icon name="news" />Announcements</div>
            {announcements.length === 0 && <p className={s.empty}>No announcements at this time.</p>}
            <div className={s.cards}>
              {announcements.map(a => (
                <div key={a.id} className={s.card}><div className={s.hd}><h3>{a.title}</h3>{a.important && <span className={`${s.pill} ${s.new}`}>Important</span>}</div><p>{a.message}</p><div className={s.meta}>{lagosTime(a.created_at)}</div></div>
              ))}
            </div>
          </>
        )}

        {view === 'questions' && (
          <>
            <form className={s.formCard} onSubmit={submitQuestion}>
              <div className={s.formTop}><small>Info desk form</small><h2>Log a question</h2>
                <p>Use this when Ezra and the FAQ don't have the answer. The online desk answers it, and Ezra knows it from then on.</p></div>
              <label className={s.lab}>Your name<input className={s.field} autoComplete="name" minLength={2} maxLength={80} required value={name} onChange={e => setName(e.target.value)} /></label>
              <label className={s.lab}>Your desk
                <select className={s.field} value={form.desk} onChange={e => setForm({ ...form, desk: e.target.value })}>{DESKS.map(d => <option key={d}>{d}</option>)}</select></label>
              <label className={s.lab}>The attendee's question
                <textarea className={s.field} minLength={3} maxLength={1000} required placeholder="Write it the way they asked it" value={form.question} onChange={e => setForm({ ...form, question: e.target.value })} /></label>
              <fieldset className={s.lab}><legend>How will the attendee get the answer?</legend>
                {FOLLOW_UPS.map(f => (
                  <label key={f} className={s.opt}><input type="radio" name="follow_up" checked={form.follow_up === f} onChange={() => setForm({ ...form, follow_up: f })} />{f}</label>
                ))}</fieldset>
              <label className={s.lab}>Attendee's name and number (optional)
                <input className={s.field} maxLength={200} placeholder="Only if they are happy to share it" value={form.attendee_contact} onChange={e => setForm({ ...form, attendee_contact: e.target.value })} /></label>
              {formError && <p className={s.error} role="alert">{formError}</p>}
              <button className={`${s.btn} ${s.btnRed}`} disabled={saving}>{saving ? 'Sending…' : 'Submit question'}</button>
            </form>

            <div className={s.sec}><Icon name="question" />My questions</div>
            {mine.length === 0 && <p className={s.empty}>Questions you log will show here with their answers.</p>}
            <div className={s.cards}>
              {mine.map(m => (
                <div key={m.id} className={s.card}>
                  <div className={s.hd}><h3>{m.question}</h3><span className={`${s.pill} ${m.status === 'answered' ? s.done : s.open}`}>{m.status === 'answered' ? 'Answered' : 'Open'}</span></div>
                  {m.status === 'answered' && <div className={s.answer}>{m.answer}</div>}
                  <div className={s.meta}>{m.desk} · logged {lagosTime(m.created_at)}{m.status === 'answered' && ` · answered by ${m.answered_by}`}</div>
                </div>
              ))}
            </div>
          </>
        )}

        {view === 'lost' && (
          <>
            <div className={s.sec}><Icon name="box" />Lost and Found</div>
            <div className={s.lostControls}>
              {LOST_FORM_URL && <a className={`${s.btn} ${s.btnRed}`} href={LOST_FORM_URL} target="_blank" rel="noopener noreferrer">Log a found item ↗</a>}
              {LOST_SHEET_URL && <a className={s.btn} href={LOST_SHEET_URL} target="_blank" rel="noopener noreferrer">Open the records sheet ↗</a>}
            </div>
            <div className={s.controls}>
              <label className={s.search}>
                <Icon name="search" />
                <input type="search" placeholder="Search: phone, wallet, black…" aria-label="Search items" value={lostQ} onChange={e => setLostQ(e.target.value)} />
              </label>
              <select className={s.select} aria-label="Session" value={session} onChange={e => setSession(e.target.value)}>
                <option value="">All sessions</option>
                {SESSIONS.map(x => <option key={x}>{x}</option>)}
              </select>
            </div>
            <p className={s.notice}>Example items. Search, photos and collection records go live once the records sheet is connected; a photo added here is not saved yet. Until then, record collections in the sheet. Leads: add a photo upload question to the Lost and Found form, and each item will arrive with its picture.</p>
            {shownItems.length === 0 && <p className={s.empty}>No item matches. Offer to have it announced, and take the person's details.</p>}
            <div className={s.cards} style={{ marginTop: 14 }}>
              {shownItems.map(item => (
                <div key={item.name} className={s.card}>
                  {item.photo ? (
                    <button className={s.photo} onClick={() => setViewing(item)} aria-label={`View the photo of ${item.name}`}>
                      <img src={item.photo} alt={`Photo of ${item.name}`} />
                    </button>
                  ) : (
                    <label className={s.addPhoto}>
                      <input type="file" accept="image/*" onChange={e => addPhoto(e, item)} />
                      <Icon name="camera" />Add a photo
                    </label>
                  )}
                  <small>{item.session}</small>
                  <div className={s.hd}><h3>{item.name}</h3><span className={`${s.pill} ${item.out ? s.done : s.open}`}>{item.out ? 'Collected' : 'With us'}</span></div>
                  <p>{item.desc}</p>
                  <div className={s.meta}>Received by {item.by}</div>
                  {item.out && <div className={s.answer}>{item.out}</div>}
                  {!item.out && claiming !== item.name && (
                    <div className={s.row} style={{ marginTop: 12 }}><button className={s.btn} onClick={() => setClaiming(item.name)}>Record collection</button></div>
                  )}
                  {!item.out && claiming === item.name && (
                    <form className={s.inline} onSubmit={e => recordCollection(e, item)}>
                      <label className={s.lab}>Collector's name<input className={s.field} name="who" required /></label>
                      <label className={s.lab}>Phone number<input className={s.field} name="phone" type="tel" /></label>
                      <label className={s.lab}>How did they prove it is theirs?<input className={s.field} name="proof" required placeholder="Unlocked the phone, described the contents…" /></label>
                      <button className={`${s.btn} ${s.btnRed}`}>Save and release item</button>
                    </form>
                  )}
                </div>
              ))}
            </div>
          </>
        )}

        <footer className={s.footer}>
          Reboot Camp 2026 Info Desk · <a href="/admin">Admin</a>
          {signOut && <> · <button onClick={signOut}>Sign out</button></>}
        </footer>
      </div>

      {modal && <QrModal link={modal} onClose={() => setModal(null)} />}
      {viewing && (
        <div className={s.overlay} onClick={e => e.target === e.currentTarget && setViewing(null)}>
          <div className={`${s.modal} ${s.photoModal}`} role="dialog" aria-label={`Photo of ${viewing.name}`}>
            <h2>{viewing.name}</h2>
            <img src={viewing.photo} alt={`Photo of ${viewing.name}`} />
            <p>{viewing.desc}</p>
            <button className={s.btn} onClick={() => setViewing(null)}>Close</button>
          </div>
        </div>
      )}
      {toast && <div className={s.toast} role="status">{toast}</div>}
      <Ezra onLog={logFromEzra} onQr={setModal} />
    </div>
  )
}

export default function Home() {
  return <Gate role="team">{({ signOut }) => <Directory signOut={signOut} />}</Gate>
}
