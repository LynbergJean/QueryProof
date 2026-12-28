import { useState } from 'react'
import type { Decision } from './types'

type Props = {
  pending: string[]
  busy: boolean
  onDecide: (decisions: Decision[]) => void
}

export function ApprovalCard({ pending, busy, onDecide }: Props) {
  const [decided, setDecided] = useState<(Decision | null)[]>(() => pending.map(() => null))

  function choose(index: number, decision: Decision) {
    const next = decided.map((old, at) => (at === index ? decision : old))
    setDecided(next)
    if (next.every(Boolean)) onDecide(next as Decision[])
  }

  return (
    <div className="approval">
      <p className="approval-title">
        {pending.length === 1
          ? 'The AI wants to run this query. Check it first.'
          : `The AI wants to run ${pending.length} queries. Check each one.`}
      </p>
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
        <code>{decision.action === 'edit' ? decision.sql : sql}</code>
        {decision.action === 'revise' && <p className="approve-note">“{decision.note}”</p>}
      </div>
    )
  }

  return (
    <div className="approve-query">
      <textarea
        className="sql-editor"
        spellCheck={false}
        value={text}
        disabled={locked}
        rows={Math.min(12, Math.max(3, text.split('\n').length + 1))}
        onChange={(event) => setText(event.target.value)}
        aria-label="SQL to run"
      />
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
