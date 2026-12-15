import { ChevronLeft, ChevronRight } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'

type Slide = { to: string; title: string; text: string; bg: string; ink: string; art: ReactNode }

const SLIDES: Slide[] = [
  {
    to: '/tim-kiem?che-do=VEGAN',
    title: 'Thuần chay đã kiểm duyệt nhãn',
    text: 'Chỉ hiện sản phẩm không có nguyên liệu động vật theo bảng khai báo.',
    bg: '#0B6B3A',
    ink: '#fff',
    art: (
      <svg viewBox="0 0 220 160" aria-hidden>
        <path d="M30 140C30 70 80 25 190 20c0 80-45 125-125 125z" fill="#FFD23F" />
        <path d="M40 140c28-45 60-75 112-100" stroke="#0B6B3A" strokeWidth="6" strokeLinecap="round" fill="none" />
      </svg>
    ),
  },
  {
    to: '/tim-kiem?che-do=NON_VEGAN',
    title: 'Chay có trứng, sữa, mật ong',
    text: 'Nhãn ghi rõ từng nguyên liệu để bạn tự chọn mức chay phù hợp.',
    bg: '#FFD23F',
    ink: '#08381F',
    art: (
      <svg viewBox="0 0 220 160" aria-hidden>
        <circle cx="120" cy="80" r="62" fill="#08381F" />
        <circle cx="120" cy="80" r="38" fill="#FFD23F" />
        <circle cx="120" cy="80" r="14" fill="#08381F" />
      </svg>
    ),
  },
  {
    to: '/tim-kiem',
    title: 'Chụp bao bì để tìm sản phẩm',
    text: 'Bấm biểu tượng máy ảnh ở ô tìm kiếm: nhận mã vạch hoặc chữ trên nhãn.',
    bg: '#08381F',
    ink: '#fff',
    art: (
      <svg viewBox="0 0 220 160" aria-hidden>
        <rect x="44" y="30" width="132" height="100" rx="10" fill="none" stroke="#FFD23F" strokeWidth="6" />
        {[62, 74, 82, 98, 106, 122, 134, 146].map((x, i) => (
          <rect key={x} x={x} y="52" width={i % 3 === 0 ? 8 : 4} height="56" fill="#fff" />
        ))}
      </svg>
    ),
  },
]

export function Carousel() {
  const [index, setIndex] = useState(0)
  const [paused, setPaused] = useState(false)
  const reduce = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches
  useEffect(() => {
    if (paused || reduce) return
    const t = setInterval(() => setIndex((i) => (i + 1) % SLIDES.length), 6000)
    return () => clearInterval(t)
  }, [paused, reduce])
  const go = (n: number) => setIndex((n + SLIDES.length) % SLIDES.length)
  return (
    <section className="carousel" aria-roledescription="carousel" aria-label="Giới thiệu" onMouseEnter={() => setPaused(true)} onMouseLeave={() => setPaused(false)} onFocus={() => setPaused(true)} onBlur={() => setPaused(false)}>
      <div className="slides" style={{ transform: `translateX(-${index * 100}%)` }}>
        {SLIDES.map((s, i) => (
          <Link key={s.to} to={s.to} className="slide" style={{ background: s.bg, color: s.ink }} aria-hidden={i !== index} tabIndex={i === index ? 0 : -1}>
            <div className="slide-text">
              <h2>{s.title}</h2>
              <p>{s.text}</p>
            </div>
            <div className="slide-art">{s.art}</div>
          </Link>
        ))}
      </div>
      <button type="button" className="car-btn prev" onClick={() => go(index - 1)} aria-label="Slide trước">
        <ChevronLeft size={22} aria-hidden />
      </button>
      <button type="button" className="car-btn next" onClick={() => go(index + 1)} aria-label="Slide sau">
        <ChevronRight size={22} aria-hidden />
      </button>
      <div className="dots">
        {SLIDES.map((s, i) => (
          <button key={s.to} type="button" aria-label={`Slide ${i + 1}`} aria-current={i === index} onClick={() => setIndex(i)}>
            <span />
          </button>
        ))}
      </div>
    </section>
  )
}
