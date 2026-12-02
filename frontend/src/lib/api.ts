export const API_BASE = import.meta.env.VITE_API_BASE ?? '/api'

export class ApiError extends Error {
  status: number
  detail: string
  path: string

  constructor(status: number, detail: string, path: string) {
    super(detail)
    this.name = 'ApiError'
    this.status = status
    this.detail = detail
    this.path = path
  }
}

const TOKEN_KEY = 'skyquake.token'
const USER_KEY = 'skyquake.user'

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY)
}

export function setSession(token: string, user: unknown): void {
  localStorage.setItem(TOKEN_KEY, token)
  localStorage.setItem(USER_KEY, JSON.stringify(user))
}

export function clearSession(): void {
  localStorage.removeItem(TOKEN_KEY)
  localStorage.removeItem(USER_KEY)
}

export function cachedUser(): unknown | null {
  const raw = localStorage.getItem(USER_KEY)
  if (!raw) return null
  try {
    return JSON.parse(raw)
  } catch {
    return null
  }
}

function messageFrom(body: unknown, fallback: string): string {
  if (typeof body === 'string') return body
  if (body && typeof body === 'object') {
    const record = body as Record<string, unknown>
    if (typeof record.detail === 'string') return record.detail
    if (Array.isArray(record.detail)) {
      return record.detail
        .map((item) => {
          if (item && typeof item === 'object') {
            const issue = item as Record<string, unknown>
            const location = Array.isArray(issue.loc) ? issue.loc.join('.') : ''
            return `${location ? `${location}: ` : ''}${String(issue.msg ?? 'validation error')}`
          }
          return String(item)
        })
        .join('; ')
    }
    if (typeof record.message === 'string') return record.message
  }
  return fallback
}

export async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers)
  const token = getToken()
  if (token) headers.set('Authorization', `Bearer ${token}`)
  if (options.body && !headers.has('Content-Type')) headers.set('Content-Type', 'application/json')
  let response: Response
  try {
    response = await fetch(`${API_BASE}${path}`, { ...options, headers })
  } catch (error) {
    throw new ApiError(0, `Network request failed. Is the FastAPI server running at /api? ${String(error)}`, path)
  }
  if (response.status === 401 && token) {
    clearSession()
    window.dispatchEvent(new CustomEvent('skyquake:unauthorized'))
  }
  if (!response.ok) {
    let body: unknown = null
    const text = await response.text()
    try {
      body = text ? JSON.parse(text) : null
    } catch {
      body = text
    }
    throw new ApiError(response.status, messageFrom(body, `Request failed with status ${response.status}`), path)
  }
  if (response.status === 204) return undefined as T
  const text = await response.text()
  return (text ? JSON.parse(text) : undefined) as T
}

export const api = {
  get: <T>(path: string) => request<T>(path),
  post: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: 'POST', body: body === undefined ? undefined : JSON.stringify(body) }),
  put: <T>(path: string, body: unknown) => request<T>(path, { method: 'PUT', body: JSON.stringify(body) }),
  patch: <T>(path: string, body: unknown) => request<T>(path, { method: 'PATCH', body: JSON.stringify(body) }),
  delete: <T>(path: string) => request<T>(path, { method: 'DELETE' }),
}

export function queryString(params: Record<string, unknown>): string {
  const search = new URLSearchParams()
  Object.entries(params).forEach(([key, value]) => {
    if (value === undefined || value === null || value === '') return
    search.set(key, String(value))
  })
  const text = search.toString()
  return text ? `?${text}` : ''
}

export function downloadUrl(path: string): string {
  return `${API_BASE}${path}`
}
