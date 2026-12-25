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

/** What a page shows about one read. A failed background read never takes away what is already there: a line above it
 *  offers another try, and typed text stays. */
export function QueryState({ q }: { q: { data: unknown; error: unknown; isError: boolean; isLoading: boolean; fetchStatus?: string; refetch: () => unknown } }) {
  if (q.isLoading) return <Loading />
  if (!q.isError) {
    // Opened without a connection: the read waits and goes on by itself.
    return q.data === undefined && q.fetchStatus === 'paused' ? <div className="state" role="status"><strong>Không có kết nối mạng</strong><span>Trang sẽ tự tải khi có mạng trở lại.</span></div> : null
  }
  if (q.data === undefined) return <ErrorState error={q.error} retry={() => q.refetch()} />
  return (
    <p className="flag flag-warn stale" role="status">
      Chưa cập nhật được số liệu mới nhất. <button type="button" className="linklike" onClick={() => q.refetch()}>Thử lại</button>
    </p>
  )
}

/** Several reads that one part of a page needs: one message, and "Thử lại" asks again for every one that failed. */
export function QueriesState({ qs }: { qs: Parameters<typeof QueryState>[0]['q'][] }) {
  const q = qs.find((x) => x.isError && x.data === undefined) ?? qs.find((x) => x.isError) ?? qs.find((x) => x.data === undefined)
  if (!q) return null
  const refetch = () => qs.filter((x) => x.isError).forEach((x) => x.refetch())
  return <QueryState q={{ data: q.data, error: q.error, isError: q.isError, isLoading: q.isLoading, fetchStatus: q.fetchStatus, refetch }} />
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
