import { useEffect, useState } from 'react'
import Head from 'next/head'
import { fetchLinks, fetchAnnouncements, fetchGiving, logQuestion, fetchMyQuestions, fetchLost, logLostItem, addLostPhoto, collectLostItem, lostPhotoUrl } from '../lib/api'
import { DESKS, SESSIONS, LOST_FORM_URL, LOST_SHEET_URL } from '../lib/constants'
import { copyText, ensureProtocol, keep, kept, lagosTime, shrinkPhoto } from '../lib/utils'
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
    <svg viewBox="0 0 88 40"><path pathLength="260" d="M8 20C8 6 24 6 32 20S48 34 56 20S80 6 80 20C80 34 64 34 56 20S40 6 32 20S8 34 8 20Z" /></svg>
  </span>
)

const VIEWS = [['links', 'link', 'Links'], ['announcements', 'news', 'Announcements'], ['questions', 'question', 'Questions'], ['lost', 'box', 'Lost & Found'], ['giving', 'giving', 'Giving']]
const EMPTY_ITEM = { name: '', session: SESSIONS[0], description: '', photo: '' }
const EMPTY_QUESTION = { desk: DESKS[0], attendee_name: '', question: '', contact_type: 'phone', attendee_contact: '' }

function Directory({ signOut }) {
  const [view, setView] = useState('links')
  const [links, setLinks] = useState([])
  const [announcements, setAnnouncements] = useState([])
  const [accounts, setAccounts] = useState(null) // null until loaded
  const [loadError, setLoadError] = useState('')
  const [loaded, setLoaded] = useState(false)
  const [savedAt, setSavedAt] = useState('') // set while showing the copy kept on the phone, because the network failed
  const [q, setQ] = useState('')
  const [cat, setCat] = useState('all')
  const [listMode, setListMode] = useState(false)
  const [modal, setModal] = useState(null)
  const [toast, setToast] = useState('')

  // Questions
  const [name, setName] = useState('')
  const [form, setForm] = useState(EMPTY_QUESTION)
  const [mine, setMine] = useState([])
  const [qPane, setQPane] = useState('log') // the Questions tab shows the form or the member's own questions
  const [justLogged, setJustLogged] = useState(false)
  const [finding, setFinding] = useState(false)
  const [cleared, setCleared] = useState([]) // answered questions this member has finished with, hidden on this phone only
  const [saving, setSaving] = useState(false)
  const [formError, setFormError] = useState('')

  // Lost and Found
  const [items, setItems] = useState([])
  const [itemsLoaded, setItemsLoaded] = useState(false)
  const [logging, setLogging] = useState(false) // the "log a found item" form is open
  const [item, setItem] = useState(EMPTY_ITEM)
  const [itemError, setItemError] = useState('')
  const [stamp, setStamp] = useState(0) // changes after a new photo, so the picture is fetched afresh
  const [lostQ, setLostQ] = useState('')
  const [session, setSession] = useState('')
  const [claiming, setClaiming] = useState(null)
  const [viewing, setViewing] = useState(null) // the item whose photo is open full size

  useEffect(() => {
    setName(localStorage.getItem('rd_name') || '')
    // a copied "Log a question" link opens straight on that tab
    const tab = window.location.hash.slice(1)
    if (VIEWS.some(v => v[0] === tab)) setView(tab)
    // show the copy kept on the phone at once, then the fresh one when it arrives
    const old = { links: kept('links'), announcements: kept('announcements'), giving: kept('giving'), lost: kept('lost'), mine: kept('mine') }
    if (old.links) { setLinks(old.links.rows); setLoaded(true) }
    if (old.announcements) setAnnouncements(old.announcements.rows)
    if (old.giving) setAccounts(old.giving.rows)
    if (old.lost) { setItems(old.lost.rows); setItemsLoaded(true) }
    if (old.mine) setMine(old.mine.rows)
    try { setCleared(JSON.parse(localStorage.getItem('rd_cleared') || '[]')) } catch { }
    Promise.all([fetchLinks(), fetchAnnouncements()])
      .then(([l, a]) => { setLinks(keep('links', l)); setAnnouncements(keep('announcements', a)); setLoaded(true); setSavedAt('') })
      .catch(() => old.links ? setSavedAt(old.links.at) : setLoadError("We couldn't load the links. Check your connection and reload the page."))
    fetchGiving().then(g => setAccounts(keep('giving', g))).catch(() => setAccounts(a => a || []))
  }, [])

  const offline = () => setSavedAt(at => at || (kept('links') || {}).at || '')
  const loadItems = () => fetchLost().then(rows => { setItems(keep('lost', rows)); setItemsLoaded(true) }).catch(offline)

  // new announcements, answers and found items arrive by themselves: on opening a tab, and every minute while the page is open
  function refresh() {
    fetchAnnouncements().then(a => { setAnnouncements(keep('announcements', a)); setSavedAt('') }).catch(offline)
    const who = localStorage.getItem('rd_name') || ''
    if (who.trim().length >= 2) fetchMyQuestions(who).then(m => setMine(keep('mine', m))).catch(() => {})
    loadItems()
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

  // an address starting with # is a form inside RebootDesk, such as "Log a question"
  const tile = link => {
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
  }

  const shown = mine.filter(m => !cleared.includes(m.id))
  const answeredCount = shown.filter(m => m.status === 'answered').length
  function clearQuestion(id) {
    // keep only ids still on the list, so the saved list never grows past the member's own questions
    const next = [...cleared, id].filter(c => mine.some(m => m.id === c))
    setCleared(next)
    try { localStorage.setItem('rd_cleared', JSON.stringify(next)) } catch { }
  }

  // questions are kept on the server under the name they were logged with, so any phone can bring them back
  function showMine(e) {
    e.preventDefault()
    localStorage.setItem('rd_name', name.trim())
    setFinding(true)
    setFormError('')
    fetchMyQuestions(name.trim())
      .then(m => setMine(keep('mine', m)))
      .catch(() => setFormError("We couldn't load your questions. Check your connection and try again."))
      .finally(() => setFinding(false))
  }

  async function submitQuestion(e) {
    e.preventDefault()
    setSaving(true)
    setFormError('')
    try {
      await logQuestion({ ...form, logged_by: name })
      localStorage.setItem('rd_name', name.trim())
      setForm({ ...EMPTY_QUESTION, desk: form.desk })
      setJustLogged(true)
      say('Logged. The online desk can see it now.')
    } catch (err) {
      setFormError(err.message)
      setSaving(false)
      return
    }
    setSaving(false)
    // the question is saved; if the list can't refresh right now it catches up within a minute
    fetchMyQuestions(name).then(m => setMine(keep('mine', m))).catch(() => {})
  }

  function logFromEzra(question) {
    setForm(f => ({ ...f, question: question || '' }))
    setQPane('log')
    setView('questions')
    window.scrollTo(0, 0)
  }

  const lostNeedle = lostQ.toLowerCase()
  const shownItems = items.filter(i => (!session || i.session === session) && `${i.name} ${i.description}`.toLowerCase().includes(lostNeedle))

  // a photo is shrunk on the phone first, so it sends quickly on a weak signal
  async function pickPhoto(e, then) {
    const file = e.target.files[0]
    e.target.value = ''
    if (!file) return
    try {
      await then(await shrinkPhoto(file))
    } catch (err) {
      say(err.message)
    }
  }

  async function submitItem(e) {
    e.preventDefault()
    setSaving(true)
    setItemError('')
    try {
      await logLostItem({ ...item, photo: item.photo || null, received_by: name })
      localStorage.setItem('rd_name', name.trim())
      setItem(EMPTY_ITEM)
      setLogging(false)
      say('Item logged.')
      loadItems()
    } catch (err) {
      setItemError(err.message)
    }
    setSaving(false)
  }

  const addPhoto = (e, found) => pickPhoto(e, async photo => {
    await addLostPhoto(found.id, photo)
    setStamp(Date.now())
    say('Photo saved.')
    loadItems()
  })

  async function recordCollection(e, found) {
    e.preventDefault()
    const f = new FormData(e.target)
    try {
      await collectLostItem(found.id, { collected_by: f.get('who'), collector_phone: f.get('phone'), proof: f.get('proof'), released_by: f.get('me') })
      localStorage.setItem('rd_name', f.get('me').trim())
      setName(f.get('me'))
      setClaiming(null)
      say('Collection recorded.')
    } catch (err) {
      say(err.message)
    }
    loadItems()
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
        {savedAt && <p className={s.offline} role="status">No connection. Showing what was saved on this phone {lagosTime(savedAt)}. It updates by itself when the signal is back.</p>}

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
              {filtered.map(tile)}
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

        {view === 'giving' && (
          <>
            <div className={s.sec}><Icon name="giving" />Giving</div>
            <p className={s.lead}>Read the account out, or tap Copy and send it to the attendee.</p>
            {accounts === null && <p className={s.empty}>Loading accounts…</p>}
            {accounts?.length === 0 && <p className={s.empty}>No bank accounts added yet.</p>}
            <div className={s.cards}>
              {accounts?.map(g => (
                <div key={g.id} className={s.card}>
                  <div className={s.hd}><h3>{g.bank}</h3></div>
                  <div className={s.acctNo}>{g.account_number}</div>
                  <p>{g.account_name}</p>
                  {g.note && <div className={s.meta}>{g.note}</div>}
                  <div className={s.actions}>
                    <button className={`${s.btn} ${s.btnMain}`} onClick={() => copy(g.account_number)}>Copy number</button>
                    <button className={s.btn} onClick={() => copy(`${g.account_name}\n${g.account_number}\n${g.bank}`)}>Copy all details</button>
                  </div>
                </div>
              ))}
            </div>
          </>
        )}

        {view === 'questions' && (
          <>
            <div className={s.qSwitch} role="tablist">
              <button role="tab" aria-selected={qPane === 'log'} className={qPane === 'log' ? s.on : ''} onClick={() => { setQPane('log'); setFormError('') }}>Log a question</button>
              <button role="tab" aria-selected={qPane === 'mine'} className={qPane === 'mine' ? s.on : ''} onClick={() => { setQPane('mine'); setFormError(''); setJustLogged(false) }}>
                My questions{answeredCount > 0 && <span className={s.count}>{answeredCount}</span>}</button>
            </div>

            {qPane === 'log' && (
              <form className={s.formCard} onSubmit={submitQuestion}>
                <div className={s.formTop}><small>Info desk form</small><h2>Log a question</h2>
                  <p>Use this when Ezra and the FAQ don't have the answer. The online desk answers it and contacts the attendee, and Ezra knows it from then on.</p></div>
                <label className={s.lab}>Attendee's name<input className={s.field} minLength={2} maxLength={80} required value={form.attendee_name} onChange={e => setForm({ ...form, attendee_name: e.target.value })} /></label>
                <label className={s.lab}>Your desk
                  <select className={s.field} value={form.desk} onChange={e => setForm({ ...form, desk: e.target.value })}>{DESKS.map(d => <option key={d}>{d}</option>)}</select></label>
                <label className={s.lab}>The attendee's question
                  <textarea className={s.field} minLength={3} maxLength={1000} required placeholder="Write it the way they asked it" value={form.question} onChange={e => { setJustLogged(false); setForm({ ...form, question: e.target.value }) }} /></label>
                {/* the online desk sends the answer straight to the attendee */}
                <div className={s.contactRow}>
                  <label className={s.lab}>Reach them by
                    <select className={s.field} value={form.contact_type} onChange={e => setForm({ ...form, contact_type: e.target.value, attendee_contact: '' })}>
                      <option value="phone">Phone number</option>
                      <option value="email">Email</option>
                    </select></label>
                  {form.contact_type === 'email'
                    ? <label className={s.lab}>Attendee's email<input className={s.field} type="email" required maxLength={120} placeholder="name@example.com" value={form.attendee_contact} onChange={e => setForm({ ...form, attendee_contact: e.target.value })} /></label>
                    : <label className={s.lab}>Attendee's phone number<input className={s.field} type="tel" inputMode="tel" required minLength={7} maxLength={40} pattern="[0-9 ()+\-]{7,}" title="A phone number, for example 08031234567" placeholder="0803 123 4567" value={form.attendee_contact} onChange={e => setForm({ ...form, attendee_contact: e.target.value })} /></label>}
                </div>
                <label className={s.lab}>Your full name (to find this question later under "My questions")<input className={s.field} autoComplete="name" minLength={2} maxLength={80} required value={name} onChange={e => setName(e.target.value)} /></label>
                {formError && <p className={s.error} role="alert">{formError}</p>}
                <button className={`${s.btn} ${s.btnRed}`} disabled={saving}>{saving ? 'Sending…' : 'Submit question'}</button>
                {justLogged && <p className={s.loggedNote}>Logged. <button type="button" onClick={() => setQPane('mine')}>See it in My questions</button></p>}
              </form>
            )}

            {qPane === 'mine' && (
              <>
                <form className={s.formCard} onSubmit={showMine}>
                  <label className={s.lab}>Your full name, as you typed it when logging
                    <div className={s.findRow}>
                      <input className={s.field} autoComplete="name" minLength={2} maxLength={80} required placeholder="e.g. David Okafor" value={name} onChange={e => setName(e.target.value)} />
                      <button className={`${s.btn} ${s.btnRed}`} disabled={finding}>{finding ? 'Finding…' : 'Show'}</button>
                    </div></label>
                  {formError && <p className={s.error} role="alert">{formError}</p>}
                </form>
                {shown.length > 0 && <p className={s.tally}>{shown.filter(m => m.status === 'answered').length} answered · {shown.filter(m => m.status !== 'answered').length} waiting for the online desk</p>}
                {shown.length === 0 && <p className={s.empty}>{mine.length ? 'You have cleared all your answered questions.' : "Enter your full name and tap Show to see the questions you logged and their answers."}</p>}
                <div className={`${s.cards} ${s.mineCards}`}>
                  {shown.map(m => (
                    <div key={m.id} className={s.card}>
                      <div className={s.hd}><h3>{m.question}</h3><span className={`${s.pill} ${m.status === 'answered' ? s.done : s.open}`}>{m.status === 'answered' ? 'Answered' : 'Open'}</span></div>
                      {m.status === 'answered' && <div className={s.answer}>{m.answer}</div>}
                      <div className={s.meta}>{m.desk} · logged {lagosTime(m.created_at)}{m.status === 'answered' && ` · answered by ${m.answered_by}`}</div>
                      {m.status === 'answered' && <button className={s.clearBtn} onClick={() => clearQuestion(m.id)}>Clear</button>}
                    </div>
                  ))}
                </div>
              </>
            )}
          </>
        )}

        {view === 'lost' && (
          <>
            <div className={s.sec}><Icon name="box" />Lost and Found</div>
            <div className={s.lostControls}>
              <button className={`${s.btn} ${s.btnRed}`} onClick={() => setLogging(!logging)}>{logging ? 'Close the form' : 'Log a found item'}</button>
              {LOST_FORM_URL && <a className={s.btn} href={LOST_FORM_URL} target="_blank" rel="noopener noreferrer">Google Form ↗</a>}
              {LOST_SHEET_URL && <a className={s.btn} href={LOST_SHEET_URL} target="_blank" rel="noopener noreferrer">Records sheet ↗</a>}
            </div>

            {logging && (
              <form className={s.formCard} style={{ marginTop: 0, marginBottom: 16 }} onSubmit={submitItem}>
                <div className={s.formTop}><small>Lost and Found</small><h2>Log a found item</h2><p>Be as detailed as you can. A photo makes it much quicker to match an item to its owner.</p></div>
                <label className={s.lab}>Name of item<input className={s.field} required minLength={2} maxLength={120} placeholder="Black Samsung phone" value={item.name} onChange={e => setItem({ ...item, name: e.target.value })} /></label>
                <label className={s.lab}>Session
                  <select className={s.field} value={item.session} onChange={e => setItem({ ...item, session: e.target.value })}>{SESSIONS.map(x => <option key={x}>{x}</option>)}</select></label>
                <label className={s.lab}>Describe it (colour, brand, size, marks)
                  <textarea className={s.field} maxLength={600} value={item.description} onChange={e => setItem({ ...item, description: e.target.value })} /></label>
                {item.photo
                  ? <div className={s.photo}><img src={item.photo} alt="The photo you picked" /></div>
                  : null}
                <label className={s.addPhoto}>
                  <input type="file" accept="image/*" onChange={e => pickPhoto(e, async photo => setItem(i => ({ ...i, photo })))} />
                  <Icon name="camera" />{item.photo ? 'Change the photo' : 'Add a photo'}
                </label>
                <label className={s.lab}>Your name<input className={s.field} required minLength={2} maxLength={80} autoComplete="name" value={name} onChange={e => setName(e.target.value)} /></label>
                {itemError && <p className={s.error} role="alert">{itemError}</p>}
                <button className={`${s.btn} ${s.btnRed}`} disabled={saving}>{saving ? 'Saving…' : 'Save item'}</button>
              </form>
            )}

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
            {shownItems.length === 0 && (
              <p className={s.empty}>{!itemsLoaded ? 'Loading items…' : items.length ? "No item matches. Offer to have it announced, and take the person's details." : 'No found items logged yet.'}</p>
            )}
            <div className={s.cards} style={{ marginTop: 14 }}>
              {shownItems.map(found => (
                <div key={found.id} className={s.card}>
                  {found.has_photo ? (
                    <button className={s.photo} onClick={() => setViewing(found)} aria-label={`View the photo of ${found.name}`}>
                      <img src={`${lostPhotoUrl(found.id)}${lostPhotoUrl(found.id).includes('?') ? '&' : '?'}v=${stamp}`} alt={`Photo of ${found.name}`} loading="lazy" />
                    </button>
                  ) : (
                    <label className={s.addPhoto}>
                      <input type="file" accept="image/*" onChange={e => addPhoto(e, found)} />
                      <Icon name="camera" />Add a photo
                    </label>
                  )}
                  <small>{found.session}</small>
                  <div className={s.hd}><h3>{found.name}</h3><span className={`${s.pill} ${found.status === 'collected' ? s.done : s.open}`}>{found.status === 'collected' ? 'Collected' : 'With us'}</span></div>
                  {found.description && <p>{found.description}</p>}
                  <div className={s.meta}>Received by {found.received_by} · {lagosTime(found.created_at)}</div>
                  {found.status === 'collected' && (
                    <div className={s.answer}>Collected by {found.collected_by}{found.collector_phone && ` (${found.collector_phone})`} · {found.proof} · released by {found.released_by} · {lagosTime(found.collected_at)}</div>
                  )}
                  {found.status !== 'collected' && claiming !== found.id && (
                    <div className={s.row} style={{ marginTop: 12 }}><button className={s.btn} onClick={() => setClaiming(found.id)}>Record collection</button></div>
                  )}
                  {found.status !== 'collected' && claiming === found.id && (
                    <form className={s.inline} onSubmit={e => recordCollection(e, found)}>
                      <label className={s.lab}>Collector's name<input className={s.field} name="who" required minLength={2} maxLength={80} /></label>
                      <label className={s.lab}>Collector's phone number<input className={s.field} name="phone" type="tel" maxLength={40} /></label>
                      <label className={s.lab}>How did they prove it is theirs?<input className={s.field} name="proof" required minLength={2} maxLength={300} placeholder="Unlocked the phone, described the contents…" /></label>
                      <label className={s.lab}>Your name<input className={s.field} name="me" required minLength={2} maxLength={80} defaultValue={name} /></label>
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
            <img src={`${lostPhotoUrl(viewing.id)}${lostPhotoUrl(viewing.id).includes('?') ? '&' : '?'}v=${stamp}`} alt={`Photo of ${viewing.name}`} />
            <p>{viewing.description}</p>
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
