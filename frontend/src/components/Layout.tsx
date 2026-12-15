import { Camera, ChevronDown, MapPin, Search as SearchIcon, ShoppingCart, User } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link, Outlet, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { useAddresses, useCart, useCategories, useMe } from '../api/hooks'
import { useAuth } from '../auth/AuthContext'
import { usePrefs } from '../auth/Prefs'
import { DietBar } from './DietBar'
import { ImageSearchDialog } from './ImageSearch'

const PROVINCES = ['Hồ Chí Minh', 'Hà Nội', 'Đà Nẵng', 'Cần Thơ', 'Hải Phòng', 'Bình Dương', 'Đồng Nai', 'Khánh Hòa', 'Lâm Đồng', 'Thừa Thiên Huế']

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

function Deliver() {
  const { province, setProvince } = usePrefs()
  const addresses = useAddresses()
  const fallback = addresses.data?.find((a) => a.is_default)?.province ?? addresses.data?.[0]?.province ?? ''
  const shown = province || fallback
  const [draft, setDraft] = useState('')
  return (
    <details className="deliver">
      <summary>
        <MapPin size={18} aria-hidden />
        <span className="deliver-text">
          <small>Giao đến</small>
          <b>{shown || 'Chọn tỉnh/thành'}</b>
        </span>
        <ChevronDown size={16} aria-hidden />
      </summary>
      <form
        className="pop"
        onSubmit={(e) => {
          e.preventDefault()
          if (draft.trim()) setProvince(draft.trim())
          ;(e.currentTarget.closest('details') as HTMLDetailsElement).open = false
        }}
      >
        <label htmlFor="prov">Tỉnh/thành nhận hàng</label>
        <input id="prov" list="provinces" value={draft} onChange={(e) => setDraft(e.target.value)} placeholder={shown || 'Ví dụ: Hồ Chí Minh'} />
        <datalist id="provinces">
          {PROVINCES.map((p) => (
            <option key={p} value={p} />
          ))}
        </datalist>
        <p className="muted">Phí giao hàng được tính theo từng cửa hàng khi bạn đặt hàng.</p>
        <button type="submit" className="btn btn-primary">
          Lưu
        </button>
      </form>
    </details>
  )
}

function SearchBar({ onCamera }: { onCamera: () => void }) {
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const [text, setText] = useState(params.get('q') ?? '')
  function submit(e: FormEvent) {
    e.preventDefault()
    const query = new URLSearchParams()
    if (text.trim()) query.set('q', text.trim())
    navigate(`/tim-kiem${query.size ? `?${query}` : ''}`)
  }
  return (
    <form className="searchbar" role="search" onSubmit={submit}>
      <input type="search" value={text} onChange={(e) => setText(e.target.value)} placeholder="Tìm sản phẩm chay: nước tương, nấm, đậu hũ" aria-label="Tìm sản phẩm" maxLength={100} />
      <button type="button" className="cam" onClick={onCamera} aria-label="Tìm bằng ảnh" title="Tìm bằng ảnh">
        <Camera size={22} aria-hidden />
      </button>
      <button type="submit" className="go" aria-label="Tìm">
        <SearchIcon size={22} aria-hidden />
      </button>
    </form>
  )
}

function Account() {
  const { buyerToken, logout } = useAuth()
  const me = useMe()
  if (!buyerToken)
    return (
      <Link to="/dang-nhap" className="hbtn">
        <User size={20} aria-hidden />
        <span>Đăng nhập</span>
      </Link>
    )
  return (
    <details className="account">
      <summary className="hbtn">
        <User size={20} aria-hidden />
        <span>{me.data?.full_name ?? 'Tài khoản'}</span>
      </summary>
      <div className="pop menu">
        <Link to="/tai-khoan">Tài khoản của tôi</Link>
        <button type="button" onClick={logout}>
          Đăng xuất
        </button>
      </div>
    </details>
  )
}

export function Layout() {
  const cart = useCart()
  const categories = useCategories()
  const [camera, setCamera] = useState(false)
  const count = cart.data?.item_count ?? 0
  const { pathname, search } = useLocation()
  const onSearch = pathname === '/tim-kiem'
  const current = new URLSearchParams(search).get('danh-muc')
  return (
    <>
      <a className="skip" href="#main">
        Bỏ qua điều hướng
      </a>
      <header className="header">
        <div className="header-in">
          <Logo />
          <Deliver />
          <SearchBar onCamera={() => setCamera(true)} />
          <div className="header-right">
            <Account />
            <Link to="/gio-hang" className="hbtn cartlink" aria-label={`Giỏ hàng, ${count} sản phẩm`}>
              <ShoppingCart size={22} aria-hidden />
              <span className="cart-text">Giỏ hàng</span>
              {count > 0 && <span className="badge-count">{count}</span>}
            </Link>
          </div>
        </div>
        <nav className="catbar" aria-label="Danh mục">
          <div className="catbar-in">
            <Link to="/tim-kiem" className={onSearch && !current ? 'on' : ''}>
              Tất cả
            </Link>
            {categories.data?.map((c) => (
              <Link key={c.category_id} to={`/tim-kiem?danh-muc=${c.category_id}`} className={current === String(c.category_id) ? 'on' : ''}>
                {c.category_name}
              </Link>
            ))}
          </div>
        </nav>
      </header>
      <DietBar />
      <main className="content" id="main">
        <Outlet />
      </main>
      <footer className="footer">
        <div className="footer-in">
          <strong>Sàn Chay</strong>
          <span>Dữ liệu mô phỏng: sản phẩm, cửa hàng và giấy tờ chỉ dùng để trình diễn, không phải hàng thật.</span>
        </div>
      </footer>
      {camera && <ImageSearchDialog onClose={() => setCamera(false)} />}
    </>
  )
}
