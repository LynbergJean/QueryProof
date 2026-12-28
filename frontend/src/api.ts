import type {
  Appeal,
  AppealStatus,
  Decision,
  MapFeedback,
  ModelOption,
  QueryAnswer,
  QueryIssue,
  SchemaMap,
  Session,
  SessionListItem,
  User,
} from './types'

export class ApiError extends Error {
  status: number
  retryAfter: number | null

  constructor(status: number, message: string, retryAfter: number | null = null) {
    super(message)
    this.status = status
    this.retryAfter = retryAfter
  }
}

const JSON_HEADERS = { 'Content-Type': 'application/json' }

async function call<T>(path: string, init: RequestInit = {}, token?: string): Promise<T> {
  const headers = new Headers(init.headers)
  if (token) headers.set('Authorization', `Bearer ${token}`)
  const response = await fetch(`/api${path}`, { ...init, headers })
  const body = response.status === 204 ? null : await response.json().catch(() => null)
  if (!response.ok) {
    const detail = typeof body?.detail === 'string' ? body.detail : 'Something went wrong.'
    const wait = Number(response.headers.get('Retry-After'))
    throw new ApiError(response.status, detail, Number.isFinite(wait) && wait > 0 ? wait : null)
  }
  return body as T
}

export function register(fullName: string, email: string, password: string) {
  return call<User>('/auth/register', {
    method: 'POST',
    headers: JSON_HEADERS,
    body: JSON.stringify({ full_name: fullName, email, password }),
  })
}

export async function signIn(email: string, password: string): Promise<string> {
  const form = new URLSearchParams({ username: email, password })
  const token = await call<{ access_token: string }>('/auth/login', { method: 'POST', body: form })
  return token.access_token
}

export function getMap(token: string): Promise<SchemaMap> {
  return call<SchemaMap>('/schema/map', {}, token)
}

export function sendFeedback(
  token: string,
  feedback: { table: string; column: string | null; message: string },
): Promise<unknown> {
  return call(
    '/schema/feedback',
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(feedback),
    },
    token,
  )
}

function send<T>(token: string, path: string, method: string, body?: unknown): Promise<T> {
  const init: RequestInit = { method }
  if (body !== undefined) {
    init.headers = JSON_HEADERS
    init.body = JSON.stringify(body)
  }
  return call<T>(path, init, token)
}

export const getMe = (token: string) => call<User>('/auth/me', {}, token)

export const getModels = (token: string) => call<ModelOption[]>('/queries/models', {}, token)

export function ask(
  token: string,
  question: { question: string; model: string; auto_run: boolean; session_id: string | null },
): Promise<QueryAnswer> {
  return send(token, '/queries', 'POST', question)
}

export function decide(token: string, threadId: string, decisions: Decision[]) {
  return send<QueryAnswer>(token, `/queries/${threadId}/decisions`, 'POST', { decisions })
}

export const listSessions = (token: string) => call<SessionListItem[]>('/sessions', {}, token)

export const getSession = (token: string, id: string) =>
  call<Session>(`/sessions/${id}`, {}, token)

export const renameSession = (token: string, id: string, title: string) =>
  send<null>(token, `/sessions/${id}`, 'PATCH', { title })

export const deleteSession = (token: string, id: string) =>
  send<null>(token, `/sessions/${id}`, 'DELETE')

export const getAppealStatus = (token: string) =>
  call<AppealStatus>('/appeals/mine', {}, token)

export const sendAppeal = (token: string, message: string) =>
  send<Appeal>(token, '/appeals', 'POST', { message })

export const getOpenAppeals = (token: string) => call<Appeal[]>('/admin/appeals', {}, token)

export const decideAppeal = (token: string, id: string, accept: boolean, reply: string) =>
  send<Appeal>(token, `/admin/appeals/${id}/decision`, 'POST', { accept, reply })

export const getQueryIssues = (token: string) =>
  call<QueryIssue[]>('/admin/query-issues', {}, token)

export function reviewQueryIssue(
  token: string,
  id: string,
  use: 'eval' | 'example' | 'ignore',
  note: string,
) {
  return send<QueryIssue>(token, `/admin/query-issues/${id}/review`, 'POST', {
    use,
    note: note || null,
  })
}

export const getMapFeedback = (token: string) =>
  call<MapFeedback[]>('/admin/map-feedback', {}, token)
