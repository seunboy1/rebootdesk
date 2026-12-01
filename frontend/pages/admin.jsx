import { useEffect, useState } from 'react'
import Head from 'next/head'
import { adminList, adminCreate, adminUpdate, adminDelete, adminQuestions, adminAnswer, adminTeach } from '../lib/api'
import { lagosTime } from '../lib/utils'
import { CONTACT_TAKEN } from '../lib/constants'
import Gate from '../components/Gate'
import s from '../styles/Admin.module.css'

const SECTIONS = [['questions', '❓', 'Questions'], ['knowledge', '📖', "Ezra's Knowledge"], ['links', '🔗', 'Links & QR Codes'], ['announcements', '📢', 'Announcements'], ['giving', '💝', 'Giving']]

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
    title: 'Giving', subtitle: 'Bank accounts on the Giving tab. Ezra gives out these details too, so a change here reaches Ezra at once. Online giving links are managed under Links (category Giving).',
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

function Dashboard({ signOut }) {
  const [section, setSection] = useState('questions')
  const [data, setData] = useState({ knowledge: [], links: [], announcements: [], giving: [] })
  const [questions, setQuestions] = useState([])
  const [filter, setFilter] = useState('open')
  const [search, setSearch] = useState('')
  const [modal, setModal] = useState(null) // { type: 'answer' | 'form' | 'delete', ... }
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [toast, setToast] = useState('')
  const [loadError, setLoadError] = useState(false)

  // a failed load must never look like an empty list: a lead would think there are no open questions
  const loadQuestions = () => adminQuestions().then(q => { setQuestions(q); setLoadError(false) }).catch(() => setLoadError(true))
  const load = resource => adminList(resource).then(rows => { setData(d => ({ ...d, [resource]: rows })); setLoadError(false) }).catch(() => setLoadError(true))

  useEffect(() => {
    loadQuestions()
    Object.keys(RESOURCES).forEach(load)
  }, [])

  // new questions show up without a refresh while a lead is watching the list
  useEffect(() => {
    const timer = setInterval(section === 'questions' ? loadQuestions : () => load(section), 30000)
    return () => clearInterval(timer)
  }, [section])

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
    const { question, answer, name, teach } = modal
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
  const counts = { questions: openCount, knowledge: data.knowledge.length, links: data.links.length, announcements: data.announcements.length, giving: data.giving.length }
  const shownQuestions = questions.filter(q => filter === 'all' || q.status === filter)
  const res = RESOURCES[section]
  const needle = search.toLowerCase()
  const rows = res ? data[section].filter(r => section !== 'knowledge' || !needle || `${r.question} ${r.answer}`.toLowerCase().includes(needle)) : []

  return (
    <div className={s.dashPage}>
      <Head><title>RebootDesk Admin</title></Head>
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
                <div className={`${s.row} ${s.head} ${s.cQ}`}><span>Question</span><span>Logged by</span><span>Attendee</span><span>Status</span><span>Action</span></div>
                {shownQuestions.length === 0 && !loadError && <div className={s.tableEmpty}>{filter === 'open' ? 'No open questions. New ones appear here by themselves.' : 'Nothing here yet.'}</div>}
                {shownQuestions.map(q => (
                  <div key={q.id} className={`${s.row} ${s.cQ}`}>
                    <div>
                      <span className={s.name}>{q.question}</span>
                      <span className={s.desc}>{lagosTime(q.created_at)}</span>
                      {q.status === 'answered' && <span className={s.answerText}>{q.answer}<span className={s.desc}>{q.answered_by} · {lagosTime(q.answered_at)}</span></span>}
                      {q.teach_status === 'pending' && <span className={s.teachNote}>Ezra is still learning this answer. <button onClick={() => teachAgain(q)}>Try now</button></span>}
                      {q.teach_status === 'failed' && <span className={`${s.teachNote} ${s.teachFailed}`}>Ezra could not learn this answer. <button onClick={() => teachAgain(q)}>Try again</button></span>}
                    </div>
                    <div data-l="Logged by"><span className={s.text}>{q.logged_by} · {q.desk}</span></div>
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
                <button className={s.addBtn} onClick={() => open({ type: 'form', resource: section, row: null, values: res.empty })}>+ Add {res.one}</button>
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
            <h2>Answer question</h2>
            <div className={s.quote}><b>{modal.question.question}</b><small>{modal.question.logged_by} · {modal.question.desk} · {lagosTime(modal.question.created_at)}</small></div>
            <label className={s.lab}>Answer
              <textarea className={s.field} required maxLength={3000} autoFocus placeholder="Write the answer the way a team member should say it" value={modal.answer} onChange={e => setModal({ ...modal, answer: e.target.value })} /></label>
            <label className={s.lab}>Your name
              <input className={s.field} required minLength={2} maxLength={80} autoComplete="name" value={modal.name} onChange={e => setModal({ ...modal, name: e.target.value })} /></label>
            <label className={s.check}><input type="checkbox" checked={modal.teach} onChange={e => setModal({ ...modal, teach: e.target.checked })} />
              <span><b>Teach Ezra this answer.</b> Ezra will give it to the next team member who asks. Untick for one-off or private answers.</span></label>
            {error && <p className={s.formError} role="alert">{error}</p>}
            <div className={s.formActs}><button type="button" className={s.cancel} onClick={() => setModal(null)}>Cancel</button><button className={s.save} disabled={saving}>{saving ? 'Saving…' : 'Save answer'}</button></div>
          </form>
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
