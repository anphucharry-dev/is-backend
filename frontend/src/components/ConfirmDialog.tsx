import { useEffect, useLayoutEffect, useRef, type ReactNode } from 'react'
import { WhyClosed } from './LimitedText'

/** One short confirmation. The button repeats the verb, Escape and "Quay lại" close it, and the focus returns to the button
 *  that opened it. Mount it to open it. A double click confirms once, and while the answer is awaited it stays open. */
export function ConfirmDialog({ title, action, danger, pending, stop, error, onConfirm, onClose, children }: {
  title: string
  /** The verb on the button, e.g. "Đình chỉ cửa hàng". */
  action: string
  danger?: boolean
  pending: boolean
  /** Why the button is closed, or null. */
  stop?: string | null
  /** What went wrong with the last try; what was typed stays. */
  error?: string | null
  onConfirm: () => void
  onClose: () => void
  children: ReactNode
}) {
  const ref = useRef<HTMLDialogElement>(null)
  const sent = useRef(false)
  useLayoutEffect(() => {
    const opener = document.activeElement as HTMLElement | null
    const dialog = ref.current!
    if (!dialog.open) dialog.showModal()
    return () => { dialog.close(); opener?.focus() }
  }, [])
  useEffect(() => { if (!pending) sent.current = false }, [pending, error])
  /** Chromium closes the dialog on a second Escape whatever onCancel says. */
  const closed = () => {
    if (!ref.current || ref.current.open) return
    if (pending || sent.current) ref.current.showModal()
    else onClose()
  }
  const confirm = () => {
    if (stop || pending || sent.current) return
    sent.current = true
    onConfirm()
  }
  return (
    <dialog ref={ref} className="dialog" aria-labelledby="confirm-title" onClose={closed} onCancel={(e) => { e.preventDefault(); if (!pending && !sent.current) onClose() }}>
      <form className="dialog-form" onSubmit={(e) => { e.preventDefault(); e.stopPropagation(); confirm() }}>
        <div className="form dialog-body">
          <h2 id="confirm-title">{title}</h2>
          {children}
        </div>
        {error && <p className="flag flag-bad" role="alert">{error}</p>}
        <WhyClosed id="confirm-stop" reason={stop} />
        <div className="dialog-actions dialog-end">
          <button type="button" className="btn btn-ghost" disabled={pending} onClick={onClose}>Quay lại</button>
          <button type="submit" className={`btn ${danger ? 'btn-danger' : 'btn-primary'}`} disabled={pending || !!stop} aria-describedby={stop ? 'confirm-stop' : undefined}>{pending ? 'Đang gửi…' : action}</button>
        </div>
      </form>
    </dialog>
  )
}
