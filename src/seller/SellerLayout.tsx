import { NavLink, Outlet } from 'react-router-dom'
import { useShop } from '../api/seller'
import { useAuth } from '../auth/AuthContext'
import { ErrorState } from '../components/States'
import { sellingStatus } from '../lib/labels'

const LINKS = [
  { to: '/ban-hang', label: 'Tổng quan', end: true },
  { to: '/ban-hang/san-pham', label: 'Sản phẩm', end: false },
  { to: '/ban-hang/don-hang', label: 'Đơn hàng', end: false },
  { to: '/ban-hang/khieu-nai', label: 'Khiếu nại', end: false },
  { to: '/ban-hang/bien-phap', label: 'Biện pháp', end: false },
]

/** Same layout system as the customer side; only the accent colour changes (teal). */
export function SellerLayout() {
  const shop = useShop()
  const { logoutSeller } = useAuth()
  return (
    <div className="seller">
      <div className="seller-bar">
        <div>
          <b>{shop.data?.shop_name ?? 'Kênh người bán'}</b>
          {shop.data && <span className="seller-state"> · {sellingStatus(shop.data.selling_status)}</span>}
        </div>
        <button type="button" className="btn btn-ghost" onClick={logoutSeller}>
          Thoát kênh người bán
        </button>
      </div>
      <nav className="seller-nav" aria-label="Kênh người bán">
        {LINKS.map((l) => (
          <NavLink key={l.to} to={l.to} end={l.end}>
            {l.label}
          </NavLink>
        ))}
      </nav>
      {shop.isError ? <ErrorState error={shop.error} retry={() => shop.refetch()} /> : <Outlet />}
    </div>
  )
}
