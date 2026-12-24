import { Star } from 'lucide-react'
import { RATINGS } from '../lib/rating'

/** The stars of a rating: yellow up to the value. The same drawing everywhere a rating is shown. */
export function Stars({ value }: { value: number | null }) {
  if (value === null) return <span className="muted">Chưa có đánh giá</span>
  const full = Math.round(value)
  return (
    <span className="stars" role="img" aria-label={`${value.toLocaleString('vi-VN', { maximumFractionDigits: 1 })} trên 5 sao`}>
      {RATINGS.map((_, i) => (
        <Star key={i} size={16} className={i < full ? 'full' : ''} aria-hidden />
      ))}
    </span>
  )
}

/** Five stars to choose from. They are radio inputs, so arrow keys and screen readers work as for any other choice. */
export function StarInput({ name, legend, value, onChange }: { name: string; legend: string; value: number | null; onChange: (stars: number) => void }) {
  return (
    <fieldset className="star-input">
      <legend>{legend}</legend>
      <div className="star-row">
        {RATINGS.map((word, i) => (
          <label key={word} className={value !== null && i < value ? 'on' : ''}>
            <input type="radio" name={name} value={i + 1} checked={value === i + 1} onChange={() => onChange(i + 1)} required />
            <span className="sr-only">{`${i + 1} sao, ${word}`}</span>
            <Star size={32} aria-hidden />
          </label>
        ))}
      </div>
      <p className="star-word" aria-hidden>{value === null ? 'Chưa chọn số sao' : RATINGS[value - 1]}</p>
    </fieldset>
  )
}
