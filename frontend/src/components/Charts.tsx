import { useEffect, useRef, useState } from 'react'
import { axis, short } from '../lib/financeView'

/** One column per day, one series. Hover, tap or the arrow keys show the figures of a day. */
export function DayColumns({ days, label }: { days: { date: string; value: number; title: string; lines: string[] }[]; label: string }) {
  const box = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(640)
  const [at, setAt] = useState<number | null>(null)
  useEffect(() => {
    const watch = new ResizeObserver(([e]) => setWidth(Math.max(240, e.contentRect.width)))
    watch.observe(box.current!)
    return () => watch.disconnect()
  }, [])
  const H = 220, left = 56, top = 10, bottom = 24
  const ticks = axis(days.map((d) => d.value))
  const low = ticks[0], high = ticks[ticks.length - 1]
  const y = (v: number) => top + ((high - v) / (high - low)) * (H - top - bottom)
  const slot = (width - left) / days.length
  const bar = Math.max(1, Math.min(24, slot - 2))
  const every = Math.max(1, Math.ceil(days.length / Math.floor((width - left) / 56)))
  const column = (v: number, i: number) => {
    const x = left + i * slot + (slot - bar) / 2, zero = y(0), end = y(v), r = Math.min(4, bar / 2, Math.abs(end - zero))
    const s = v >= 0 ? 1 : -1  // the far end is rounded, the base is square
    return `M${x},${zero}V${end + s * r}Q${x},${end} ${x + r},${end}H${x + bar - r}Q${x + bar},${end} ${x + bar},${end + s * r}V${zero}Z`
  }
  const find = (clientX: number) => {
    const i = Math.floor((clientX - box.current!.getBoundingClientRect().left - left) / slot)
    setAt(i >= 0 && i < days.length ? i : null)
  }
  const shown = at === null ? null : days[Math.min(at, days.length - 1)]
  const move = (e: React.KeyboardEvent) => {
    const go = { ArrowRight: 1, ArrowLeft: -1 }[e.key]
    if (go) { e.preventDefault(); setAt((i) => Math.min(days.length - 1, Math.max(0, i === null ? (go > 0 ? 0 : days.length - 1) : i + go))) }
    if (e.key === 'Escape') setAt(null)
  }
  return (
    <div ref={box} className="chart" tabIndex={0} role="group" aria-label={`${label}. Dùng phím mũi tên để xem từng ngày.`} onKeyDown={move} onBlur={() => setAt(null)}
      onPointerMove={(e) => find(e.clientX)} onPointerDown={(e) => find(e.clientX)} onPointerLeave={() => setAt(null)}>
      <svg width={width} height={H} aria-hidden>
        {ticks.map((t) => (
          <g key={t}>
            <line x1={left} x2={width} y1={y(t)} y2={y(t)} className={t === 0 ? 'zero' : 'grid'} />
            <text x={left - 8} y={y(t) + 4} textAnchor="end">{short(t)}</text>
          </g>
        ))}
        {at !== null && <rect x={left + at * slot} y={top} width={slot} height={H - top - bottom} className="hover" />}
        {days.map((d, i) => d.value !== 0 && <path key={d.date} d={column(d.value, i)} className="mark" />)}
        {days.map((d, i) => i % every === 0 && i * slot + slot / 2 + 18 <= width - left && (
          <text key={d.date} x={left + i * slot + slot / 2} y={H - 6} textAnchor="middle">{d.date.slice(8)}/{d.date.slice(5, 7)}</text>
        ))}
      </svg>
      {shown && at !== null && (
        <div className="chart-tip" style={{ left: Math.min(Math.max(0, left + at * slot + slot / 2 - 95), width - 190) }}>
          <b>{shown.title}</b>
          {shown.lines.map((l) => <span key={l}>{l}</span>)}
        </div>
      )}
      <span className="sr-only" aria-live="polite">{shown ? `${shown.title}: ${shown.lines.join(', ')}` : ''}</span>
    </div>
  )
}

/** Horizontal bars with the name above and the value beside each bar. */
export function BarList({ rows }: { rows: { key: string | number; name: string; value: number; text: string }[] }) {
  const most = Math.max(1, ...rows.map((r) => r.value))
  return (
    <ul className="plain bar-list">
      {rows.map((r) => (
        <li key={r.key} title={`${r.name}: ${r.text}`}>
          <span className="name">{r.name}</span>
          <span className="line"><span className="fill" aria-hidden style={{ width: `${(r.value / most) * 70}%` }} /><b>{r.text}</b></span>
        </li>
      ))}
    </ul>
  )
}
