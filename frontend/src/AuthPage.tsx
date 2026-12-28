import { useState } from 'react'
import { ApiError, register, signIn } from './api'
import { Logo } from './icons'

const BOARD: [string, string][] = [
  ['BUSIEST AIRPORT ORD', '327,028'],
  ['LAX TO JFK FLIGHTS', '10,265'],
  ['CANCELLED IN 2025', '1.5%'],
  ['JFK TAXI-OUT MIN', '28.8'],
  ['JFK TO LAX AIR MIN', '328.2'],
  ['LONGEST RUNWAY FT', '16,000'],
]

type Mode = 'sign-in' | 'sign-up'

export function AuthPage({ onSignedIn }: { onSignedIn: (token: string) => void }) {
  const [mode, setMode] = useState<Mode>('sign-in')
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const signingUp = mode === 'sign-up'

  function switchTo(next: Mode) {
    setMode(next)
    setError('')
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      if (signingUp) await register(name.trim(), email.trim(), password)
      onSignedIn(await signIn(email.trim(), password))
    } catch (problem) {
      const status = (problem as ApiError).status
      setError(
        status === 401
          ? 'That email and password don\u2019t match an account.'
          : status === 409
            ? 'An account with this email already exists. Sign in instead.'
            : (problem as Error).message,
      )
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="auth">
      <section className="board-side" aria-label="QueryProof">
        <div className="board-brand">
          <Logo size={30} /> QueryProof
        </div>
        <div className="board" role="img" aria-label="Example answers from QueryProof">
          <div className="board-head">
            <span>QUESTION</span>
            <span style={{ textAlign: 'right' }}>ANSWER</span>
            <span style={{ textAlign: 'right' }}>SQL</span>
          </div>
          {BOARD.map(([label, figure], row) => (
            <div className="board-row" key={label}>
              <span className="flaps">
                {[...label].map((letter, at) => (
                  <span
                    className="flap"
                    key={at}
                    style={{ '--i': row * 4 + at } as React.CSSProperties}
                  >
                    {letter === ' ' ? '\u00a0' : letter}
                  </span>
                ))}
              </span>
              <span className="board-figure">{figure}</span>
              <span className="board-status">CHECKED</span>
            </div>
          ))}
        </div>
        <div className="board-caption">
          <h1>Ask about US air travel. Check every query.</h1>
          <p>
            QueryProof writes Oracle SQL over 7 million 2025 flights, shows you the query
            before it runs, and answers in plain words. The board shows real answers from its
            test run.
          </p>
        </div>
      </section>

      <section className="form-side">
        <form className="auth-form" onSubmit={submit}>
          <div className="auth-tabs" role="tablist">
            <button
              type="button"
              role="tab"
              aria-selected={!signingUp}
              onClick={() => switchTo('sign-in')}
            >
              Sign in
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={signingUp}
              onClick={() => switchTo('sign-up')}
            >
              Create account
            </button>
          </div>
          <h2>{signingUp ? 'Create your account' : 'Welcome back'}</h2>
          <p className="muted">
            {signingUp
              ? 'An admin gives you access to tables once you\u2019re in.'
              : 'Sign in to pick up your chats.'}
          </p>
          {signingUp && (
            <label className="field" htmlFor="name">
              Name
              <input
                id="name"
                autoComplete="name"
                required
                maxLength={100}
                value={name}
                onChange={(event) => setName(event.target.value)}
              />
            </label>
          )}
          <label className="field" htmlFor="email">
            Email
            <input
              id="email"
              type="email"
              autoComplete="email"
              required
              value={email}
              onChange={(event) => setEmail(event.target.value)}
            />
          </label>
          <label className="field" htmlFor="password">
            <span className="field-label">
              Password {signingUp && <small>At least 8 characters</small>}
            </span>
            <input
              id="password"
              type="password"
              autoComplete={signingUp ? 'new-password' : 'current-password'}
              required
              minLength={signingUp ? 8 : undefined}
              maxLength={128}
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
          </label>
          {error && (
            <p className="form-error" role="alert">
              {error}
            </p>
          )}
          <button type="submit" className="primary" disabled={busy}>
            {busy ? (signingUp ? 'Creating your account…' : 'Signing in…') : signingUp ? 'Create account' : 'Sign in'}
          </button>
          <p className="auth-switch">
            {signingUp ? 'Already have an account? ' : 'New to QueryProof? '}
            <button
              type="button"
              className="link"
              onClick={() => switchTo(signingUp ? 'sign-in' : 'sign-up')}
            >
              {signingUp ? 'Sign in' : 'Create an account'}
            </button>
          </p>
        </form>
      </section>
    </main>
  )
}
