import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { useStaffMe } from '../api/staff'
import { useAuth } from '../auth/AuthContext'

/** Same layout system as the other channels; grey accent. Everything else for staff stays on Swagger. */
export function AdminLayout() {
  const me = useStaffMe()
  const { logoutStaff } = useAuth()
  const navigate = useNavigate()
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
        <NavLink to="/admin/ho-so-nguoi-ban">Hồ sơ người bán</NavLink>
        <NavLink to="/admin/phien-ban-san-pham">Phiên bản sản phẩm</NavLink>
      </nav>
      <Outlet />
    </div>
  )
}
