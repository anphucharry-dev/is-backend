import { useRef } from 'react'

/** `mutate` that ignores a second press until the first has its answer. The button closes too, but only after the next
 *  render, which a fast double click does not wait for. */
export function useSingle<T>(mutate: (value: T, options: { onSettled: () => void }) => void): (value: T) => void {
  const busy = useRef(false)
  return (value) => {
    if (busy.current) return
    busy.current = true
    mutate(value, { onSettled: () => { busy.current = false } })
  }
}
