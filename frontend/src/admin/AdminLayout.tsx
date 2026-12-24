import { Navigate, NavLink, Outlet, useNavigate } from 'react-router-dom'
import { useStaffBadges, useStaffMe } from '../api/staff'
import { useAuth } from '../auth/AuthContext'
import { Badge } from '../components/Badge'
import { Empty, Loading } from '../components/States'

/** /admin: the first tab this person may use. */
export function AdminHome() {
  const me = useStaffMe()
  if (!me.data) return <Loading />
  const can = (code: string) => me.data.permissions.includes(code)
  return <Navigate to={can('SELLER_REVIEW') ? 'ho-so-nguoi-ban' : can('PRODUCT_REVIEW') ? 'phien-ban-san-pham' : 'khieu-nai'} replace />
}

/** Same layout system as the other channels; grey accent. Everything else for staff stays on Swagger. */
export function AdminLayout() {
  const me = useStaffMe()
  const badges = useStaffBadges()
  const { logoutStaff } = useAuth()
  const navigate = useNavigate()
  const can = (code: string) => me.data?.permissions.includes(code) ?? false
  const complaints = can('COMPLAINT_HANDLE') || can('REFUND_APPROVE')
  const none = !!me.data && !can('SELLER_REVIEW') && !can('PRODUCT_REVIEW') && !complaints
  return (
    <div className="admin">
      <div className="admin-bar">
        <div>
          <b>Khu quản trị</b>
          {me.data && <span className="seller-state"> · {me.data.full_name} ({me.data.roles.join(', ')})</span>}
        </div>
        <button type="button" className="btn btn-ghost" onClick={() => { logoutStaff(); navigate('/dang-nhap', { replace: true }) }}>
          Đăng xuất
        </button>
      </div>
      <nav className="admin-nav" aria-label="Khu quản trị">
        {can('SELLER_REVIEW') && <NavLink to="/admin/ho-so-nguoi-ban">Hồ sơ người bán<Badge count={badges.data?.applications} what="hồ sơ chờ duyệt" /></NavLink>}
        {can('PRODUCT_REVIEW') && <NavLink to="/admin/phien-ban-san-pham">Phiên bản sản phẩm<Badge count={badges.data?.product_versions} what="phiên bản chờ duyệt" /></NavLink>}
        {complaints && <NavLink to="/admin/khieu-nai">Khiếu nại<Badge count={badges.data?.complaints} what="khiếu nại cần xử lý" /></NavLink>}
      </nav>
      {none ? (
        <Empty title="Vai trò của bạn chưa có màn hình trên web">Màn hình hiện có: hồ sơ người bán, phiên bản sản phẩm và khiếu nại. Các việc khác của nhân viên thực hiện qua Swagger (/docs).</Empty>
      ) : (
        <Outlet />
      )}
    </div>
  )
}
