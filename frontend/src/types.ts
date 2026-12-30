export type MapColumn = {
  name: string
  type: string
  nullable: boolean
}

export type MapTable = {
  name: string
  meaning: string
  rows: number
  primary_key: string[]
  columns: MapColumn[]
}

export type MapLink = {
  name: string
  from_table: string
  columns: string[]
  to_table: string
  to_columns: string[]
}

export type SchemaMap = {
  tables: MapTable[]
  links: MapLink[]
}

export type User = {
  id: string
  email: string
  full_name: string
  is_admin: boolean
}

export type ModelOption = {
  id: string
  level: string | null
  label: string
}

export type QueryTable = {
  columns: string[]
  rows: unknown[][]
  truncated: boolean
}

export type Problem = 'permission' | 'not_allowed' | 'bad_query'

export type QueryStep = {
  sql: string
  preview: QueryTable | null
  proposed: string | null
  ok: boolean
  problem: Problem | null
  error: string | null
  approval: 'run' | 'edit' | 'revise' | null
  note: string | null
}

export type Status =
  | 'answered'
  | 'needs_clarification'
  | 'cannot_answer'
  | 'failed'
  | 'blocked'
  | 'needs_approval'

export type QueryAnswer = {
  status: Status
  answer: string
  sql: string | null
  table: QueryTable | null
  seconds: number
  model: string | null
  level: string | null
  retried_from: string | null
  thread_id: string | null
  pending: string[]
  queries: QueryStep[]
  session_id: string | null
  session_title: string | null
  carried_over: boolean
}

export type Decision =
  | { action: 'run' }
  | { action: 'edit'; sql: string }
  | { action: 'revise'; note: string }

export type SessionListItem = {
  id: string
  title: string
  updated_at: string
  carried_from: string | null
  carried_to: string | null
}

export type SessionTurn = {
  question: string
  answer: string
  sql: string | null
  status: Status
  model: string | null
  thread_id: string | null
  pending: string[]
  table: QueryTable | null
  queries: QueryStep[]
  seconds: number | null
  level: string | null
  retried_from: string | null
  at: string
}

export type Session = SessionListItem & {
  turns: SessionTurn[]
  summary: string | null
}

export type Appeal = {
  id: string
  user_id: string
  kind: 'pause' | 'ban'
  reason: string
  message: string
  status: 'open' | 'accepted' | 'rejected'
  at: string
  reply: string | null
}

export type AppealStatus = {
  restriction: { kind: 'pause' | 'ban'; reason: string; until: string | null } | null
  appeals: Appeal[]
}

export type QueryIssue = {
  id: string
  user_id: string
  question: string
  model: string | null
  kind: 'failed' | 'edited' | 'revised'
  by: 'ai' | 'person'
  sql: string
  proposed: string | null
  problem: Problem | null
  error: string | null
  note: string | null
  at: string
}

export type MapFeedback = {
  id: string
  user_id: string
  table: string
  column: string | null
  message: string
  at: string
}
