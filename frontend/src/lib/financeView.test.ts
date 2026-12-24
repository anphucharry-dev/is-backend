import { describe, expect, it } from 'vitest'
import { axis, change, lastDays, rangeProblem, short, todayVn } from './financeView'

describe('finance dates', () => {
  it('uses the Vietnam day around midnight', () => {
    expect(todayVn(new Date('2026-12-23T16:59:00Z'))).toBe('2026-12-23')
    expect(todayVn(new Date('2026-12-23T17:00:00Z'))).toBe('2026-12-24')
  })
  it('counts today in the last n days, across a month', () => {
    expect(lastDays(7, '2026-12-03')).toEqual({ from: '2026-11-27', to: '2026-12-03' })
  })
  it('refuses impossible ranges', () => {
    expect(rangeProblem('', '2026-12-01', '2026-12-24')).toBeTruthy()
    expect(rangeProblem('2026-12-02', '2026-12-01', '2026-12-24')).toBeTruthy()
    expect(rangeProblem('2026-12-02', '2026-12-25', '2026-12-24')).toBeTruthy()
    expect(rangeProblem('2025-12-01', '2026-12-24', '2026-12-24')).toBeTruthy()
    expect(rangeProblem('2026-12-24', '2026-12-24', '2026-12-24')).toBeNull()
  })
})

describe('finance figures', () => {
  it('compares with the period before', () => {
    expect(change(150, 100)).toEqual({ text: '+50% so với kỳ trước', up: true })
    expect(change(50, 100).text).toBe('−50% so với kỳ trước')
    expect(change(0.25, 0.2, true).text).toBe('+5 điểm % so với kỳ trước')
    expect(change(5, 0).text).toBe('Kỳ trước bằng 0')
    expect(change(5, null).up).toBeNull()
    expect(change(5, 5).text).toBe('Bằng kỳ trước')
  })
  it('makes an axis with zero and room for every value', () => {
    for (const v of [[0], [3], [99000, -15000], [1250000, 0], [-5]]) {
      const t = axis(v)
      expect(t).toContain(0)
      expect(t[0]).toBeLessThanOrEqual(Math.min(...v))
      expect(t[t.length - 1]).toBeGreaterThanOrEqual(Math.max(...v))
      expect(t.length).toBeLessThan(9)
    }
  })
  it('shortens axis labels', () => expect([short(1250000), short(-45000), short(0)]).toEqual(['1,25 tr', '-45 k', '0']))
})
