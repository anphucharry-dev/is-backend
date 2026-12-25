import { Camera, ChevronDown, MapPin, Search as SearchIcon, ShoppingCart, Store } from 'lucide-react'
import { useMemo, useState, type FormEvent, type MouseEvent } from 'react'
import { Link, Outlet, useNavigate, useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { api } from '../api/client'
import { useAddresses, useCart, useMe } from '../api/hooks'
import { useStaffMe } from '../api/staff'
import type { CatalogPage } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { focusOn } from '../lib/focusResult'
import { vnd } from '../lib/format'
import { ImageSearchCtx, ImageSearchDialog } from './ImageSearch'

function Logo() {
  return (
    <Link to="/" className="logo" aria-label="Sàn Chay, trang chủ">
      <svg width="32" height="32" viewBox="0 0 32 32" aria-hidden>
        <rect width="32" height="32" rx="8" fill="#FFD23F" />
        <path d="M9 22c0-8 6-13 14-13 0 8-5 14-13 14z" fill="#0B6B3A" />
        <path d="M9 23c3-5 6-8 10-10" stroke="#FFD23F" strokeWidth="1.6" strokeLinecap="round" fill="none" />
      </svg>
      <span>Sàn Chay</span>
    </Link>
  )
}

/** "Giao đến" shows the province of the buyer's default address and links to the address book. */
function Deliver() {
  const { buyerToken } = useAuth()
  const addresses = useAddresses()
  const main = addresses.data?.find((a) => a.is_default) ?? addresses.data?.[0]
  return (
    <div className="deliver">
      <MapPin size={18} aria-hidden />
      <div className="deliver-text">
        <span>
          Giao đến: <b>{buyerToken ? (main?.province ?? 'chưa có địa chỉ') : 'chưa chọn'}</b>
        </span>
        {buyerToken ? <Link to="/tai-khoan/dia-chi">{main ? 'Quản lý địa chỉ' : 'Thêm địa chỉ'}</Link> : <Link to="/dang-nhap">Đăng nhập để chọn địa chỉ</Link>}
      </div>
    </div>
  )
}

/** Up to five search links built from the names of the best-selling real products, falling back to the newest. */
function usePopular(): string[] {
  const best = useQuery({
    queryKey: ['popular'],
    queryFn: () => api<CatalogPage>('/products/search', { query: { sort: 'best_selling', page_size: 12 } }),
    staleTime: 5 * 60 * 1000,
  })
  return useMemo(() => {
    const words = new Set<string>()
    for (const p of best.data?.items ?? []) {
      const keyword = p.product_name.split(/\s+/).slice(0, 2).join(' ')
      words.add(keyword)
      if (words.size === 5) break
    }
    return [...words]
  }, [best.data])
}

function SearchBar({ onCamera }: { onCamera: () => void }) {
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const [text, setText] = useState(params.get('q') ?? '')
  const popular = usePopular()
  function submit(e: FormEvent) {
    e.preventDefault()
    const query = new URLSearchParams()
    if (text.trim()) query.set('q', text.trim())
    navigate(`/tim-kiem${query.size ? `?${query}` : ''}`)
  }
  return (
    <div className="searchcol">
      <form className="searchbar" role="search" onSubmit={submit}>
        <input type="search" value={text} onChange={(e) => setText(e.target.value)} placeholder="Tìm sản phẩm chay: nước tương, nấm, đậu hũ" aria-label="Tìm sản phẩm" maxLength={100} />
        <button type="button" className="cam" onClick={onCamera} aria-label="Tìm bằng ảnh" title="Tìm bằng ảnh">
          <Camera size={22} aria-hidden />
        </button>
        <button type="submit" className="go" aria-label="Tìm">
          <SearchIcon size={22} aria-hidden />
        </button>
      </form>
      {popular.length > 0 && (
        <p className="popular">
          <span>Phổ biến:</span>
          {popular.map((w) => (
            <Link key={w} to={`/tim-kiem?q=${encodeURIComponent(w)}`}>
              {w}
            </Link>
          ))}
        </p>
      )}
    </div>
  )
}

function TopAccount() {
  const { buyerToken, staffToken, logout, logoutStaff } = useAuth()
  const me = useMe()
  const staff = useStaffMe()
  if (!buyerToken && staffToken)
    return (
      <span className="top-links top-me">
        <span className="top-name">{staff.data?.full_name ?? 'Nhân viên'}</span>
        <button type="button" onClick={logoutStaff}>Đăng xuất</button>
      </span>
    )
  if (!buyerToken)
    return (
      <span className="top-links">
        <Link to="/dang-nhap">Đăng nhập</Link>
        <Link to="/dang-ky">Đăng ký</Link>
      </span>
    )
  return (
    <details className="account">
      <summary>
        <span>{me.data?.full_name ?? 'Tài khoản'}</span>
        <ChevronDown size={14} aria-hidden />
      </summary>
      <div className="pop menu">
        <Link to="/tai-khoan">Tài khoản của tôi</Link>
        <Link to="/tai-khoan/dia-chi">Địa chỉ nhận hàng</Link>
        <Link to="/don-hang">Đơn mua</Link>
        <Link to="/khieu-nai">Khiếu nại</Link>
        <Link to="/hoan-tien">Hoàn tiền</Link>
        <button type="button" onClick={logout}>
          Đăng xuất
        </button>
      </div>
    </details>
  )
}

function CartButton() {
  const { buyerToken } = useAuth()
  const cart = useCart()
  const count = cart.data?.item_count ?? 0
  return (
    <Link to="/gio-hang" className="cartlink" aria-label={`Giỏ hàng, ${count} sản phẩm${buyerToken && cart.data ? `, ${vnd(cart.data.goods_total)}` : ''}`}>
      <span className="cart-icon">
        <ShoppingCart size={24} aria-hidden />
        {count > 0 && <span className="badge-count">{count}</span>}
      </span>
      <span className="cart-text">
        Giỏ hàng
        {buyerToken && cart.data && count > 0 && <b>{vnd(cart.data.goods_total)}</b>}
      </span>
    </Link>
  )
}

export function Layout() {
  const [camera, setCamera] = useState(false)
  const { buyerToken, staffToken } = useAuth()
  /** Staff do not shop: without a buyer there is no address and no cart to show. */
  const staffOnly = !!staffToken && !buyerToken
  /** In the staff area the menu stands inside the content, so the link goes on to the heading of the page. */
  const skip = (e: MouseEvent) => {
    const heading = document.querySelector<HTMLElement>('.admin-main h1')
    if (heading) { e.preventDefault(); focusOn(heading) }
  }
  return (
    <ImageSearchCtx.Provider value={() => setCamera(true)}>
      <a className="skip" href="#main" onClick={skip}>
        Bỏ qua điều hướng
      </a>
      <header className="header">
        <div className="topbar">
          <div className="topbar-in">
            <nav className={`top-links ${staffToken ? 'top-staff' : ''} ${staffOnly ? 'staff-only' : ''}`.trim()} aria-label="Kênh khác">
              <Link to="/kenh-nguoi-ban">
                <Store size={14} aria-hidden /> Kênh Người Bán
              </Link>
              <Link to="/ban-hang/dang-ky">Trở thành người bán</Link>
              <Link to="/don-hang">Đơn mua</Link>
              <Link to="/blog">Blog</Link>
              {staffToken && <Link to="/admin">Khu quản trị</Link>}
            </nav>
            <TopAccount />
          </div>
        </div>
        <div className="mainbar">
          <div className={staffOnly ? 'mainbar-in mainbar-staff' : 'mainbar-in'}>
            <Logo />
            <SearchBar onCamera={() => setCamera(true)} />
            {!staffOnly && <><Deliver /><CartButton /></>}
          </div>
        </div>
      </header>
      <main className="content" id="main">
        <Outlet />
      </main>
      <footer className="footer">
        <div className="footer-in">
          <strong>Sàn Chay</strong>
          <span>Dữ liệu mô phỏng: sản phẩm, cửa hàng và giấy tờ chỉ dùng để trình diễn, không phải hàng thật.</span>
          <Link to="/nguon-anh">Nguồn ảnh</Link>
        </div>
      </footer>
      {camera && <ImageSearchDialog onClose={() => setCamera(false)} />}
    </ImageSearchCtx.Provider>
  )
}
