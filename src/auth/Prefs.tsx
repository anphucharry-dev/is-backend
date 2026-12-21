import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import type { Diet } from '../api/types'

const KEY = 'sanchay.prefs'

type Prefs = {
  diet: Diet
  avoid: number[]
  setDiet: (diet: Diet) => void
  setAvoid: (ids: number[]) => void
  toggleAvoid: (id: number) => void
  clearAvoid: () => void
}

const Ctx = createContext<Prefs | null>(null)

function load(): { diet: Diet; avoid: number[] } {
  try {
    const saved = JSON.parse(localStorage.getItem(KEY) ?? '{}')
    return { diet: saved.diet === 'VEGAN' || saved.diet === 'NON_VEGAN' ? saved.diet : '', avoid: Array.isArray(saved.avoid) ? saved.avoid : [] }
  } catch {
    return { diet: '', avoid: [] }
  }
}

/** The shopper's food choices (Thuần chay / Chay and the ingredients to avoid) follow them across every list and search. */
export function PrefsProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState(load)
  useEffect(() => localStorage.setItem(KEY, JSON.stringify(state)), [state])
  const value = useMemo<Prefs>(
    () => ({
      ...state,
      setDiet: (diet) => setState((s) => ({ ...s, diet })),
      setAvoid: (avoid) => setState((s) => ({ ...s, avoid })),
      toggleAvoid: (id) => setState((s) => ({ ...s, avoid: s.avoid.includes(id) ? s.avoid.filter((x) => x !== id) : [...s.avoid, id] })),
      clearAvoid: () => setState((s) => ({ ...s, avoid: [] })),
    }),
    [state],
  )
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function usePrefs(): Prefs {
  const value = useContext(Ctx)
  if (!value) throw new Error('PrefsProvider is missing')
  return value
}
