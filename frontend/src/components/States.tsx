import type { ReactNode } from 'react'
import { messageOf } from '../api/client'

export function Loading({ label = 'Đang tải…' }: { label?: string }) {
  return (
    <div className="state" role="status" aria-live="polite">
      <span className="spinner" aria-hidden />
      {label}
    </div>
  )
}

export function ErrorState({ error, retry }: { error: unknown; retry?: () => void }) {
  return (
    <div className="state state-error" role="alert">
      <strong>Không tải được dữ liệu</strong>
      <span>{messageOf(error)}</span>
      {retry && (
        <button type="button" className="btn btn-ghost" onClick={retry}>
          Thử lại
        </button>
      )}
    </div>
  )
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="state">
      <strong>{title}</strong>
      {children}
    </div>
  )
}

export function ProductSkeletons({ count = 8, row }: { count?: number; row?: boolean }) {
  return (
    <div className={row ? 'row' : 'grid'} aria-hidden>
      {Array.from({ length: count }, (_, i) => (
        <div key={i} className="card skeleton" />
      ))}
    </div>
  )
}
