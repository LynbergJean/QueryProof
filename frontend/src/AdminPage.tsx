import { useCallback, useEffect, useState } from 'react'
import {
  ApiError,
  decideAppeal,
  getMapFeedback,
  getOpenAppeals,
  getQueryIssues,
  reviewQueryIssue,
} from './api'
import { ThemeSwitch } from './ThemeSwitch'
import type { Appeal, MapFeedback, QueryIssue } from './types'

type Tab = 'appeals' | 'queries' | 'feedback'

const TABS: [Tab, string][] = [
  ['appeals', 'Appeals'],
  ['queries', 'Failed and changed queries'],
  ['feedback', 'Map feedback'],
]

const PROBLEMS = { permission: 'No access', not_allowed: 'Not allowed', bad_query: 'Query error' }
const KINDS = { failed: 'Failed', edited: 'Edited by the user', revised: 'Sent back with a note' }

function when(at: string) {
  return new Date(at).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
}

export function AdminPage({ token, onSignOut }: { token: string; onSignOut: () => void }) {
  const [tab, setTab] = useState<Tab>('appeals')
  const [appeals, setAppeals] = useState<Appeal[]>([])
  const [issues, setIssues] = useState<QueryIssue[]>([])
  const [feedback, setFeedback] = useState<MapFeedback[]>([])
  const [problem, setProblem] = useState('')

  const load = useCallback(() => {
    const failed = (error: ApiError) =>
      error.status === 401 ? onSignOut() : setProblem(error.message)
    getOpenAppeals(token).then(setAppeals).catch(failed)
    getQueryIssues(token).then(setIssues).catch(failed)
    getMapFeedback(token).then(setFeedback).catch(failed)
  }, [token, onSignOut])

  useEffect(load, [load])

  const counts = { appeals: appeals.length, queries: issues.length, feedback: feedback.length }

  return (
    <div className="admin-page">
      <header className="admin-header">
        <div className="admin-title">
          <h1>Admin</h1>
          <ThemeSwitch />
        </div>
        <nav className="tabs" role="tablist">
          {TABS.map(([id, label]) => (
            <button
              key={id}
              role="tab"
              aria-selected={tab === id}
              className={tab === id ? 'active' : ''}
              onClick={() => setTab(id)}
            >
              {label}
              {counts[id] > 0 && <span className="count-pill">{counts[id]}</span>}
            </button>
          ))}
        </nav>
      </header>
      <main className="admin-body">
        {problem && <p className="error">{problem}</p>}
        {tab === 'appeals' && (
          <List empty="No appeals are waiting.">
            {appeals.map((appeal) => (
              <AppealCard key={appeal.id} token={token} appeal={appeal} onDone={load} />
            ))}
          </List>
        )}
        {tab === 'queries' && (
          <List empty="No queries are waiting for review.">
            {issues.map((issue) => (
              <IssueCard key={issue.id} token={token} issue={issue} onDone={load} />
            ))}
          </List>
        )}
        {tab === 'feedback' && (
          <List empty="No feedback on the map.">
            {feedback.map((item) => (
              <article key={item.id} className="admin-card">
                <p className="admin-meta">
                  {item.table}
                  {item.column && `.${item.column}`} · {when(item.at)}
                </p>
                <p>{item.message}</p>
              </article>
            ))}
          </List>
        )}
      </main>
    </div>
  )
}

function List({ empty, children }: { empty: string; children: React.ReactNode[] }) {
  return children.length ? (
    <div className="admin-list">{children}</div>
  ) : (
    <p className="admin-empty">{empty}</p>
  )
}

function AppealCard({ token, appeal, onDone }: { token: string; appeal: Appeal; onDone: () => void }) {
  const [reply, setReply] = useState('')
  const [problem, setProblem] = useState('')

  async function decide(accept: boolean) {
    setProblem('')
    try {
      await decideAppeal(token, appeal.id, accept, reply.trim())
      onDone()
    } catch (error) {
      setProblem((error as Error).message)
    }
  }

  return (
    <article className="admin-card">
      <p className="admin-meta">
        <span className={`badge badge-${appeal.kind === 'ban' ? 'bad_query' : 'permission'}`}>
          {appeal.kind === 'ban' ? 'Banned' : 'Paused'}
        </span>
        user {appeal.user_id} · {when(appeal.at)}
      </p>
      <p className="muted">Reason: {appeal.reason}</p>
      <blockquote>{appeal.message}</blockquote>
      <textarea
        maxLength={500}
        placeholder="Your reply, which the user will see"
        value={reply}
        onChange={(event) => setReply(event.target.value)}
      />
      <div className="admin-actions">
        <button className="primary" disabled={!reply.trim()} onClick={() => decide(true)}>
          Accept and lift
        </button>
        <button className="secondary" disabled={!reply.trim()} onClick={() => decide(false)}>
          Reject
        </button>
      </div>
      {problem && <p className="error">{problem}</p>}
    </article>
  )
}

function IssueCard({ token, issue, onDone }: { token: string; issue: QueryIssue; onDone: () => void }) {
  const [note, setNote] = useState('')
  const [problem, setProblem] = useState('')

  async function review(use: 'eval' | 'example' | 'ignore') {
    setProblem('')
    try {
      await reviewQueryIssue(token, issue.id, use, note.trim())
      onDone()
    } catch (error) {
      setProblem((error as Error).message)
    }
  }

  return (
    <article className="admin-card">
      <p className="admin-meta">
        <span className="badge badge-neutral">{KINDS[issue.kind]}</span>
        {issue.problem && (
          <span className={`badge badge-${issue.problem}`}>{PROBLEMS[issue.problem]}</span>
        )}
        {issue.by === 'ai' ? `the AI (${issue.model ?? 'unknown model'})` : 'the user'} ·{' '}
        {when(issue.at)}
      </p>
      <p className="admin-question">{issue.question}</p>
      {issue.proposed && (
        <>
          <p className="admin-label">The AI wrote</p>
          <pre>{issue.proposed}</pre>
        </>
      )}
      <p className="admin-label">
        {issue.proposed ? 'The user ran' : issue.by === 'ai' || issue.kind === 'revised' ? 'The AI wrote' : 'The user ran'}
      </p>
      <pre>{issue.sql}</pre>
      {issue.error && <p className="error">{issue.error}</p>}
      {issue.note && <blockquote>{issue.note}</blockquote>}
      <input
        maxLength={500}
        placeholder="A note for later (optional)"
        value={note}
        onChange={(event) => setNote(event.target.value)}
      />
      <div className="admin-actions">
        <button className="primary" onClick={() => review('eval')}>
          Keep as an eval
        </button>
        <button className="secondary" onClick={() => review('example')}>
          Use as an example
        </button>
        <button className="secondary" onClick={() => review('ignore')}>
          Ignore
        </button>
      </div>
      {problem && <p className="error">{problem}</p>}
    </article>
  )
}
