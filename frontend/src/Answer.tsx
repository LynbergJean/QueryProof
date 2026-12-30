import { useState } from 'react'
import { CheckIcon, ChevronIcon, CopyIcon, Logo } from './icons'
import { Sql } from './Sql'
import type { Problem, QueryAnswer, QueryStep, QueryTable, Status } from './types'

const PROBLEMS: Record<Problem, string> = {
  permission: 'No access',
  not_allowed: 'Not allowed',
  bad_query: 'Query error',
}

const NOTICES: Partial<Record<Status, string>> = {
  blocked: 'Blocked by the safety check',
  failed: 'No answer',
  needs_clarification: 'Needs a clearer question',
  cannot_answer: "The data can't answer this",
}

const DECIDED = {
  run: 'You approved it',
  edit: 'Your query',
  revise: 'You sent it back to the AI',
}

const SHOWN_ROWS = 50
const SNIPPET_LINES = 4
const SNIPPET_CHARS = 240

export type Shown = Pick<QueryAnswer, 'status' | 'answer' | 'sql' | 'model'> &
  Partial<Pick<QueryAnswer, 'table' | 'level' | 'retried_from' | 'queries'>> & {
    seconds?: number | null
  }

export function AnswerView({
  answer,
  mark = true,
  approved = false,
}: {
  answer: Shown
  mark?: boolean
  approved?: boolean
}) {
  const notice = NOTICES[answer.status]
  const steps = answer.queries ?? []
  const showSteps = steps.length > 1 || steps.some((step) => !step.ok)
  return (
    <div className="assistant">
      <span className={`assistant-mark ${mark ? '' : 'hidden'}`}>
        <Logo size={24} />
      </span>
      <div className="assistant-body">
        {notice && <span className={`notice notice-${answer.status}`}>{notice}</span>}
        <p className="answer-text">{answer.answer}</p>
        {answer.table && <ResultTable table={answer.table} />}
        {answer.sql && (
          <SqlBlock sql={answer.sql} label={approved ? 'SQL you approved' : 'SQL'} startOpen={!approved} />
        )}
        {showSteps && <Steps steps={steps} />}
        <div className="answer-foot">
          <CopyButton text={answer.answer} label="Copy answer" />
          <Details answer={answer} />
        </div>
      </div>
    </div>
  )
}

function CopyButton({ text, label }: { text: string; label: string }) {
  const [copied, setCopied] = useState(false)

  async function copy() {
    await navigator.clipboard.writeText(text)
    setCopied(true)
    setTimeout(() => setCopied(false), 1500)
  }

  return (
    <button className="copy" onClick={copy} aria-label={label} title={label}>
      {copied ? <CheckIcon size={15} /> : <CopyIcon size={15} />}
      <span>{copied ? 'Copied' : 'Copy'}</span>
    </button>
  )
}

export function SqlBlock({
  sql,
  label,
  startOpen = true,
}: {
  sql: string
  label: string
  startOpen?: boolean
}) {
  const [open, setOpen] = useState(startOpen)

  return (
    <div className={`sql-block ${open ? 'open' : ''}`}>
      <div className="sql-head">
        <button className="sql-toggle" onClick={() => setOpen(!open)} aria-expanded={open}>
          <ChevronIcon size={14} /> {label}
        </button>
        <CopyButton text={sql} label="Copy SQL" />
      </div>
      {open && (
        <pre>
          <Sql code={sql} />
        </pre>
      )}
    </div>
  )
}

function cell(value: unknown): string {
  if (value === null || value === undefined) return '—'
  if (typeof value === 'number') return value.toLocaleString(undefined, { maximumFractionDigits: 2 })
  return String(value)
}

function heading(column: string) {
  const words = column.toLowerCase().replace(/_/g, ' ').trim()
  return words.charAt(0).toUpperCase() + words.slice(1)
}

export function ResultTable({ table, preview = false }: { table: QueryTable; preview?: boolean }) {
  const rows = table.rows.slice(0, SHOWN_ROWS)
  const more = table.rows.length - rows.length
  return (
    <div className="result">
      <div className="result-scroll">
        <table>
          <thead>
            <tr>
              {table.columns.map((column) => (
                <th key={column} title={column}>
                  {heading(column)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row, index) => (
              <tr key={index}>
                {row.map((value, column) => (
                  <td key={column} className={typeof value === 'number' ? 'number' : ''}>
                    {cell(value)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="result-note">
        {preview ? (
          table.truncated ? `First ${rows.length} rows` : `${rows.length} ${rows.length === 1 ? 'row' : 'rows'}`
        ) : (
          <>
            {table.rows.length.toLocaleString()} {table.rows.length === 1 ? 'row' : 'rows'}
            {more > 0 && `, first ${SHOWN_ROWS} shown`}
            {table.truncated && ', cut off at the row limit'}
          </>
        )}
      </p>
    </div>
  )
}

function Steps({ steps }: { steps: QueryStep[] }) {
  const [open, setOpen] = useState(true)
  return (
    <div className={`steps ${open ? 'open' : ''}`}>
      <button className="sql-toggle" onClick={() => setOpen(!open)} aria-expanded={open}>
        <ChevronIcon size={14} /> How it got the answer: {steps.length}{' '}
        {steps.length === 1 ? 'query' : 'queries'}
      </button>
      {open && (
        <ol className="step-list">
          {steps.map((step, index) => (
            <Step key={index} step={step} number={index + 1} />
          ))}
        </ol>
      )}
    </div>
  )
}

function snippet(sql: string) {
  const short = sql.split('\n').slice(0, SNIPPET_LINES).join('\n').slice(0, SNIPPET_CHARS)
  return short.length < sql.length ? `${short.trimEnd()} …` : sql
}

function Step({ step, number }: { step: QueryStep; number: number }) {
  const [whole, setWhole] = useState(false)
  const sql = step.sql.trim()
  const cut = snippet(sql)
  const sentBack = step.approval === 'revise'
  const failed = !step.ok && !sentBack
  const who = step.approval ? DECIDED[step.approval] : 'The AI ran it'
  return (
    <li className={`step ${failed ? 'step-failed' : ''}`}>
      <div className="step-head">
        <span className="step-number">{number}</span>
        <span className="failed-by">{who}</span>
        {failed && (
          <span className={`badge badge-${step.problem ?? 'bad_query'}`}>
            {PROBLEMS[step.problem ?? 'bad_query']}
          </span>
        )}
      </div>
      {failed && step.error && <p className="failed-error">{step.error}</p>}
      {sentBack && step.note && <p className="approve-note">“{step.note}”</p>}
      <pre className="step-sql">
        <Sql code={whole ? sql : cut} />
      </pre>
      {cut !== sql && (
        <button className="step-more" onClick={() => setWhole(!whole)}>
          {whole ? 'Show less' : 'Show the whole query'}
        </button>
      )}
      {step.preview && <ResultTable table={step.preview} preview />}
    </li>
  )
}

function Details({ answer }: { answer: Shown }) {
  const parts = [
    answer.model,
    answer.level && `${answer.level} question`,
    answer.retried_from && `retried after ${answer.retried_from}`,
    answer.seconds != null && `${answer.seconds.toFixed(1)} s`,
  ].filter((part): part is string => Boolean(part))
  if (parts.length === 0) return null
  return (
    <ul className="details">
      {parts.map((part) => (
        <li key={part}>{part}</li>
      ))}
    </ul>
  )
}
