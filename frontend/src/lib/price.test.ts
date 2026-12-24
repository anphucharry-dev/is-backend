import { describe, expect, it } from 'vitest'
import { highPriceQuestion, typedPrice } from './price'

describe('typedPrice', () => {
  it('formats a whole amount and says nothing for the rest', () => {
    expect(typedPrice('3800000')).toBe('3.800.000đ')
    for (const t of ['', ' ', '0', '-5', '12.5', 'abc']) expect(typedPrice(t)).toBeNull()
  })
})

describe('highPriceQuestion', () => {
  it('asks only above the limit, and never when the guide is not known', () => {
    const guide = { usual_price: 35000, warn_above: 175000 }
    expect(highPriceQuestion(175000, guide)).toBeNull()
    expect(highPriceQuestion(175001, guide)).toContain('35.000đ')
    expect(highPriceQuestion(3000000, { usual_price: null, warn_above: 2000000 })).toContain('3.000.000đ')
    expect(highPriceQuestion(9e9, null)).toBeNull()
  })
})
