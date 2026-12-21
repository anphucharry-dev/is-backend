import { X } from 'lucide-react'
import { useAvoidItems } from '../api/hooks'
import { usePrefs } from '../auth/Prefs'

export type Chip = { key: string; label: string; remove: () => void }

/** The diet mode and avoid items now in force, as removable chips, plus any page-specific chips (keyword, category). */
export function useFilterChips(extra: Chip[] = []): { chips: Chip[]; clearAll: () => void } {
  const { diet, setDiet, avoid, toggleAvoid, clearAvoid } = usePrefs()
  const items = useAvoidItems()
  const chips = [...extra]
  if (diet) chips.push({ key: 'diet', label: diet === 'VEGAN' ? 'Thuần chay' : 'Chay', remove: () => setDiet('') })
  for (const id of avoid) chips.push({ key: `a${id}`, label: `Không ${items.data?.find((i) => i.avoid_item_id === id)?.item_name.toLowerCase() ?? '…'}`, remove: () => toggleAvoid(id) })
  return {
    chips,
    clearAll: () => {
      setDiet('')
      clearAvoid()
    },
  }
}

export function FilterChips({ chips, onClear }: { chips: Chip[]; onClear: () => void }) {
  if (chips.length === 0) return null
  return (
    <div className="active-chips" role="group" aria-label="Bộ lọc đang dùng">
      {chips.map((c) => (
        <button key={c.key} type="button" className="fchip" onClick={c.remove} aria-label={`Bỏ lọc ${c.label}`}>
          {c.label}
          <X size={14} aria-hidden />
        </button>
      ))}
      <button type="button" className="btn-link" onClick={onClear}>
        Xóa lọc
      </button>
    </div>
  )
}
