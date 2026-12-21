import { describe, expect, it } from 'vitest'
import { BANNER_SLIDES } from './HeroBanner'

describe('HeroBanner slides', () => {
  it('lists all 4 banner images from /banners/ with accessible alt text', () => {
    expect(BANNER_SLIDES).toHaveLength(4)
    for (const slide of BANNER_SLIDES) {
      expect(slide.src).toMatch(/^\/banners\/.+\.webp$/)
      expect(slide.alt.trim().length).toBeGreaterThan(0)
      expect(['cover', 'contain']).toContain(slide.fit)
    }
  })
})
