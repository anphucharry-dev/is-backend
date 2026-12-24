import { NavLink, Outlet } from 'react-router-dom'
import { useShop, useShopBadges } from '../api/seller'
import { useAuth } from '../auth/AuthContext'
import { Badge } from '../components/Badge'
import { ErrorState } from '../components/States'
import { sellingStatus } from '../lib/labels'

const LINKS = [
  { to: '/ban-hang', label: 'Tổng quan', end: true, badge: 'overview', what: 'việc về hồ sơ và giấy tờ' },
  { to: '/ban-hang/san-pham', label: 'Sản phẩm', badge: 'products', what: 'sản phẩm cần sửa' },
  { to: '/ban-hang/don-hang', label: 'Đơn hàng', badge: 'orders', what: 'đơn cần nhận hoặc giao' },
  { to: '/ban-hang/khieu-nai', label: 'Khiếu nại', badge: 'complaints', what: 'khiếu nại chờ cửa hàng trả lời' },
  { to: '/ban-hang/danh-gia', label: 'Đánh giá' },
  { to: '/ban-hang/bao-cao', label: 'Báo cáo tài chính' },
  { to: '/ban-hang/bien-phap', label: 'Biện pháp' },
] as const

/** Same layout system as the customer side; only the accent colour changes (teal). */
export function SellerLayout() {
  const shop = useShop()
  const badges = useShopBadges()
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
          <NavLink key={l.to} to={l.to} end={'end' in l}>
            {l.label}
            {'badge' in l && <Badge count={badges.data?.[l.badge]} what={l.what} />}
          </NavLink>
        ))}
      </nav>
      {shop.isError ? <ErrorState error={shop.error} retry={() => shop.refetch()} /> : <Outlet />}
    </div>
  )
}
