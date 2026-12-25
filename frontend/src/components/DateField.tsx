import { useRef, useState } from 'react'
import { todayVn } from '../lib/financeView'
import { plausibleDay } from '../lib/format'

/** A day that lives in the address. While it is typed, only the box changes: the browser reports half a year (0002) as a
 *  date, and writing that away would interrupt the typing. It is handed on when the box is left, on Enter, or at once when
 *  picked in the calendar. What is not a whole, plausible day gives way to the last one. */
export function DateField({ label, value, onDate }: { label: string; value: string; onDate: (day: string) => void }) {
  const [draft, setDraft] = useState(value)
  const [shown, setShown] = useState(value)
  const typing = useRef(false)
  if (value !== shown) { // Back, a preset or "Bỏ lọc" changed the address
    setShown(value)
    setDraft(value)
  }
  const finish = (box: HTMLInputElement) => {
    typing.current = false
    const day = box.value
    if (box.validity.badInput || (day !== '' && !plausibleDay(day))) {
      box.value = value // half typed days are not in `value`, so React would leave them standing
      setDraft(value)
    } else if (day !== value) onDate(day)
  }
  return (
    <label className="inline-field">
      {label}{' '}
      <input type="date" value={draft} max={todayVn()}
        onPointerDown={() => { typing.current = false }}
        onKeyDown={(e) => { if (e.key === 'Enter') finish(e.currentTarget); else typing.current = true }}
        onChange={(e) => { setDraft(e.target.value); if (!typing.current) finish(e.currentTarget) }}
        onBlur={(e) => finish(e.currentTarget)} />
    </label>
  )
}
