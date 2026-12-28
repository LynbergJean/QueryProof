import { useState } from 'react'
import { getAppealStatus, sendAppeal } from './api'
import type { AppealStatus } from './types'

type Props = {
  token: string
  status: AppealStatus
  onChanged: (status: AppealStatus | null) => void
}

export function Restricted({ token, status, onChanged }: Props) {
  const [writing, setWriting] = useState(false)
  const [message, setMessage] = useState('')
  const [problem, setProblem] = useState('')
  const restriction = status.restriction!
  const latest = status.appeals[0]
  const appealedThis = status.appeals.some((appeal) => appeal.status === 'open')

  async function submit(event: React.FormEvent) {
    event.preventDefault()
    setProblem('')
    try {
      await sendAppeal(token, message.trim())
      const fresh = await getAppealStatus(token)
      onChanged(fresh.restriction ? fresh : null)
      setWriting(false)
    } catch (error) {
      setProblem((error as Error).message)
    }
  }

  const until = restriction.until ? new Date(restriction.until).toLocaleTimeString() : null

  return (
    <div className="restricted" role="alert">
      <p>
        <strong>{restriction.kind === 'ban' ? 'Your account is banned.' : 'Your account is paused.'}</strong>{' '}
        {restriction.reason}
        {until && ` You can ask again after ${until}.`}
      </p>
      {appealedThis ? (
        <p className="muted">You appealed. An admin will reply here.</p>
      ) : latest?.reply ? (
        <p className="muted">
          An admin {latest.status === 'accepted' ? 'accepted' : 'rejected'} your appeal: “{latest.reply}”
        </p>
      ) : null}
      {!appealedThis && !writing && (
        <button className="secondary" onClick={() => setWriting(true)}>
          Appeal
        </button>
      )}
      {writing && (
        <form onSubmit={submit} className="appeal-form">
          <textarea
            autoFocus
            maxLength={1000}
            placeholder="Why do you think this was a mistake?"
            value={message}
            onChange={(event) => setMessage(event.target.value)}
          />
          <div className="appeal-actions">
            <button type="submit" className="primary" disabled={!message.trim()}>
              Send appeal
            </button>
            <button type="button" className="secondary" onClick={() => setWriting(false)}>
              Cancel
            </button>
          </div>
          {problem && <p className="error">{problem}</p>}
        </form>
      )}
    </div>
  )
}
