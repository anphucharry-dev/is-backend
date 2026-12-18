import { errorMessages } from './errorMessages'

export const API_URL = ((import.meta.env.VITE_API_URL as string | undefined) ?? 'http://localhost:8000').replace(/\/$/, '')

export class ApiError extends Error {
  status: number
  code: string
  details: unknown
  constructor(status: number, code: string, message: string, details?: unknown) {
    super(message)
    this.status = status
    this.code = code
    this.details = details
  }
}

/** The Vietnamese sentence shown for an error: from error.code, else the server's own message. */
export function messageOf(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === 'NETWORK') return error.message
    return errorMessages[error.code] ?? error.message
  }
  return 'Đã có lỗi xảy ra. Hãy thử lại.'
}

export interface ValidationDetail {
  field?: string
  message?: string
}

export interface ParsedValidationErrors {
  fieldErrors: Record<string, string>
  unmappedMessages: string[]
}

/**
 * Extracts `{ field, message }` items from a 422 / VALIDATION_ERROR `ApiError`
 * into a `field -> message` map, supporting dot-prefixed paths and field aliases.
 */
export function extractValidationErrors(
  error: unknown,
  options?: { aliases?: Record<string, string>; knownFields?: readonly string[] },
): ParsedValidationErrors {
  if (!(error instanceof ApiError) || (error.code !== 'VALIDATION_ERROR' && error.status !== 422) || !Array.isArray(error.details)) {
    return { fieldErrors: {}, unmappedMessages: [] }
  }

  const fieldErrors: Record<string, string> = {}
  const unmappedMessages: string[] = []
  const known = options?.knownFields ? new Set(options.knownFields) : null

  for (const raw of error.details) {
    if (!raw || typeof raw !== 'object') continue
    const item = raw as ValidationDetail
    const message = typeof item.message === 'string' ? item.message.trim() : ''
    if (!message) continue

    const rawField = typeof item.field === 'string' ? item.field.trim() : ''
    const leafField = rawField.includes('.') ? (rawField.split('.').pop() ?? rawField) : rawField
    const field = options?.aliases?.[leafField] ?? options?.aliases?.[rawField] ?? leafField

    if (field && (!known || known.has(field))) {
      if (!fieldErrors[field]) fieldErrors[field] = message
    } else {
      unmappedMessages.push(rawField ? `${rawField}: ${message}` : message)
    }
  }

  return { fieldErrors, unmappedMessages }
}

type Query = Record<string, string | number | boolean | null | undefined | (string | number)[]>

type Options = {
  method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'
  query?: Query
  json?: unknown
  form?: FormData
  token?: string | null
  signal?: AbortSignal
}

function toQuery(query?: Query): string {
  if (!query) return ''
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(query)) {
    if (value === undefined || value === null || value === '') continue
    if (Array.isArray(value)) value.forEach((v) => params.append(key, String(v)))
    else params.append(key, String(value))
  }
  const text = params.toString()
  return text ? `?${text}` : ''
}

export async function api<T>(path: string, options: Options = {}): Promise<T> {
  const headers: Record<string, string> = {}
  if (options.token) headers.Authorization = `Bearer ${options.token}`
  let body: BodyInit | undefined
  if (options.form) body = options.form
  else if (options.json !== undefined) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(options.json)
  }
  let response: Response
  try {
    response = await fetch(`${API_URL}${path}${toQuery(options.query)}`, {
      method: options.method ?? 'GET',
      headers,
      body,
      signal: options.signal,
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError(0, 'NETWORK', 'Không kết nối được máy chủ. Hãy kiểm tra mạng rồi thử lại.')
  }
  if (response.status === 204) return undefined as T
  const text = await response.text()
  let data: unknown
  try {
    data = text ? JSON.parse(text) : undefined
  } catch {
    data = undefined
  }
  if (!response.ok) {
    const error = (data as { error?: { code?: string; message?: string; details?: unknown } } | undefined)?.error
    if (response.status === 401 && options.token) window.dispatchEvent(new CustomEvent('auth:expired', { detail: options.token }))
    throw new ApiError(response.status, error?.code ?? 'UNKNOWN', error?.message ?? 'Đã có lỗi xảy ra.', error?.details)
  }
  return data as T
}

export const imageUrl = (imageId: number) => `${API_URL}/product-images/${imageId}/file`
