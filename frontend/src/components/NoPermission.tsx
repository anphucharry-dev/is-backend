import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'

/** A page this person may not open. It replaces the page, so nothing is requested for it. */
export function NoPermission({ children }: { children?: ReactNode }) {
  return (
    <div className="state">
      <h1>Bạn không có quyền xem trang này</h1>
      <p>{children ?? 'Nếu công việc của bạn cần trang này, hãy nhờ quản trị viên cấp quyền.'}</p>
      <Link className="btn btn-ghost" to="/admin">Về trang đầu khu quản trị</Link>
    </div>
  )
}
