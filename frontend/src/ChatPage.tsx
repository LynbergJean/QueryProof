import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, ask, decide, getAppealStatus, getModels, getSession } from './api'
import { AnswerView, type Shown } from './Answer'
import { ApprovalCard } from './Approval'
import { Composer } from './Composer'
import { Logo } from './icons'
import { ModelMenu } from './ModelMenu'
import { Restricted } from './Restricted'
import { go } from './route'
import type { AppealStatus, Decision, ModelOption, QueryAnswer } from './types'

type Item =
  | { id: number; kind: 'question'; text: string }
  | { id: number; kind: 'answer'; answer: Shown }
  | { id: number; kind: 'approval'; answer: QueryAnswer; decided: boolean }
  | { id: number; kind: 'note'; text: string; error?: boolean }

const SUGGESTIONS = [
  'How many flights were cancelled in July 2025?',
  'Which airline had the worst average arrival delay?',
  'What were the five busiest airports by departures?',
  "How did Delta's fuel costs change over the year?",
]

const MODEL_KEY = 'queryproof-model'
const AUTO_KEY = 'queryproof-auto-run'

type WithoutId<T> = T extends unknown ? Omit<T, 'id'> : never
type NewItem = WithoutId<Item>

let nextId = 1
const item = (fields: NewItem): Item => ({ id: nextId++, ...fields }) as Item

type Props = {
  token: string
  chatId: string | null
  onStarted: (id: string) => void
  onChatsChanged: () => void
  onSignOut: () => void
}

export function ChatPage({ token, chatId, onStarted, onChatsChanged, onSignOut }: Props) {
  const [items, setItems] = useState<Item[]>([])
  const [busy, setBusy] = useState(false)
  const [loading, setLoading] = useState(chatId !== null)
  const [models, setModels] = useState<ModelOption[]>([])
  const [model, setModel] = useState(() => localStorage.getItem(MODEL_KEY) ?? 'auto')
  const [autoRun, setAutoRun] = useState(() => localStorage.getItem(AUTO_KEY) === 'true')
  const [restriction, setRestriction] = useState<AppealStatus | null>(null)
  const sessionId = useRef<string | null>(chatId)
  const bottom = useRef<HTMLDivElement>(null)

  const failed = useCallback(
    async (error: unknown) => {
      const problem = error as ApiError
      if (problem.status === 401) return onSignOut()
      if (problem.status === 403) {
        const status = await getAppealStatus(token).catch(() => null)
        if (status?.restriction) return setRestriction(status)
      }
      const text =
        problem.status === 429 && problem.retryAfter
          ? `You're asking too fast. Try again in ${problem.retryAfter} seconds.`
          : problem.message
      setItems((old) => [...old, item({ kind: 'note', text, error: true })])
    },
    [token, onSignOut],
  )

  useEffect(() => {
    getModels(token).then(setModels).catch(() => setModels([]))
    getAppealStatus(token)
      .then((status) => setRestriction(status.restriction ? status : null))
      .catch(() => null)
  }, [token])

  useEffect(() => {
    if (chatId === null || chatId !== sessionId.current || items.length > 0) return
    getSession(token, chatId)
      .then((session) => {
        const loaded: Item[] = []
        if (session.carried_from) {
          loaded.push(item({ kind: 'note', text: 'This chat carries on from an earlier one.' }))
        }
        for (const turn of session.turns) {
          loaded.push(item({ kind: 'question', text: turn.question }))
          loaded.push(item({ kind: 'answer', answer: turn }))
        }
        setItems(loaded)
      })
      .catch((error: ApiError) => {
        if (error.status === 404) go({ page: 'chat', id: null })
        else failed(error)
      })
      .finally(() => setLoading(false))
  }, [chatId, token, failed, items.length])

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [items, busy])

  function received(answer: QueryAnswer) {
    const fresh = answer.session_id && answer.session_id !== sessionId.current
    setItems((old) => {
      const next = [...old]
      if (answer.carried_over) {
        next.push(item({ kind: 'note', text: 'This chat was full, so it carries on in a new one.' }))
      }
      next.push(
        answer.status === 'needs_approval'
          ? item({ kind: 'approval', answer, decided: false })
          : item({ kind: 'answer', answer }),
      )
      return next
    })
    if (fresh && answer.session_id) {
      sessionId.current = answer.session_id
      onStarted(answer.session_id)
      go({ page: 'chat', id: answer.session_id })
    }
    onChatsChanged()
  }

  async function send(question: string) {
    setItems((old) => [...old, item({ kind: 'question', text: question })])
    setBusy(true)
    try {
      received(
        await ask(token, {
          question,
          model,
          auto_run: autoRun,
          session_id: sessionId.current,
        }),
      )
    } catch (error) {
      await failed(error)
    } finally {
      setBusy(false)
    }
  }

  async function decideFor(approval: Item & { kind: 'approval' }, decisions: Decision[]) {
    setItems((old) =>
      old.map((entry) => (entry.id === approval.id ? { ...approval, decided: true } : entry)),
    )
    setBusy(true)
    try {
      received(await decide(token, approval.answer.thread_id!, decisions))
    } catch (error) {
      await failed(error)
    } finally {
      setBusy(false)
    }
  }

  function pickModel(value: string) {
    setModel(value)
    localStorage.setItem(MODEL_KEY, value)
  }

  function toggleAuto() {
    setAutoRun(!autoRun)
    localStorage.setItem(AUTO_KEY, String(!autoRun))
  }

  const empty = items.length === 0 && !loading

  return (
    <div className="chat-page">
      <header className="chat-header">
        <ModelMenu models={models} value={model} onChange={pickModel} />
        <label className="auto-switch" title="Off: you check every query before it runs">
          <span>Auto-run queries</span>
          <button
            role="switch"
            aria-checked={autoRun}
            className={`switch ${autoRun ? 'on' : ''}`}
            onClick={toggleAuto}
          >
            <span />
          </button>
        </label>
      </header>

      <main className={`conversation ${empty ? 'empty' : ''}`}>
        {empty ? (
          <div className="welcome">
            <Logo size={44} />
            <h1>What do you want to know about US air travel?</h1>
            <p className="muted">
              Ask in plain words. {autoRun
                ? 'Queries run as soon as the AI writes them.'
                : 'You check each query before it runs.'}
            </p>
            <div className="suggestions">
              {SUGGESTIONS.map((suggestion) => (
                <button key={suggestion} disabled={busy || !!restriction}
                  onClick={() => send(suggestion)}>
                  {suggestion}
                </button>
              ))}
            </div>
          </div>
        ) : (
          <div className="messages">
            {loading && <p className="muted center">Loading the chat…</p>}
            {items.map((entry, index) => {
              const mark = items[index - 1]?.kind === 'question' || index === 0
              if (entry.kind === 'question') {
                return (
                  <div key={entry.id} className="question">
                    <p>{entry.text}</p>
                  </div>
                )
              }
              if (entry.kind === 'answer') {
                return <AnswerView key={entry.id} answer={entry.answer} mark={mark} />
              }
              if (entry.kind === 'approval') {
                return (
                  <div key={entry.id} className="assistant">
                    <span className={`assistant-mark ${mark ? '' : 'hidden'}`}>
                      <Logo size={22} />
                    </span>
                    <div className="assistant-body">
                      <ApprovalCard
                        pending={entry.answer.pending}
                        busy={busy || entry.decided}
                        onDecide={(decisions) => decideFor(entry, decisions)}
                      />
                    </div>
                  </div>
                )
              }
              return (
                <p key={entry.id} className={`chat-note ${entry.error ? 'error' : ''}`}>
                  {entry.text}
                </p>
              )
            })}
            {busy && (
              <div className="assistant thinking" aria-live="polite">
                <span className="assistant-mark">
                  <Logo size={22} />
                </span>
                <span className="dots" aria-label="Thinking">
                  <i />
                  <i />
                  <i />
                </span>
              </div>
            )}
            <div ref={bottom} />
          </div>
        )}
      </main>

      <footer className="composer-area">
        {restriction ? (
          <Restricted token={token} status={restriction} onChanged={setRestriction} />
        ) : (
          <Composer busy={busy} onSend={send} />
        )}
        <p className="disclaimer">
          Answers come from SQL the AI writes. Check the SQL when it matters.
        </p>
      </footer>
    </div>
  )
}
