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

function sameIds(a: number[], b: number[]): boolean {
  return a.length === b.length && a.every((id) => b.includes(id))
}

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
  // The setters never change identity and leave the state untouched when nothing changes.
  const actions = useMemo(
    () => ({
      setDiet: (diet: Diet) => setState((s) => (s.diet === diet ? s : { ...s, diet })),
      setAvoid: (avoid: number[]) => setState((s) => (sameIds(s.avoid, avoid) ? s : { ...s, avoid })),
      toggleAvoid: (id: number) => setState((s) => ({ ...s, avoid: s.avoid.includes(id) ? s.avoid.filter((x) => x !== id) : [...s.avoid, id] })),
      clearAvoid: () => setState((s) => (s.avoid.length === 0 ? s : { ...s, avoid: [] })),
    }),
    [],
  )
  const value = useMemo<Prefs>(() => ({ ...state, ...actions }), [state, actions])
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function usePrefs(): Prefs {
  const value = useContext(Ctx)
  if (!value) throw new Error('PrefsProvider is missing')
  return value
}
