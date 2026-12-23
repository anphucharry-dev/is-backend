import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { useStaffMe } from '../api/staff'
import { useAuth } from '../auth/AuthContext'
import { Empty } from '../components/States'

/** Same layout system as the other channels; grey accent. Everything else for staff stays on Swagger. */
export function AdminLayout() {
  const me = useStaffMe()
  const { logoutStaff } = useAuth()
  const navigate = useNavigate()
  const can = (code: string) => me.data?.permissions.includes(code) ?? false
  const none = !!me.data && !can('SELLER_REVIEW') && !can('PRODUCT_REVIEW')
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
        {can('SELLER_REVIEW') && <NavLink to="/admin/ho-so-nguoi-ban">Hồ sơ người bán</NavLink>}
        {can('PRODUCT_REVIEW') && <NavLink to="/admin/phien-ban-san-pham">Phiên bản sản phẩm</NavLink>}
      </nav>
      {none ? (
        <Empty title="Vai trò của bạn chưa có màn hình trên web">Hai màn hình hiện có dành cho kiểm duyệt viên. Các việc khác của nhân viên thực hiện qua Swagger (/docs).</Empty>
      ) : (
        <Outlet />
      )}
    </div>
  )
}
