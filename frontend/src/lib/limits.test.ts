import { describe, expect, it } from 'vitest'
import { badgeText } from './badge'
import { counter, LIMITS, tooShort, typed } from './limits'

describe('text limits', () => {
  it('says the minimum before the first key and counts live', () => {
    expect(counter('', LIMITS.complaint)).toBe('Tối thiểu 10 ký tự · đã nhập 0')
    expect(counter('  sáu ký  ', LIMITS.complaint)).toBe('Tối thiểu 10 ký tự · đã nhập 6')
    expect(counter('đủ mười ký tự', LIMITS.complaint)).toBe('Đã nhập 13/1000 ký tự')
  })
  it('asks nothing of an optional box that is empty', () => {
    expect(counter('', LIMITS.staff_reason, undefined, true)).toBe('Đã nhập 0/500 ký tự')
    expect(counter('ab', LIMITS.staff_reason, undefined, true)).toContain('Tối thiểu')
  })
  it('counts an emoji as one character, as the server does', () => {
    expect(typed('🌱🌱')).toBe(2)
  })
  it('says why the button is closed, or nothing', () => {
    expect(tooShort('abc', LIMITS.complaint, 'Mô tả')).toBe('Còn thiếu 7 ký tự ở ô "Mô tả".')
    expect(tooShort('abc', LIMITS.order_reason, 'Lý do')).toBeNull()
  })
})

describe('badge', () => {
  it('stops at 99+', () => {
    expect([1, 99, 100].map(badgeText)).toEqual(['1', '99', '99+'])
  })
})
