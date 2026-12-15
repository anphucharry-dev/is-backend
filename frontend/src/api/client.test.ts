import { describe, expect, it } from 'vitest'
import { ApiError, messageOf } from './client'
import { errorMessages } from './errorMessages'

describe('messageOf', () => {
  it('uses the Vietnamese sentence registered for the error code', () => {
    const code = Object.keys(errorMessages)[0]
    expect(messageOf(new ApiError(409, code, 'english'))).toBe(errorMessages[code])
  })
  it('falls back to the server message for an unknown code, and to a generic line for non-API errors', () => {
    expect(messageOf(new ApiError(400, 'SOMETHING_NEW', 'Thông báo từ máy chủ'))).toBe('Thông báo từ máy chủ')
    expect(messageOf(new Error('x'))).toBe('Đã có lỗi xảy ra. Hãy thử lại.')
  })
})
