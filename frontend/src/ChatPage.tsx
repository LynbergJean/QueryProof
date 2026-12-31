import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, ask, decide, getAppealStatus, getModels, getSession } from './api'
import { AnswerView, type Shown } from './Answer'
import { ApprovalCard } from './Approval'
import { Composer } from './Composer'
import { ArrowDownIcon, Logo } from './icons'
import { ModelMenu } from './ModelMenu'
import { Restricted } from './Restricted'
import { go } from './route'
import { ThemeSwitch } from './ThemeSwitch'
import type { AppealStatus, Decision, ModelOption, QueryAnswer, QueryStep, User } from './types'

type Item =
  | { id: number; kind: 'question'; text: string }
  | { id: number; kind: 'answer'; answer: Shown }
  | { id: number; kind: 'approval'; threadId: string; pending: string[]; decided: boolean }
  | { id: number; kind: 'decided'; sql: string; decision: Decision }
  | { id: number; kind: 'note'; text: string; error?: boolean }

const SUGGESTIONS = [
  'How many flights were cancelled in July 2025?',
  'Which airline had the worst average arrival delay?',
  'What were the five busiest airports by departures?',
  'How did Delta’s fuel costs change over the year?',
]

const MODEL_KEY = 'queryproof-model'
const AUTO_KEY = 'queryproof-auto-run'
const NEAR_BOTTOM = 160

type WithoutId<T> = T extends unknown ? Omit<T, 'id'> : never
type NewItem = WithoutId<Item>

function decisionOf(step: QueryStep): Decision | null {
  if (step.approval === 'run') return { action: 'run' }
  if (step.approval === 'edit') return { action: 'edit', sql: step.sql }
  if (step.approval === 'revise') return { action: 'revise', note: step.note ?? '' }
  return null
}

let nextId = 1
const item = (fields: NewItem): Item => ({ id: nextId++, ...fields }) as Item
const waiting = (threadId: string, pending: string[]) =>
  item({ kind: 'approval', threadId, pending, decided: false })

function greeting(user: User | null) {
  const hour = new Date().getHours()
  const part = hour < 12 ? 'Good morning' : hour < 18 ? 'Good afternoon' : 'Good evening'
  const first = user?.full_name?.trim().split(/\s+/)[0]
  return first ? `${part}, ${first}` : part
}

type Props = {
  token: string
  chatId: string | null
  user: User | null
  onStarted: (id: string) => void
  onChatsChanged: () => void
  onSignOut: () => void
}

export function ChatPage({ token, chatId, user, onStarted, onChatsChanged, onSignOut }: Props) {
  const [items, setItems] = useState<Item[]>([])
  const [busy, setBusy] = useState(false)
  const [working, setWorking] = useState('Thinking')
  const [loading, setLoading] = useState(chatId !== null)
  const [models, setModels] = useState<ModelOption[]>([])
  const [model, setModel] = useState(() => localStorage.getItem(MODEL_KEY) ?? 'auto')
  const [autoRun, setAutoRun] = useState(() => localStorage.getItem(AUTO_KEY) === 'true')
  const [restriction, setRestriction] = useState<AppealStatus | null>(null)
  const [atBottom, setAtBottom] = useState(true)
  const sessionId = useRef<string | null>(chatId)
  const scroller = useRef<HTMLElement>(null)

  const failed = useCallback(
    async (error: unknown) => {
      const problem = error as ApiError
      if (problem.status === 401) return onSignOut()
      if (problem.status === 403) {
        const status = await getAppealStatus(token).catch(() => null)
        if (status?.restriction) return setRestriction(status)
      }
      const text =
        problem.status === 403
          ? 'Your account can’t read any tables yet. An admin needs to give you access, then ask again.'
          : problem.status === 429 && problem.retryAfter && problem.retryAfter <= 60
          ? `You’re asking too fast. Try again in ${problem.retryAfter} seconds.`
          : problem.status === 502
            ? 'The AI didn’t answer. Send the question again in a moment.'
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
          for (const step of turn.queries) {
            const decision = decisionOf(step)
            const sql = step.proposed ?? step.sql
            if (decision) loaded.push(item({ kind: 'decided', sql, decision }))
          }
          loaded.push(
            turn.status === 'needs_approval' && turn.thread_id
              ? waiting(turn.thread_id, turn.pending)
              : item({ kind: 'answer', answer: turn }),
          )
        }
        setItems(loaded)
      })
      .catch((error: ApiError) => {
        if (error.status === 404) go({ page: 'chat', id: null })
        else failed(error)
      })
      .finally(() => setLoading(false))
  }, [chatId, token, failed, items.length])

  const toBottom = useCallback((smooth: boolean) => {
    const box = scroller.current
    if (box) box.scrollTo({ top: box.scrollHeight, behavior: smooth ? 'smooth' : 'auto' })
  }, [])

  useEffect(() => {
    if (atBottom) toBottom(items.length > 2)
  }, [items, busy, atBottom, toBottom])

  function watchScroll() {
    const box = scroller.current
    if (box) setAtBottom(box.scrollHeight - box.scrollTop - box.clientHeight < NEAR_BOTTOM)
  }

  function received(answer: QueryAnswer) {
    const fresh = answer.session_id && answer.session_id !== sessionId.current
    setItems((old) => {
      const next = [...old]
      if (answer.carried_over) {
        next.push(item({ kind: 'note', text: 'This chat was full, so it carries on in a new one.' }))
      }
      next.push(
        answer.status === 'needs_approval' && answer.thread_id
          ? waiting(answer.thread_id, answer.pending)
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
    setAtBottom(true)
    setWorking('Thinking')
    setBusy(true)
    try {
      received(
        await ask(token, { question, model, auto_run: autoRun, session_id: sessionId.current }),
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
    const running = decisions.some((decision) => decision.action !== 'revise')
    setWorking(running ? 'Running the approved query. The answer is on its way' : 'Sending your note to the AI')
    setBusy(true)
    try {
      received(await decide(token, approval.threadId, decisions))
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
  const composer = restriction ? (
    <Restricted token={token} status={restriction} onChanged={setRestriction} />
  ) : (
    <Composer busy={busy} onSend={send} autoRun={autoRun} />
  )

  return (
    <div className="chat-page">
      <header className="chat-header">
        <ModelMenu models={models} value={model} onChange={pickModel} />
        <div className="header-tools">
          <label className="auto-switch">
            <span>Auto-run</span>
            <button
              role="switch"
              aria-checked={autoRun}
              aria-describedby="auto-help"
              className={`switch ${autoRun ? 'on' : ''}`}
              onClick={toggleAuto}
            >
              <span />
            </button>
            <span id="auto-help" className="tooltip" role="tooltip">
              {autoRun
                ? 'On: queries run as soon as the AI writes them.'
                : 'Off: you check every query before it runs.'}
            </span>
          </label>
          <ThemeSwitch />
        </div>
      </header>

      <main className={`conversation ${empty ? 'empty' : ''}`} ref={scroller} onScroll={watchScroll}>
        {empty ? (
          <div className="welcome">
            <h1>{greeting(user)}</h1>
            <p className="welcome-sub">What do you want to know about US air travel?</p>
            {composer}
            <div className="suggestions">
              {SUGGESTIONS.map((suggestion) => (
                <button
                  key={suggestion}
                  disabled={busy || !!restriction}
                  onClick={() => send(suggestion)}
                >
                  {suggestion}
                </button>
              ))}
            </div>
          </div>
        ) : (
          <div className="messages">
            {loading && (
              <div className="skeleton" aria-label="Loading the chat">
                <span />
                <span />
                <span />
              </div>
            )}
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
                const approved =
                  items[index - 1]?.kind === 'approval' ||
                  items[index - 1]?.kind === 'decided' ||
                  (entry.answer.queries ?? []).some((step) => step.approval === 'run' || step.approval === 'edit')
                return (
                  <AnswerView key={entry.id} answer={entry.answer} mark={mark} approved={approved} />
                )
              }
              if (entry.kind === 'decided') {
                return (
                  <div key={entry.id} className="assistant">
                    <span className={`assistant-mark ${mark ? '' : 'hidden'}`}>
                      <Logo size={24} />
                    </span>
                    <div className="assistant-body">
                      <ApprovalCard pending={[entry.sql]} done={[entry.decision]} busy onDecide={() => {}} />
                    </div>
                  </div>
                )
              }
              if (entry.kind === 'approval') {
                return (
                  <div key={entry.id} className="assistant">
                    <span className={`assistant-mark ${mark ? '' : 'hidden'}`}>
                      <Logo size={24} />
                    </span>
                    <div className="assistant-body">
                      <ApprovalCard
                        pending={entry.pending}
                        busy={busy || entry.decided}
                        onDecide={(decisions) => decideFor(entry, decisions)}
                      />
                    </div>
                  </div>
                )
              }
              return (
                <p
                  key={entry.id}
                  className={`chat-note ${entry.error ? 'error' : ''}`}
                  role={entry.error ? 'alert' : undefined}
                >
                  {entry.text}
                </p>
              )
            })}
            {busy && (
              <div className="assistant thinking" aria-live="polite">
                <span className="assistant-mark">
                  <Logo size={24} />
                </span>
                <span className="thinking-text">{working}</span>
              </div>
            )}
          </div>
        )}
      </main>

      {!empty && (
        <footer className="composer-area">
          {!atBottom && (
            <button
              className="to-latest"
              onClick={() => {
                setAtBottom(true)
                toBottom(true)
              }}
              aria-label="Jump to the latest message"
            >
              <ArrowDownIcon size={18} />
            </button>
          )}
          {composer}
          <p className="disclaimer">
            Answers come from SQL the AI writes. Check the SQL when it matters.
          </p>
        </footer>
      )}
    </div>
  )
}
