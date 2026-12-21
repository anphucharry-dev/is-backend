import { describe, expect, it } from 'vitest'
import { day, fold, vnd, when } from './format'

describe('format', () => {
  it('writes money as 32.000đ', () => {
    expect(vnd(32000)).toBe('32.000đ')
    expect(vnd(0)).toBe('0đ')
    expect(vnd(1250000)).toBe('1.250.000đ')
  })
  it('writes API times in Vietnam time as dd/MM/yyyy HH:mm', () => {
    expect(when('2026-12-15T09:05:00+07:00')).toBe('15/12/2026 09:05')
    expect(when('2026-12-15T02:05:00Z')).toBe('15/12/2026 09:05')
  })
  it('reads a bare date as a Vietnam calendar day', () => {
    expect(day('2027-01-02')).toBe('02/01/2027')
  })
  it('folds accents and case for matching item names', () => {
    expect(fold('Đậu phộng')).toBe('dau phong')
    expect(fold(' Hành ')).toBe('hanh')
  })
})
