import { describe, expect, it } from 'vitest'
import { ApiError, extractValidationErrors, messageOf, vietnamese } from './client'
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

describe('vietnamese', () => {
  it('turns the usual field checks of the server into Vietnamese (QA Q22)', () => {
    expect(vietnamese('String should have at most 50 characters')).toBe('Tối đa 50 ký tự.')
    expect(vietnamese("String should match pattern '^\\d{8,14}$'")).toBe('Mã vạch gồm 8 đến 14 chữ số.')
    expect(vietnamese("String should match pattern '^\\d{10}(-\\d{3})?$'")).toContain('Mã số thuế')
    expect(vietnamese("String should match pattern '^\\d{9}(\\d{3})?$'")).toContain('CCCD')
    expect(vietnamese("String should match pattern '^(0|\\+84)\\d{9,10}$'")).toContain('Số điện thoại')
    expect(vietnamese('value is not a valid email address: An email address must have an @-sign.')).toContain('Email')
    expect(vietnamese('Đã là tiếng Việt')).toBe('Đã là tiếng Việt')
  })
  it('names the field of a nested error (QA Q11)', () => {
    const e = new ApiError(422, 'VALIDATION_ERROR', '', [{ field: 'version.pack_size', message: 'String should have at most 50 characters' }])
    expect(extractValidationErrors(e, { knownFields: ['pack_size'] }).fieldErrors).toEqual({ pack_size: 'Tối đa 50 ký tự.' })
  })
})
