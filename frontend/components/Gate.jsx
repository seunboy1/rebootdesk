import { useEffect, useState } from 'react'
import { fetchConfig, login } from '../lib/api'
import s from '../styles/Directory.module.css'

// Shows its page only to someone allowed to see it. role is 'team' or 'admin'; an admin sign-in also opens the team page.
export default function Gate({ role, children }) {
  const [state, setState] = useState('loading') // loading | open | in | ask | wrongRole | down
  const [passcode, setPasscode] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [showing, setShowing] = useState(false)

  function check() {
    const token = localStorage.getItem('rd_token')
    const have = localStorage.getItem('rd_role')
    if (token && (have === 'admin' || role === 'team')) return setState('in')
    if (token && role === 'admin') return setState('wrongRole')
    if (role === 'admin') return setState('ask')
    setState('loading')
    // the team page only asks for a passcode once the unit has set one
    // with no signal, an open team page stays open, from the last answer kept on the phone
    fetchConfig().then(c => {
      localStorage.setItem('rd_open', c.team_passcode_required ? '0' : '1')
      setState(c.team_passcode_required ? 'ask' : 'open')
    }).catch(() => setState(localStorage.getItem('rd_open') === '1' ? 'open' : 'down'))
  }
  useEffect(check, [])

  function signOut() {
    localStorage.removeItem('rd_token')
    localStorage.removeItem('rd_role')
    window.location.reload()
  }

  async function submit(e) {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      const r = await login(passcode)
      localStorage.setItem('rd_token', r.token)
      localStorage.setItem('rd_role', r.role)
      setPasscode('')
      check()
    } catch (err) {
      setError(err.message)
    }
    setBusy(false)
  }

  if (state === 'in' || state === 'open') return children({ signOut: state === 'in' ? signOut : undefined })

  return (
    <div className={s.gate}>
      <form className={s.gateCard} onSubmit={submit}>
        <span className={s.logo}><svg viewBox="0 0 88 40"><path pathLength="260" d="M8 20C8 6 24 6 32 20S48 34 56 20S80 6 80 20C80 34 64 34 56 20S40 6 32 20S8 34 8 20Z" /></svg></span>
        <h1>{role === 'admin' ? 'RebootDesk Admin' : 'Reboot Info Desk'}</h1>
        {state === 'loading' && <p>Loading…</p>}
        {state === 'down' && <><p>We couldn't reach RebootDesk. Check your connection and try again.</p><button type="button" className={`${s.btn} ${s.btnRed}`} onClick={check}>Try again</button></>}
        {state === 'wrongRole' && <><p>This page is for leads. You are signed in as a team member.</p><button type="button" className={`${s.btn} ${s.btnRed}`} onClick={signOut}>Sign in as a lead</button><a className={s.btn} href="/">Back to the Info Desk</a></>}
        {state === 'ask' && (
          <>
            <p>{role === 'admin' ? 'For leads and the online desk.' : 'For Reboot Camp info desk team members.'}</p>
            <div className={s.passBox}>
              <input className={s.field} type={showing ? 'text' : 'password'} autoComplete="current-password" autoCapitalize="none" autoCorrect="off" spellCheck={false} aria-label="Passcode" placeholder="Passcode" value={passcode} onChange={e => setPasscode(e.target.value)} required autoFocus />
              <button type="button" className={s.passShow} onClick={() => setShowing(!showing)} aria-pressed={showing}>{showing ? 'Hide' : 'Show'}</button>
            </div>
            {error && <p className={s.error} role="alert">{error}</p>}
            <button className={`${s.btn} ${s.btnRed}`} disabled={busy}>{busy ? 'Checking…' : 'Enter'}</button>
          </>
        )}
      </form>
    </div>
  )
}
