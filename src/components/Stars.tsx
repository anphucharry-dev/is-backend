import { Star } from 'lucide-react'

export function Stars({ value }: { value: number | null }) {
  if (value === null) return <span className="muted">Chưa có đánh giá</span>
  const full = Math.round(value)
  return (
    <span className="stars" role="img" aria-label={`${value.toFixed(1)} trên 5 sao`}>
      {[1, 2, 3, 4, 5].map((n) => (
        <Star key={n} size={15} fill={n <= full ? 'currentColor' : 'none'} aria-hidden />
      ))}
    </span>
  )
}
