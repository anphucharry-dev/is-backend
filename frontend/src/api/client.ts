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

/** The server checks fields with English sentences; this gives the usual ones in Vietnamese and leaves the others as they are. */
export function vietnamese(message: string): string {
  const rules: [RegExp, (n: string) => string][] = [
    [/^String should have at most (\d+) characters?$/, (n) => `Tối đa ${n} ký tự.`],
    [/^String should have at least 1 character$/, () => 'Không được để trống.'],
    [/^String should have at least (\d+) characters?$/, (n) => `Ít nhất ${n} ký tự.`],
    [/^String should match pattern .*\\d\{8,14\}/, () => 'Mã vạch gồm 8 đến 14 chữ số.'],
    [/^String should match pattern .*\\d\{10\}/, () => 'Mã số thuế gồm 10 số, hoặc 10 số-3 số.'],
    [/^String should match pattern .*\\d\{9\}\(/, () => 'Số CCCD/CMND gồm 9 hoặc 12 số.'],
    [/^String should match pattern .*\+84/, () => 'Số điện thoại bắt đầu bằng 0 hoặc +84, sau đó 9 đến 10 số.'],
    [/^String should match pattern/, () => 'Chưa đúng định dạng.'],
    [/^value is not a valid email address/, () => 'Email chưa đúng định dạng.'],
    [/^Field required$/, () => 'Bắt buộc nhập.'],
    [/^Input should be a valid date/, () => 'Ngày chưa hợp lệ.'],
    [/^Input should be a valid (?:integer|number)/, () => 'Cần nhập số.'],
    [/^Input should be greater than or equal to (\d+)/, (n) => `Nhỏ nhất là ${n}.`],
    [/^Input should be greater than (\d+)/, (n) => `Phải lớn hơn ${n}.`],
    [/^List should have at least 1 item/, () => 'Chọn ít nhất một mục.'],
  ]
  for (const [pattern, text] of rules) {
    const m = message.match(pattern)
    if (m) return text(m[1] ?? '')
  }
  return message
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
    const message = vietnamese(typeof item.message === 'string' ? item.message.trim() : '')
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
