import type { SchemaMap } from './types'

export class ApiError extends Error {
  status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function call<T>(path: string, init: RequestInit = {}, token?: string): Promise<T> {
  const headers = new Headers(init.headers)
  if (token) headers.set('Authorization', `Bearer ${token}`)
  const response = await fetch(`/api${path}`, { ...init, headers })
  const body = await response.json().catch(() => null)
  if (!response.ok) {
    const detail = typeof body?.detail === 'string' ? body.detail : 'Something went wrong.'
    throw new ApiError(response.status, detail)
  }
  return body as T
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
