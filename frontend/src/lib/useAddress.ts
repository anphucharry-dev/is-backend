import { useLocation, useSearchParams } from 'react-router-dom'

/** Filters and the page number live in the address, so Back, refresh and a shared link show the same list. A value that is
 *  the default is left out (null), and a new filter starts at page 1. */
export function useAddress() {
  const [params, setParams] = useSearchParams()
  const { state } = useLocation()  // the way back of this page outlives its own page number
  const set = (patch: Record<string, string | null>, options?: { replace?: boolean }) =>
    setParams((now) => {
      const next = new URLSearchParams(now)
      if (!('trang' in patch)) next.delete('trang')
      for (const [key, value] of Object.entries(patch)) {
        if (value === null) next.delete(key)
        else next.set(key, value)
      }
      return next
    }, { preventScrollReset: true, state, ...options })
  /** One of the allowed values, else the first. */
  const one = <T extends string>(key: string, allowed: readonly T[]): T => allowed.find((v) => v === params.get(key)) ?? allowed[0]
  const page = Math.max(1, Math.floor(Number(params.get('trang'))) || 1)
  return { params, set, one, page, setPage: (n: number) => set({ trang: n === 1 ? null : String(n) }) }
}

/** For the links of a list: the case remembers which filter and page it was opened from. */
export const useHere = () => ({ back: useLocation().search })
/** On the page of a case: the way back to that same filter and page. */
export const useBackTo = (list: string) => list + ((useLocation().state as { back?: string } | null)?.back ?? '')

export const PAGE_SIZE = 20
/** One page of a list the server sends whole; a page past the end shows the last one. */
export function pageOf<T>(items: T[], page: number) {
  const at = Math.min(page, Math.max(1, Math.ceil(items.length / PAGE_SIZE)))
  return { at, rows: items.slice((at - 1) * PAGE_SIZE, at * PAGE_SIZE) }
}
