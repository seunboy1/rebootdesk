import { useEffect, useRef, useState } from 'react'
import Head from 'next/head'
import { adminList, adminCreate, adminUpdate, adminDelete, adminQuestions, adminAnswer, adminTeach, adminUndoTeach, adminUpdateAnswer, adminImport, adminRelease, fetchLost, lostPhotoUrl, handoverPhotoUrl } from '../lib/api'
import { lagosTime, shrinkPhoto } from '../lib/utils'
import { CONTACT_TAKEN } from '../lib/constants'
import Gate from '../components/Gate'
import s from '../styles/Admin.module.css'

const SECTIONS = [['questions', '❓', 'Questions'], ['lost', '🧳', 'Lost & Found'], ['knowledge', '📖', "Ezra's Knowledge"], ['links', '🔗', 'Links & QR Codes'], ['announcements', '📢', 'Announcements'], ['giving', '💝', 'Giving']]

// The three kinds of content a lead manages. Each has a table and one add/edit form.
const RESOURCES = {
  knowledge: {
    title: "Ezra's Knowledge", subtitle: "Everything Ezra answers from. Correct an entry here and Ezra's answers change at once.",
    one: 'entry', cols: s.cK, head: ['Question', 'Answer', 'Source', 'Actions'],
    empty: { question: '', answer: '', source: 'Admin', section: '' },
    fields: [['question', 'Question', 'textarea'], ['answer', 'Answer', 'textarea'], ['source', 'Source'], ['section', 'Section (optional)']],
    cells: r => [
      <div key="q"><span className={s.name}>{r.question}</span></div>,
      <div key="a" data-l="Answer"><span className={s.text}>{r.answer}</span></div>,
      <div key="s" data-l="Source"><span className={r.source === 'Online desk' ? `${s.status} ${s.sOk}` : s.cat}>{r.source}</span> <span className={s.desc}>{r.section}</span></div>,
    ],
  },
  links: {
    title: 'Links & QR Codes', subtitle: 'Manage the links team members show to attendees.',
    one: 'link', cols: s.cL, head: ['Name', 'Category', 'URL', 'QR', 'Status', 'Actions'],
    empty: { name: '', description: '', cat: '', url: '', active: true },
    fields: [['name', 'Name'], ['description', 'Short description'], ['cat', 'Category'], ['url', 'Web address'], ['active', 'Show to the team', 'check']],
    cells: r => [
      <div key="n"><span className={s.name}>{r.name}</span><span className={s.desc}>{r.description}</span></div>,
      <div key="c"><span className={s.cat}>{r.cat}</span></div>,
      <div key="u"><span className={s.url}>{r.url}</span></div>,
      <div key="q"><span className={s.auto}>Auto</span></div>,
      <div key="s"><span className={`${s.status} ${r.active ? s.sOk : s.sHidden}`}>{r.active ? 'Visible' : 'Hidden'}</span></div>,
    ],
  },
  announcements: {
    title: 'Announcements', subtitle: 'Updates every team member sees. New ones run in the moving bar for a day; important ones stay there. Ezra knows them too.',
    one: 'announcement', cols: s.cA, head: ['Title', 'Message', 'Status', 'Actions'],
    empty: { title: '', message: '', active: true, important: false },
    fields: [['title', 'Title'], ['message', 'Message', 'textarea'], ['important', 'Important: keep it in the moving bar on the team page', 'check'], ['active', 'Show to the team', 'check']],
    cells: r => [
      <div key="t"><span className={s.name}>{r.title}</span><span className={s.desc}>{lagosTime(r.created_at)}{r.important && ' · Important'}</span></div>,
      <div key="m" data-l="Message"><span className={s.text}>{r.message}</span></div>,
      <div key="s"><span className={`${s.status} ${r.active ? s.sOk : s.sHidden}`}>{r.active ? 'Visible' : 'Hidden'}</span></div>,
    ],
  },
  giving: {
    title: 'Giving', subtitle: 'Bank accounts on the Giving tab. Ezra gives out these details too, so a change here reaches Ezra at once.',
    one: 'account', cols: s.cA, head: ['Bank', 'Account', 'Status', 'Actions'],
    empty: { bank: '', account_name: '', account_number: '', note: '', active: true },
    fields: [['bank', 'Bank'], ['account_name', 'Account name'], ['account_number', 'Account number'], ['note', 'Note (optional)'], ['active', 'Show to the team', 'check']],
    cells: r => [
      <div key="b"><span className={s.name}>{r.bank}</span><span className={s.desc}>{r.note}</span></div>,
      <div key="a" data-l="Account"><span className={s.name}>{r.account_number}</span><span className={s.desc}>{r.account_name}</span></div>,
      <div key="s"><span className={`${s.status} ${r.active ? s.sOk : s.sHidden}`}>{r.active ? 'Visible' : 'Hidden'}</span></div>,
    ],
  },
}

// two soft notes made by the browser, so there is no sound file to load. Browsers allow it once the page has been clicked.
function chime() {
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)()
    ;[660, 880].forEach((freq, i) => {
      const at = ctx.currentTime + i * 0.18
      const osc = ctx.createOscillator()
      const gain = ctx.createGain()
      osc.frequency.value = freq
      gain.gain.setValueAtTime(0.0001, at)
      gain.gain.exponentialRampToValueAtTime(0.3, at + 0.02)
      gain.gain.exponentialRampToValueAtTime(0.0001, at + 0.5)
      osc.connect(gain).connect(ctx.destination)
      osc.start(at)
      osc.stop(at + 0.55)
    })
    setTimeout(() => ctx.close(), 1500)
  } catch {}
}

// what teaching did to Ezra's knowledge, shown under an answered question
function taughtNote(q) {
  if (q.taught_action === 'added') return 'Ezra learned this as a new entry.'
  if (q.taught_action === 'updated') return `Ezra's existing answer was updated. It said before: "${q.taught_before}"`
  if (q.taught_action === 'added_beside_faq') return `Ezra learned this as a new entry. The FAQ also answers "${q.taught_before}": check the two agree.`
  if (q.taught_action === 'undone') return "Undone: Ezra's knowledge is back as it was."
  return ''
}

function Dashboard({ signOut }) {
  const [section, setSection] = useState('questions')
  const [data, setData] = useState({ knowledge: [], links: [], announcements: [], giving: [] })
  const [questions, setQuestions] = useState([])
  const [lost, setLost] = useState([])
  const [lostFilter, setLostFilter] = useState('with us')
  const [filter, setFilter] = useState('open')
  const [search, setSearch] = useState('')
  const [modal, setModal] = useState(null) // { type: 'answer' | 'form' | 'delete', ... }
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [toast, setToast] = useState('')
  const [loadError, setLoadError] = useState(false)
  const [fresh, setFresh] = useState(new Set()) // questions that came in while this page was open; NEW until answered
  const [muted, setMuted] = useState(false)
  const known = useRef(null) // open questions already seen, so only a new one chimes
  const fileBox = useRef(null)

  useEffect(() => { setMuted(localStorage.getItem('rd_mute') === '1') }, [])

  // a failed load must never look like an empty list: a lead would think there are no open questions
  const loadQuestions = () => adminQuestions().then(q => {
    const open = q.filter(x => x.status === 'open').map(x => x.id)
    const arrived = known.current ? open.filter(id => !known.current.has(id)) : []
    if (arrived.length) {
      setFresh(f => new Set([...f, ...arrived]))
      if (localStorage.getItem('rd_mute') !== '1') chime()
    }
    known.current = new Set([...(known.current || []), ...open])
    setQuestions(q)
    setLoadError(false)
  }).catch(() => setLoadError(true))
  const loadLost = () => fetchLost().then(rows => { setLost(rows); setLoadError(false) }).catch(() => setLoadError(true))
  const load = resource => adminList(resource).then(rows => { setData(d => ({ ...d, [resource]: rows })); setLoadError(false) }).catch(() => setLoadError(true))

  useEffect(() => {
    loadQuestions()
    loadLost()
    Object.keys(RESOURCES).forEach(load)
  }, [])

  // new questions arrive by themselves whichever section is open, so the online desk hears them
  useEffect(() => {
    const timer = setInterval(loadQuestions, 15000)
    return () => clearInterval(timer)
  }, [])
  useEffect(() => {
    if (section === 'questions') return
    const timer = setInterval(() => section === 'lost' ? loadLost() : load(section), 30000)
    return () => clearInterval(timer)
  }, [section])

  function toggleSound() {
    localStorage.setItem('rd_mute', muted ? '0' : '1')
    if (muted) chime() // so the lead hears what it sounds like
    setMuted(!muted)
  }

  function say(text) {
    setToast(text)
    setTimeout(() => setToast(''), 2600)
  }
  function open(next) {
    setError('')
    setModal(next)
  }

  async function run(action, done) {
    setSaving(true)
    setError('')
    try {
      await action()
      setModal(null)
      say(typeof done === 'function' ? done() : done)
    } catch (err) {
      setError(err.message)
    }
    setSaving(false)
  }

  function saveAnswer(e) {
    e.preventDefault()
    const { question, answer, name, teach, editing } = modal
    if (editing) return run(async () => {
      localStorage.setItem('rd_name', name.trim())
      const { ezra_updated } = await adminUpdateAnswer(question.id, { answer, answered_by: name })
      loadQuestions()
      if (ezra_updated) load('knowledge')
    }, 'Answer updated. The team member sees the new answer under My questions.')
    let taught = false
    run(async () => {
      localStorage.setItem('rd_name', name.trim())
      try {
        taught = (await adminAnswer(question.id, { answer, answered_by: name, teach })).taught
      } finally {
        loadQuestions() // also when someone else answered first, so the list is right
      }
      if (teach) load('knowledge')
    }, () => !teach ? 'Saved. Not added to Ezra.'
      : taught ? 'Saved. Ezra now knows this answer.'
        : 'Answer saved. Ezra is still learning it; that finishes by itself.')
  }

  // for an answer Ezra has not managed to learn yet
  async function teachAgain(question) {
    try {
      await adminTeach(question.id)
      say('Ezra now knows this answer.')
      load('knowledge')
    } catch (err) {
      say(err.message)
    }
    loadQuestions()
  }

  async function undoTeach(question) {
    try {
      await adminUndoTeach(question.id)
      say("Undone. Ezra's knowledge is back as it was.")
      load('knowledge')
    } catch (err) {
      say(err.message)
    }
    loadQuestions()
  }

  // a file goes up as text; the backend reads it and lists what it would change
  function pickDocument(e) {
    const file = e.target.files[0]
    if (!file) return
    if (file.size > 10 * 1024 * 1024) return setError('This file is over 10 MB. Split it, or share it as a Google Doc link.')
    const reader = new FileReader()
    reader.onload = () => { setError(''); setModal(m => ({ ...m, url: '', file: { name: file.name, data: reader.result.split(',')[1] } })) }
    reader.readAsDataURL(file)
  }

  async function readDocument(e) {
    e.preventDefault()
    setSaving(true)
    setError('')
    try {
      const { changes } = await adminImport(modal.file ? { filename: modal.file.name, data: modal.file.data } : { url: modal.url })
      const source = modal.file ? modal.file.name.replace(/\.[^.]+$/, '').slice(0, 60) : 'Document'
      setModal(m => ({ ...m, changes, picked: changes.map(() => true), source }))
    } catch (err) {
      setError(err.name === 'TimeoutError' ? 'That took too long. Try a shorter document, or try again.' : err.message)
    }
    setSaving(false)
  }

  function applyImport() {
    const chosen = modal.changes.filter((c, i) => modal.picked[i])
    run(async () => {
      try {
        for (const c of chosen) {
          const entry = { question: c.question, answer: c.answer, section: c.section.slice(0, 100) }
          await (c.id ? adminUpdate('knowledge', c.id, { ...entry, source: c.source }) : adminCreate('knowledge', { ...entry, source: modal.source }))
        }
      } finally {
        load('knowledge') // also after a failure part-way, so the list shows what went in
      }
    }, `Ezra updated: ${chosen.length} ${chosen.length === 1 ? 'entry' : 'entries'}.`)
  }

  // a lead hands a found item to its owner; the photo of the handover is the proof if anyone disputes it later
  async function pickHandover(e) {
    const file = e.target.files[0]
    e.target.value = ''
    if (!file) return
    try {
      const photo = await shrinkPhoto(file)
      setError('')
      setModal(m => ({ ...m, photo }))
    } catch (err) {
      setError(err.message)
    }
  }

  function saveRelease(e) {
    e.preventDefault()
    const { item, who, phone, proof, photo, name } = modal
    if (!photo) return setError('Take a photo of the handover first.')
    run(async () => {
      localStorage.setItem('rd_name', name.trim())
      try {
        await adminRelease(item.id, { collected_by: who, collector_phone: phone, proof, released_by: name, handover_photo: photo })
      } finally {
        loadLost() // also when someone else released it first, so the list is right
      }
    }, `Released: ${item.name}.`)
  }

  function saveForm(e) {
    e.preventDefault()
    const { resource, row, values } = modal
    run(async () => {
      await (row ? adminUpdate(resource, row.id, values) : adminCreate(resource, values))
      await load(resource)
    }, 'Saved.')
  }

  function confirmDelete() {
    const { resource, row } = modal
    run(async () => {
      await adminDelete(resource, row.id)
      await load(resource)
    }, 'Deleted.')
  }

  const openCount = questions.filter(q => q.status === 'open').length
  const withUs = lost.filter(i => i.status !== 'collected').length
  const counts = { questions: openCount, lost: withUs, knowledge: data.knowledge.length, links: data.links.length, announcements: data.announcements.length, giving: data.giving.length }
  const shownQuestions = questions.filter(q => filter === 'all' || q.status === filter)
  const res = RESOURCES[section]
  const needle = search.toLowerCase()
  const shownLost = lost.filter(i => (lostFilter === 'all' || (lostFilter === 'collected') === (i.status === 'collected'))
    && `${i.name} ${i.description} ${i.collected_by}`.toLowerCase().includes(needle))
  const rows = res ? data[section].filter(r => section !== 'knowledge' || !needle || `${r.question} ${r.answer}`.toLowerCase().includes(needle)) : []

  return (
    <div className={s.dashPage}>
      <Head><title>{openCount ? `(${openCount}) Questions waiting · RebootDesk Admin` : 'RebootDesk Admin'}</title></Head>
      <aside className={s.side}>
        <div className={s.brand}>Reboot<span>Desk</span><small>Admin · leads and online desk</small></div>
        <nav className={s.nav}>
          {SECTIONS.map(([key, icon, label]) => (
            <button key={key} className={`${s.navItem} ${section === key ? s.on : ''}`} onClick={() => { setSection(key); window.scrollTo(0, 0) }}>
              <i>{icon}</i>{label}
              <span className={`${s.badge} ${key === 'questions' && openCount > 0 ? s.hot : ''}`}>{counts[key]}</span>
            </button>
          ))}
        </nav>
        <div className={s.sideFoot}>
          <button className={s.footLink} onClick={toggleSound} aria-pressed={!muted} title="A chime when a new question comes in"><i>{muted ? '🔕' : '🔔'}</i><span>{muted ? 'Sound off' : 'Sound on'}</span></button>
          <a className={s.footLink} href="/"><i>🏠</i><span>View Info Desk</span></a>
          <button className={`${s.footLink} ${s.logout}`} onClick={signOut}><i>🚪</i><span>Sign Out</span></button>
        </div>
      </aside>

      <div className={s.content}>
        {loadError && <p className={s.loadError} role="alert">We couldn't load the latest from RebootDesk. What you see may be out of date. Check your connection; this page tries again by itself.</p>}
        {section === 'questions' ? (
          <>
            <header className={s.contentHeader}><h1>Questions</h1><p>Questions team members logged at the desks. Answer one and Ezra knows it from then on.</p></header>
            <main className={s.main}>
              <div className={s.bar}>
                <div className={s.filters}>
                  {[['open', `Open · ${openCount}`], ['answered', `Answered · ${questions.length - openCount}`], ['all', 'All']].map(([key, label]) => (
                    <button key={key} className={filter === key ? s.on : ''} onClick={() => setFilter(key)}>{label}</button>
                  ))}
                </div>
              </div>
              <div className={s.table}>
                <div className={`${s.row} ${s.head} ${s.cQ}`}><span>Question</span><span>Logged by</span><span>Answered by</span><span>Attendee</span><span>Status</span><span>Action</span></div>
                {shownQuestions.length === 0 && !loadError && <div className={s.tableEmpty}>{filter === 'open' ? 'No open questions. New ones appear here by themselves.' : 'Nothing here yet.'}</div>}
                {shownQuestions.map(q => (
                  <div key={q.id} className={`${s.row} ${s.cQ}`}>
                    <div>
                      {fresh.has(q.id) && q.status === 'open' && <span className={s.newTag}>NEW</span>}
                      <span className={s.name}>{q.question}</span>
                      <span className={s.desc}>{lagosTime(q.created_at)}</span>
                      {q.status === 'answered' && <span className={s.answerText}>{q.answer}<span className={s.desc}>{lagosTime(q.answered_at)}</span></span>}
                      {q.teach_status === 'pending' && <span className={s.teachNote}>Ezra is still learning this answer. <button onClick={() => teachAgain(q)}>Try now</button></span>}
                      {q.teach_status === 'failed' && <span className={`${s.teachNote} ${s.teachFailed}`}>Ezra could not learn this answer. <button onClick={() => teachAgain(q)}>Try again</button></span>}
                      {taughtNote(q) && (
                        <span className={s.taughtNote}>{taughtNote(q)} {q.taught_action === 'undone' ? <button onClick={() => teachAgain(q)}>Redo</button> : <button onClick={() => undoTeach(q)}>Undo</button>}</span>
                      )}
                    </div>
                    <div data-l="Logged by"><span className={s.text}>{q.logged_by}</span><span className={s.desc}>{q.desk}</span></div>
                    <div data-l="Answered by"><span className={s.text}>{q.status === 'answered' ? q.answered_by : '—'}</span></div>
                    <div data-l="Attendee">
                      <span className={s.text}>{q.attendee_name}</span>
                      {q.follow_up === CONTACT_TAKEN
                        ? <span className={s.desc}>{q.contact_type === 'email' ? 'Email' : 'Phone'}: {q.attendee_contact}</span>
                        : <span className={`${s.status} ${s.sOpen}`}>{q.status === 'open' ? 'Waiting or will return' : 'Was on standby'}</span>}
                    </div>
                    <div><span className={`${s.status} ${q.status === 'open' ? s.sOpen : s.sOk}`}>{q.status === 'open' ? 'Open' : 'Answered'}</span></div>
                    <div className={s.acts}>
                      {q.status === 'open' && (
                        <button className={s.answerBtn} onClick={() => open({ type: 'answer', question: q, answer: '', name: localStorage.getItem('rd_name') || '', teach: true })}>Answer</button>
                      )}
                      {q.status === 'answered' && (
                        <button className={s.ghostBtn} onClick={() => open({ type: 'answer', question: q, answer: q.answer, name: localStorage.getItem('rd_name') || '', editing: true })}>Update</button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </main>
          </>
        ) : section === 'lost' ? (
          <>
            <header className={s.contentHeader}><h1>Lost & Found</h1><p>Items the desks have logged. When the owner comes, release the item here with a photo of the handover.</p></header>
            <main className={s.main}>
              <div className={s.bar}>
                <div className={s.filters}>
                  {[['with us', `With us · ${withUs}`], ['collected', `Collected · ${lost.length - withUs}`], ['all', 'All']].map(([key, label]) => (
                    <button key={key} className={lostFilter === key ? s.on : ''} onClick={() => setLostFilter(key)}>{label}</button>
                  ))}
                </div>
                <input className={s.field} style={{ maxWidth: 300 }} type="search" placeholder="Search: phone, wallet, black…" aria-label="Search items" value={search} onChange={e => setSearch(e.target.value)} />
              </div>
              <div className={s.table}>
                <div className={`${s.row} ${s.head} ${s.cF}`}><span>Item</span><span>Logged by</span><span>Collected by</span><span>Status</span><span>Action</span></div>
                {shownLost.length === 0 && !loadError && <div className={s.tableEmpty}>{lostFilter === 'with us' && !needle ? 'No items waiting for their owner.' : 'Nothing here.'}</div>}
                {shownLost.map(i => (
                  <div key={i.id} className={`${s.row} ${s.cF}`}>
                    <div className={s.itemCell}>
                      {i.has_photo && <button className={s.thumb} aria-label={`See the photo of ${i.name}`} onClick={() => open({ type: 'photo', title: i.name, src: lostPhotoUrl(i.id) })}><img src={lostPhotoUrl(i.id)} alt="" loading="lazy" /></button>}
                      <div><span className={s.name}>{i.name}</span><span className={s.desc}>{i.description}</span></div>
                    </div>
                    <div data-l="Logged by"><span className={s.text}>{i.received_by}</span><span className={s.desc}>{i.session} · {lagosTime(i.created_at)}</span></div>
                    <div data-l="Collected by">
                      {i.status === 'collected' ? (
                        <>
                          <span className={s.text}>{i.collected_by}{i.collector_phone && ` · ${i.collector_phone}`}</span>
                          <span className={s.desc}>{i.proof} · released by {i.released_by} · {lagosTime(i.collected_at)}</span>
                          {i.has_handover && <button className={`${s.textBtn} ${s.desc}`} onClick={() => open({ type: 'photo', title: `Handover: ${i.name}`, src: handoverPhotoUrl(i.id) })}>Handover photo</button>}
                        </>
                      ) : <span className={s.text}>—</span>}
                    </div>
                    <div><span className={`${s.status} ${i.status === 'collected' ? s.sOk : s.sOpen}`}>{i.status === 'collected' ? 'Collected' : 'With us'}</span></div>
                    <div className={s.acts}>
                      {i.status !== 'collected' && (
                        <button className={s.answerBtn} onClick={() => open({ type: 'release', item: i, who: '', phone: '', proof: '', photo: '', name: localStorage.getItem('rd_name') || '' })}>Release</button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </main>
          </>
        ) : (
          <>
            <header className={s.contentHeader}><h1>{res.title}</h1><p>{res.subtitle}</p></header>
            <main className={s.main}>
              <div className={s.bar}>
                {section === 'knowledge'
                  ? <input className={s.field} style={{ maxWidth: 340 }} type="search" placeholder="Search entries…" aria-label="Search entries" value={search} onChange={e => setSearch(e.target.value)} />
                  : <span />}
                <div className={s.barActs}>
                  {section === 'knowledge' && <button className={s.ghostBtn} onClick={() => open({ type: 'import', url: '', file: null, changes: null })}>Update from a document</button>}
                  <button className={s.addBtn} onClick={() => open({ type: 'form', resource: section, row: null, values: res.empty })}>+ Add {res.one}</button>
                </div>
              </div>
              <div className={s.table}>
                <div className={`${s.row} ${s.head} ${res.cols}`}>{res.head.map(h => <span key={h}>{h}</span>)}</div>
                {rows.length === 0 && !loadError && <div className={s.tableEmpty}>Nothing here yet.</div>}
                {rows.map(r => (
                  <div key={r.id} className={`${s.row} ${res.cols}`} style={r.active === false ? { opacity: .55 } : undefined}>
                    {res.cells(r)}
                    <div className={s.acts}>
                      <button className={s.edit} onClick={() => open({ type: 'form', resource: section, row: r, values: Object.fromEntries(Object.keys(res.empty).map(k => [k, r[k]])) })}>Edit</button>
                      <button className={s.del} onClick={() => open({ type: 'delete', resource: section, row: r })}>Delete</button>
                    </div>
                  </div>
                ))}
              </div>
            </main>
          </>
        )}
      </div>

      {modal?.type === 'answer' && (
        <div className={s.overlay}>
          <form className={s.modal} onSubmit={saveAnswer}>
            <h2>{modal.editing ? 'Update answer' : 'Answer question'}</h2>
            <div className={s.quote}><b>{modal.question.question}</b><small>{modal.question.logged_by} · {modal.question.desk} · {lagosTime(modal.question.created_at)}</small></div>
            <label className={s.lab}>Answer
              <textarea className={s.field} required maxLength={3000} autoFocus placeholder="Write the answer the way a team member should say it" value={modal.answer} onChange={e => setModal({ ...modal, answer: e.target.value })} /></label>
            <label className={s.lab}>Your name
              <input className={s.field} required minLength={2} maxLength={80} autoComplete="name" value={modal.name} onChange={e => setModal({ ...modal, name: e.target.value })} /></label>
            {modal.editing
              ? <p className={s.text}>The team member sees the new answer under My questions.{['added', 'added_beside_faq', 'updated'].includes(modal.question.taught_action) && ' Ezra gives the new answer from now on.'}</p>
              : <label className={s.check}><input type="checkbox" checked={modal.teach} onChange={e => setModal({ ...modal, teach: e.target.checked })} />
              <span><b>Teach Ezra this answer.</b> Ezra will give it to the next team member who asks. Untick for one-off or private answers.</span></label>}
            {error && <p className={s.formError} role="alert">{error}</p>}
            <div className={s.formActs}><button type="button" className={s.cancel} onClick={() => setModal(null)}>Cancel</button><button className={s.save} disabled={saving}>{saving ? 'Saving…' : modal.editing ? 'Update answer' : 'Save answer'}</button></div>
          </form>
        </div>
      )}

      {modal?.type === 'release' && (
        <div className={s.overlay}>
          <form className={s.modal} onSubmit={saveRelease}>
            <h2>Release item</h2>
            <div className={s.quote}><b>{modal.item.name}</b><small>{modal.item.description}</small></div>
            <label className={s.lab}>Name of the person collecting it
              <input className={s.field} required minLength={2} maxLength={80} autoFocus value={modal.who} onChange={e => setModal({ ...modal, who: e.target.value })} /></label>
            <label className={s.lab}>Their phone number
              <input className={s.field} type="tel" maxLength={40} placeholder="0803 123 4567" value={modal.phone} onChange={e => setModal({ ...modal, phone: e.target.value })} /></label>
            <label className={s.lab}>How did they prove it is theirs?
              <input className={s.field} required minLength={2} maxLength={300} placeholder="Unlocked the phone, described the contents…" value={modal.proof} onChange={e => setModal({ ...modal, proof: e.target.value })} /></label>
            <div className={s.lab}>Photo of the handover
              {modal.photo && <img className={s.handover} src={modal.photo} alt="The handover" />}
              <label className={`${s.ghostBtn} ${s.photoPick}`}>{modal.photo ? 'Retake photo' : 'Take photo'}<input type="file" accept="image/*" hidden onChange={pickHandover} /></label>
              <span className={s.desc}>The item in the owner's hands, as proof it went to them. Only leads can see it.</span>
            </div>
            <label className={s.lab}>Your name
              <input className={s.field} required minLength={2} maxLength={80} autoComplete="name" value={modal.name} onChange={e => setModal({ ...modal, name: e.target.value })} /></label>
            {error && <p className={s.formError} role="alert">{error}</p>}
            <div className={s.formActs}><button type="button" className={s.cancel} onClick={() => setModal(null)}>Cancel</button><button className={s.save} disabled={saving}>{saving ? 'Saving…' : 'Release item'}</button></div>
          </form>
        </div>
      )}

      {modal?.type === 'photo' && (
        <div className={s.overlay} onClick={() => setModal(null)}>
          <div className={s.modal} role="dialog" aria-label={modal.title}>
            <h2>{modal.title}</h2>
            <img className={s.bigPhoto} src={modal.src} alt={modal.title} />
            <div className={s.formActs}><button className={s.cancel} onClick={() => setModal(null)}>Close</button></div>
          </div>
        </div>
      )}

      {modal?.type === 'form' && (
        <div className={s.overlay}>
          <form className={s.modal} onSubmit={saveForm}>
            <h2>{modal.row ? 'Edit' : 'Add'} {RESOURCES[modal.resource].one}</h2>
            {RESOURCES[modal.resource].fields.map(([key, label, kind]) => {
              const set = value => setModal({ ...modal, values: { ...modal.values, [key]: value } })
              if (kind === 'check') return <label key={key} className={s.checkRow}><input type="checkbox" checked={modal.values[key]} onChange={e => set(e.target.checked)} />{label}</label>
              const optional = key === 'description' || key === 'section' || key === 'note'
              return (
                <label key={key} className={s.lab}>{label}
                  {kind === 'textarea'
                    ? <textarea className={s.field} required value={modal.values[key]} onChange={e => set(e.target.value)} />
                    : <input className={s.field} required={!optional} value={modal.values[key]} onChange={e => set(e.target.value)} />}
                </label>
              )
            })}
            {error && <p className={s.formError} role="alert">{error}</p>}
            <div className={s.formActs}><button type="button" className={s.cancel} onClick={() => setModal(null)}>Cancel</button><button className={s.save} disabled={saving}>{saving ? 'Saving…' : 'Save'}</button></div>
          </form>
        </div>
      )}

      {modal?.type === 'import' && (
        <div className={s.overlay}>
          <div className={`${s.modal} ${s.wide}`} role="dialog" aria-label="Update Ezra from a document">
            <h2>Update Ezra from a document</h2>
            {!modal.changes ? (
              <form className={s.stack} onSubmit={readDocument}>
                <p className={s.text}>Paste a link to a Google Doc, Google Sheet or web page, or choose a PDF or Word file. Ezra reads it and shows what is new or changed. Nothing changes until you apply it.</p>
                <label className={s.lab}>Link
                  <input className={s.field} type="url" placeholder="https://docs.google.com/document/d/…" value={modal.url} onChange={e => { if (fileBox.current) fileBox.current.value = ''; setModal({ ...modal, url: e.target.value, file: null }) }} /></label>
                <label className={s.lab}>Or a file (PDF, Word or text)
                  <input ref={fileBox} className={s.field} type="file" accept=".pdf,.docx,.txt,.csv,.md" onChange={pickDocument} /></label>
                {modal.file && <p className={s.desc}>Chosen: {modal.file.name} · <button type="button" className={s.textBtn} onClick={() => { fileBox.current.value = ''; setModal({ ...modal, file: null }) }}>Remove</button></p>}
                {error && <p className={s.formError} role="alert">{error}</p>}
                <div className={s.formActs}>
                  <button type="button" className={s.cancel} onClick={() => setModal(null)}>Cancel</button>
                  <button className={s.save} disabled={saving || (!modal.url && !modal.file)}>{saving ? 'Reading… this can take a minute' : 'Read it'}</button>
                </div>
              </form>
            ) : (
              <>
                {modal.changes.length === 0
                  ? <p className={s.text}>Nothing new: Ezra already knows everything in this document.</p>
                  : <>
                    <p className={s.text}>{modal.changes.filter(c => !c.id).length} new, {modal.changes.filter(c => c.id).length} changed. Untick anything that shouldn't go in.</p>
                    {modal.changes.some(c => !c.id) && (
                      <label className={s.lab}>Source name for the new entries
                        <input className={s.field} required maxLength={60} value={modal.source} onChange={e => setModal({ ...modal, source: e.target.value })} /></label>
                    )}
                    <div className={s.changes}>
                      {modal.changes.map((c, i) => (
                        <label key={i} className={s.change}>
                          <input type="checkbox" checked={modal.picked[i]} onChange={e => setModal({ ...modal, picked: modal.picked.map((p, n) => n === i ? e.target.checked : p) })} />
                          <div>
                            <span className={`${s.status} ${c.id ? s.sOpen : s.sOk}`}>{c.id ? 'Changed' : 'New'}</span>
                            <b>{c.question}</b>
                            {c.id && <del>{c.old_answer}</del>}
                            <span>{c.answer}</span>
                          </div>
                        </label>
                      ))}
                    </div>
                  </>}
                {error && <p className={s.formError} role="alert">{error}</p>}
                <div className={s.formActs}>
                  <button type="button" className={s.cancel} onClick={() => setModal(null)}>{modal.changes.length ? 'Cancel' : 'Close'}</button>
                  {modal.changes.length > 0 && (
                    <button className={s.save} disabled={saving || !modal.picked.some(Boolean) || (modal.changes.some((c, i) => !c.id && modal.picked[i]) && !modal.source.trim())} onClick={applyImport}>
                      {saving ? 'Applying…' : `Apply ${modal.picked.filter(Boolean).length}`}
                    </button>
                  )}
                </div>
              </>
            )}
          </div>
        </div>
      )}

      {modal?.type === 'delete' && (
        <div className={s.overlay}>
          <div className={s.modal} role="dialog" aria-label="Delete this?">
            <h2>Delete this?</h2>
            <div className={s.quote}><b>{modal.row.name || modal.row.title || modal.row.question}</b></div>
            <p className={s.text}>This can't be undone.{modal.resource !== 'knowledge' && ' To take it off the team page without deleting it, edit it and untick "Show to the team".'}</p>
            {error && <p className={s.formError} role="alert">{error}</p>}
            <div className={s.formActs}><button className={s.cancel} onClick={() => setModal(null)}>Cancel</button><button className={s.danger} disabled={saving} onClick={confirmDelete}>{saving ? 'Deleting…' : 'Delete'}</button></div>
          </div>
        </div>
      )}

      {toast && <div className={s.toast} role="status">{toast}</div>}
    </div>
  )
}

export default function Admin() {
  return <Gate role="admin">{({ signOut }) => <Dashboard signOut={signOut} />}</Gate>
}
