import { useState } from 'react'
import { CodeEditor } from './CodeEditor'
import { Sql } from './Sql'
import type { Decision } from './types'

type Props = {
  pending: string[]
  busy: boolean
  onDecide: (decisions: Decision[]) => void
  done?: Decision[]
}

export function ApprovalCard({ pending, busy, onDecide, done }: Props) {
  const [decided, setDecided] = useState<(Decision | null)[]>(() => done ?? pending.map(() => null))

  function choose(index: number, decision: Decision) {
    const next = decided.map((old, at) => (at === index ? decision : old))
    setDecided(next)
    if (next.every(Boolean)) onDecide(next as Decision[])
  }

  return (
    <div className="approval">
      <div className="approval-head">
        <span className="approval-badge" aria-hidden="true">SQL</span>
        <div>
          <p className="approval-title">
            {pending.length === 1 ? 'Check this query before it runs' : `Check these ${pending.length} queries before they run`}
          </p>
          <p className="approval-help">Run it, edit it, or ask the AI to change it.</p>
        </div>
      </div>
      {pending.map((sql, index) => (
        <QueryToApprove
          key={index}
          sql={sql}
          busy={busy}
          decision={decided[index]}
          onChoose={(decision) => choose(index, decision)}
        />
      ))}
    </div>
  )
}

function QueryToApprove({
  sql,
  busy,
  decision,
  onChoose,
}: {
  sql: string
  busy: boolean
  decision: Decision | null
  onChoose: (decision: Decision) => void
}) {
  const [text, setText] = useState(sql)
  const [asking, setAsking] = useState(false)
  const [note, setNote] = useState('')
  const edited = text.trim() !== sql.trim()
  const locked = busy || decision !== null

  if (decision) {
    const said = {
      run: 'Approved',
      edit: 'Ran your version',
      revise: 'Sent back to the AI',
    }[decision.action]
    return (
      <div className="approve-query done">
        <span className="approve-state">{said}</span>
        <pre>
          <Sql code={decision.action === 'edit' ? decision.sql : sql} />
        </pre>
        {decision.action === 'revise' && decision.note && (
          <p className="approve-note">“{decision.note}”</p>
        )}
      </div>
    )
  }

  return (
    <div className="approve-query">
      <CodeEditor value={text} disabled={locked} onChange={setText} label="SQL to run" />
      {asking ? (
        <form
          className="approve-ask"
          onSubmit={(event) => {
            event.preventDefault()
            if (note.trim()) onChoose({ action: 'revise', note: note.trim() })
          }}
        >
          <input
            autoFocus
            maxLength={500}
            placeholder="What should the AI change? For example: only count cancelled flights"
            value={note}
            onChange={(event) => setNote(event.target.value)}
          />
          <button type="submit" className="primary" disabled={locked || !note.trim()}>
            Send
          </button>
          <button type="button" className="secondary" onClick={() => setAsking(false)}>
            Cancel
          </button>
        </form>
      ) : (
        <div className="approve-actions">
          <button
            className="primary"
            disabled={locked || !text.trim()}
            onClick={() => onChoose(edited ? { action: 'edit', sql: text.trim() } : { action: 'run' })}
          >
            {edited ? 'Run my version' : 'Run it'}
          </button>
          {edited && (
            <button className="secondary" disabled={locked} onClick={() => setText(sql)}>
              Undo my changes
            </button>
          )}
          <button className="secondary" disabled={locked} onClick={() => setAsking(true)}>
            Ask the AI to change it
          </button>
        </div>
      )}
    </div>
  )
}
