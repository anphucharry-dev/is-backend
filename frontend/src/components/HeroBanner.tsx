import { ChevronLeft, ChevronRight } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import './HeroBanner.css'

export interface BannerSlide {
  src: string
  alt: string
  fit: 'cover' | 'contain'
  background: string
}

/** Danh sách ảnh banner thực tế trong thư mục public/banners/. */
export const BANNER_SLIDES: BannerSlide[] = [
  {
    src: '/banners/a1d8cdd8-a38e-4008-83e1-6205c8ab1376.webp',
    alt: 'Đón xuân đoàn viên — Hộp quà thực phẩm chay 100% thuần chay',
    fit: 'contain',
    background: '#8c1a20',
  },
  {
    src: '/banners/cd09f22d-0682-491a-8c11-6fcde49f6647.webp',
    alt: 'Tinh hoa chả & giò chay — Hương vị truyền thống, tiện lợi mỗi ngày',
    fit: 'contain',
    background: '#9e6b17',
  },
  {
    src: '/banners/5331aa44-9d99-41d2-90ff-b3e19f5b090b.webp',
    alt: 'Đông Kim Ốc — Gừng lát ăn liền, táo tàu ngào mật hương vị truyền thống',
    fit: 'contain',
    background: '#f6efe4',
  },
  {
    src: '/banners/2aa13767-8a7e-4fe9-83f9-574fb0c99a6f.webp',
    alt: 'Chay Xanh — Sứ mệnh chay, sống xanh, yêu trái đất',
    fit: 'cover',
    background: '#131b11',
  },
]

const AUTO_INTERVAL_MS = 4000

export function HeroBanner({ slides = BANNER_SLIDES }: { slides?: BannerSlide[] }) {
  const [current, setCurrent] = useState(0)
  const [paused, setPaused] = useState(false)
  const count = slides.length
  const activeIndex = count > 0 ? current % count : 0

  const goNext = useCallback(() => {
    if (count <= 1) return
    setCurrent((prev) => (prev + 1) % count)
  }, [count])

  const goPrev = useCallback(() => {
    if (count <= 1) return
    setCurrent((prev) => (prev - 1 + count) % count)
  }, [count])

  useEffect(() => {
    if (paused || count <= 1) return
    const timer = window.setInterval(goNext, AUTO_INTERVAL_MS)
    return () => window.clearInterval(timer)
  }, [paused, count, goNext])

  if (count === 0) return null

  return (
    <section
      className="hero-banner w-full relative overflow-hidden"
      aria-roledescription="carousel"
      aria-label="Banner nổi bật"
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}
      onFocusCapture={() => setPaused(true)}
      onBlurCapture={() => setPaused(false)}
    >
      <div
        className="hero-banner-track flex w-full h-full transition-transform duration-500 ease-in-out"
        style={{ transform: `translateX(-${activeIndex * 100}%)` }}
      >
        {slides.map((slide, index) => (
          <div
            key={slide.src}
            className="hero-banner-slide w-full h-full shrink-0"
            style={{ backgroundColor: slide.background }}
            aria-hidden={index !== activeIndex}
          >
            <img
              src={slide.src}
              alt={slide.alt}
              className={`hero-banner-img ${slide.fit === 'cover' ? 'hero-banner-img--cover object-cover' : 'hero-banner-img--contain object-contain'}`}
              loading={index === 0 ? 'eager' : 'lazy'}
            />
          </div>
        ))}
      </div>

      {count > 1 && (
        <>
          <button
            type="button"
            onClick={goPrev}
            aria-label="Banner trước"
            className="hero-banner-arrow hero-banner-arrow--prev"
          >
            <ChevronLeft size={22} aria-hidden />
          </button>
          <button
            type="button"
            onClick={goNext}
            aria-label="Banner tiếp theo"
            className="hero-banner-arrow hero-banner-arrow--next"
          >
            <ChevronRight size={22} aria-hidden />
          </button>

          <div className="hero-banner-dots" role="tablist" aria-label="Chọn banner">
            {slides.map((slide, index) => {
              const isActive = index === activeIndex
              return (
                <button
                  key={slide.src}
                  type="button"
                  role="tab"
                  aria-selected={isActive}
                  aria-label={`Chuyển tới banner ${index + 1}`}
                  onClick={() => setCurrent(index)}
                  className={`hero-banner-dot ${isActive ? 'hero-banner-dot--active' : ''}`}
                />
              )
            })}
          </div>
        </>
      )}
    </section>
  )
}
